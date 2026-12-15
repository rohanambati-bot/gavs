"""The agent desk: what the assistant has done, what it will do next, what is waiting for the owner, and where it
recovered from a failure. Plans, memory, recovery and human approval are what make it an agent; this puts them on
one screen instead of leaving them in the scheduler, the call traces and the timelines.

The plan mirrors the scheduler's own rules (services/scheduler.py): a WhatsApp reminder when a parchi is unconfirmed
after a few hours, a call at the end of that day, a call the day before a due date and on every late day, and a
nudge to the owner when a settled job is not paid. Times are local to the shop.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import and_, select

from app.context import AppContext
from app.core.clock import parse_iso
from app.db import calls, jobs, karigars, messages, refiner_requests
from app.domain.job import Status, owed_paise, pending_due_proposal

PRIMARY_VIA = {"brain": "gemini", "lyzr": "lyzr", "scripted": "script"}
OPEN = (Status.ISSUED.value, Status.CONFIRMED.value)


def _local(ctx: AppContext, iso_utc: str) -> datetime:
    return parse_iso(iso_utc).astimezone(ctx.clock.tz)


def _fmt(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M")


def agent_desk(ctx: AppContext, shop_id: str, *, job_id: str | None = None, limit: int = 8) -> dict[str, Any]:
    s_ = ctx.settings
    now = ctx.clock.local_now()
    today = now.date()
    tz = ctx.clock.tz

    def at_hour(day: date, hour: int) -> datetime:
        return datetime.combine(day, time(hour)).replace(tzinfo=tz)

    def next_window() -> datetime:
        if s_.call_hours_start <= now.hour < s_.call_hours_end:
            return now
        day = today if now.hour < s_.call_hours_start else today + timedelta(days=1)
        return at_hour(day, s_.call_hours_start)

    with ctx.engine.connect() as conn:
        q = select(jobs.c.id, jobs.c.state, jobs.c.status).where(jobs.c.shop_id == shop_id)
        if job_id:
            q = q.where(jobs.c.id == job_id)
        rows = conn.execute(q).all()
        names = {k.id: (k.name or "Karigar").split()[0] for k in
                 conn.execute(select(karigars.c.id, karigars.c.name).where(karigars.c.shop_id == shop_id))}
        mq = select(messages).where(messages.c.shop_id == shop_id)
        cq = select(calls).where(calls.c.shop_id == shop_id)
        if job_id:
            mq, cq = mq.where(messages.c.job_id == job_id), cq.where(calls.c.job_id == job_id)
        msgs = [dict(m) for m in conn.execute(mq.order_by(messages.c.created_at.desc()).limit(400)).mappings()]
        call_rows = [dict(c) for c in conn.execute(cq.order_by(calls.c.created_at.desc()).limit(60)).mappings()]
        rq = select(refiner_requests).where(and_(refiner_requests.c.shop_id == shop_id,
                                                 refiner_requests.c.fine_mg.is_not(None),
                                                 refiner_requests.c.applied_at.is_(None)))
        if job_id:
            rq = rq.where(refiner_requests.c.job_id == job_id)
        reports = [dict(r) for r in conn.execute(rq).mappings()]

    by_job: dict[str, list[dict]] = {}
    for m in msgs:
        if m.get("job_id"):
            by_job.setdefault(m["job_id"], []).append(m)  # newest first
    job_no = {r.id: r.state["job_no"] for r in rows}

    def who(state: dict) -> dict[str, Any]:
        return {"job_id": state["job_id"], "job_no": state["job_no"], "karigar": names.get(state["karigar_id"], "")}

    plan: list[dict[str, Any]] = []
    waiting: list[dict[str, Any]] = []
    if not job_id:
        requested = set()
        for message in msgs:
            kid = message["karigar_id"]
            if message["kind"] != "keypad_callback" or kid in requested:
                continue
            at = _local(ctx, message["created_at"])
            if (now - at).days < 7:
                waiting.append({"kind": "keypad_callback", "job_id": None, "job_no": None, "karigar_id": kid,
                                "karigar": names.get(kid, ""), "at": _fmt(at)})
                requested.add(kid)
    for r in rows:
        st, status = r.state, r.status
        open_ = st["closed_seq"] is None
        mine = by_job.get(r.id, [])
        # 1. Parchi not confirmed: a WhatsApp reminder after a few hours, then a call that evening.
        if open_ and status == Status.ISSUED.value:
            parchi = next((m for m in mine if m["kind"] in ("parchi_issued", "parchi_corrected", "parchi_top_up")),
                          None)
            if parchi:
                sent = _local(ctx, parchi["created_at"])
                rem = next((m for m in mine if m["kind"] == "reminder_unconfirmed"), None)
                if rem is None or _local(ctx, rem["created_at"]) < sent:
                    plan.append({"kind": "remind_confirm", **who(st),
                                 "at": _fmt(max(sent + timedelta(hours=s_.unconfirmed_reminder_hours), now))})
                else:
                    evening = at_hour(today, 18)
                    plan.append({"kind": "call_confirm", **who(st),
                                 "at": _fmt(evening if now < evening else next_window())})
        # 2. Due tomorrow, or late: the agent calls.
        if open_ and status in OPEN:
            due = date.fromisoformat(st["due_date"])
            if due > today + timedelta(days=1):
                plan.append({"kind": "call_due", **who(st), "at": _fmt(at_hour(due - timedelta(days=1),
                                                                                s_.call_hours_start))})
            elif due == today + timedelta(days=1):
                plan.append({"kind": "call_due", **who(st), "at": _fmt(next_window())})
            elif due == today:
                plan.append({"kind": "call_overdue", **who(st), "days": 1,
                             "at": _fmt(at_hour(today + timedelta(days=1), s_.call_hours_start))})
            else:
                plan.append({"kind": "call_overdue", **who(st), "days": (today - due).days, "at": _fmt(next_window())})
        # 3. Settled but not paid: the owner is reminded (the agent works for the karigar too).
        owed = owed_paise(st) or 0
        if status == Status.SETTLED.value and owed > 0 and st.get("settled_at"):
            settled = _local(ctx, st["settled_at"])
            plan.append({"kind": "nudge_pay", **who(st),
                         "at": _fmt(max(settled + timedelta(days=s_.unpaid_nudge_days), now))})
            waiting.append({"kind": "pay", **who(st), "amount_paise": owed, "days": (now - settled).days})

        # What needs the owner.
        prop = pending_due_proposal(st)
        if prop:
            waiting.append({"kind": "date", **who(st), "date": prop["new_date"], "risk": bool(prop.get("risk"))})
        if status == Status.LOSS_CHECKED.value:
            settle = st.get("settlement")
            if not settle or settle.get("dispute") or not (settle.get("approvals") or {}).get("owner"):
                waiting.append({"kind": "settle", **who(st), "excess_mg": max((st.get("loss") or {})
                                                                              .get("excess_mg", 0), 0)})
        if status == Status.DISPUTED.value or any(p.get("dispute") for p in st.get("payments", [])):
            waiting.append({"kind": "dispute", **who(st)})
        if open_ and st.get("problems"):
            waiting.append({"kind": "problem", **who(st), "text": st["problems"][-1].get("text", "")[:120]})
        recent = [c for c in st.get("callbacks", []) if c.get("at")
                  and (now - _local(ctx, c["at"])).days < 7]
        if recent:
            waiting.append({"kind": "callback", **who(st)})

    states = {r.id: r.state for r in rows}
    for rep in reports:  # a refiner has reported; the owner decides whether to apply it
        if rep["job_id"] in states:
            waiting.append({"kind": "refiner", **who(states[rep["job_id"]]), "fine_mg": rep["fine_mg"]})

    if not job_id:  # the shop's nightly fingerprint and backup
        night = at_hour(today, 21)
        plan.append({"kind": "nightly", "job_id": None, "job_no": None, "karigar": "",
                     "at": _fmt(night if now < night else at_hour(today + timedelta(days=1), 21))})

    # Done: calls that finished, and the reminders and nudges the agent sent.
    done: list[dict[str, Any]] = []
    for c in call_rows:
        if c["status"] in ("completed", "no_answer", "failed"):
            done.append({"kind": "call", "job_id": c["job_id"], "job_no": job_no.get(c["job_id"]),
                         "karigar": names.get(c["karigar_id"], ""), "direction": c["direction"],
                         "purpose": c["purpose"], "outcome": (c["outcome"] or {}).get("outcome") or c["status"],
                         "at": _fmt(_local(ctx, c["ended_at"] or c["created_at"]))})
    for m in msgs:
        if m["kind"].startswith("reminder_") or m["kind"] == "owner_nudge_unpaid":
            done.append({"kind": "message", "what": m["kind"], "job_id": m.get("job_id"),
                         "job_no": job_no.get(m.get("job_id")), "karigar": names.get(m.get("karigar_id"), ""),
                         "at": _fmt(_local(ctx, m["created_at"]))})
    done.sort(key=lambda d: d["at"], reverse=True)

    # Recovered: a model failed on a call and the next one (or the owner) took over; missed calls became WhatsApp.
    recovered: list[dict[str, Any]] = []
    for c in call_rows:
        primary = PRIMARY_VIA.get(((c["state"] or {}).get("policy")) or "", "script")
        step = next((x for x in (c.get("trace") or []) if x.get("kind") == "brain"
                     and x.get("via") not in ("opening", primary, None)
                     and not (primary == "gemini" and x.get("via") == "gemini")), None)
        if step:
            recovered.append({"kind": "owner" if step["via"] == "owner" else "model", "failed": primary,
                              "next": step["via"], "job_id": c["job_id"], "job_no": job_no.get(c["job_id"]),
                              "karigar": names.get(c["karigar_id"], ""), "at": _fmt(_local(ctx, step["t"]))})
    for m in msgs:
        if m["kind"] in ("reminder_due_tomorrow", "reminder_overdue"):
            recovered.append({"kind": "whatsapp", "job_id": m.get("job_id"), "job_no": job_no.get(m.get("job_id")),
                              "karigar": names.get(m.get("karigar_id"), ""), "at": _fmt(_local(ctx, m["created_at"]))})
    recovered.sort(key=lambda d: d["at"], reverse=True)

    plan.sort(key=lambda d: d["at"])
    return {"paused": not s_.scheduler_enabled, "now": _fmt(now), "plan": plan[:limit], "done": done[:limit],
            "waiting": waiting[:limit], "recovered": recovered[:limit],
            "counts": {"plan": len(plan), "done": len(done), "waiting": len(waiting), "recovered": len(recovered)}}


def pay_days(ctx: AppContext, shop_id: str, *, window_days: int = 90) -> dict[str, Any]:
    """How long karigars wait for labour after both sides settled: the average over jobs paid in the window, and the
    longest wait among those still unpaid."""
    with ctx.engine.connect() as conn:
        states = [s for (s,) in conn.execute(select(jobs.c.state).where(and_(
            jobs.c.shop_id == shop_id, jobs.c.status.in_((Status.SETTLED.value, Status.PAID.value)))))]
    return pay_days_view(states, ctx.clock.now(), window_days=window_days)


def pay_days_view(states: Iterable[dict], now: datetime, *, window_days: int = 90) -> dict[str, Any]:
    waits, open_waits = [], []
    for s in states:
        if s["status"] not in (Status.SETTLED.value, Status.PAID.value) or not s.get("settled_at"):
            continue
        settled = parse_iso(s["settled_at"])
        if s["status"] == Status.PAID.value and s.get("payments"):
            paid = parse_iso(s["payments"][-1]["at"]) if s["payments"][-1].get("at") else None
            if paid and (now - paid).days <= window_days:
                waits.append(max((paid - settled).total_seconds() / 86400, 0))
        elif (owed_paise(s) or 0) > 0:
            open_waits.append((now - settled).days)
    return {"avg_days": round(sum(waits) / len(waits), 1) if waits else None, "paid_jobs": len(waits),
            "longest_unpaid_days": max(open_waits) if open_waits else None, "unpaid_jobs": len(open_waits)}
