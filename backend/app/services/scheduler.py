"""The agent's clock-driven work, run every minute (and right after a demo clock jump).

Triggers: job due tomorrow -> call; overdue -> call; parchi not confirmed after 2 hours ->
WhatsApp reminder, still unconfirmed at the end of the day -> call; settled but unpaid for N days
-> nudge the owner with a one-tap "Mark paid". Two missed calls in a day become a WhatsApp
message instead. Daily fingerprint and nightly backup run at the end of the day.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any

from sqlalchemy import and_, select

from app.agent import calls as agent_calls
from app.context import AppContext
from app.core.clock import parse_iso
from app.db import anchors, calls, jobs, karigars, messages, shops
from app.domain.job import Status, owed_paise
from app.domain.units import format_mg, format_paise
from app.i18n import fmt_date, item_name, t
from app.services import ledger, notify
from app.services.store import unit_of_work

log = logging.getLogger(__name__)

OPEN = (Status.ISSUED.value, Status.CONFIRMED.value)
RETRY_AFTER = timedelta(minutes=30)
DEMO_RETRY_AFTER = timedelta(minutes=2)


def _calls_today(ctx: AppContext, job_id: str, purpose: str) -> list[dict]:
    with ctx.engine.connect() as conn:
        rows = conn.execute(select(calls).where(and_(calls.c.job_id == job_id, calls.c.purpose == purpose,
                                                     calls.c.attempt_date == ctx.clock.today().isoformat()))
                            .order_by(calls.c.created_at)).mappings().all()
    return [dict(r) for r in rows]


def _sent_today(ctx: AppContext, job_id: str, kind: str) -> bool:
    day = ctx.clock.today().isoformat()
    with ctx.engine.connect() as conn:
        rows = conn.execute(select(messages.c.created_at).where(and_(messages.c.job_id == job_id,
                                                                     messages.c.kind == kind))).all()
    return any(parse_iso(r.created_at).astimezone(ctx.clock.tz).date().isoformat() == day for r in rows)


def _last_message(ctx: AppContext, job_id: str, kinds: tuple[str, ...]) -> dict | None:
    with ctx.engine.connect() as conn:
        row = conn.execute(select(messages).where(and_(messages.c.job_id == job_id, messages.c.kind.in_(kinds)))
                           .order_by(messages.c.created_at.desc()).limit(1)).mappings().first()
    return dict(row) if row else None


def maybe_call(ctx: AppContext, job_id: str, purpose: str, *, enforce_hours: bool = True) -> str:
    """Place a call unless today's attempts say otherwise. Returns what happened."""
    today_calls = _calls_today(ctx, job_id, purpose)
    if any(c["status"] in ("ringing", "in_progress", "completed") for c in today_calls):
        return "already_called"
    retry = DEMO_RETRY_AFTER if ctx.settings.demo_mode else RETRY_AFTER
    if today_calls and ctx.clock.now() - parse_iso(today_calls[-1]["created_at"]) < retry:
        return "waiting_to_retry"
    if len(today_calls) >= ctx.settings.call_max_attempts_per_day:
        _fallback_whatsapp(ctx, job_id, purpose)
        return "whatsapp_instead"
    try:
        agent_calls.place_call(ctx, job_id=job_id, purpose=purpose, enforce_hours=enforce_hours)
    except agent_calls.CallRefused as exc:
        if exc.code == "too_many_attempts":
            _fallback_whatsapp(ctx, job_id, purpose)
            return "whatsapp_instead"
        return exc.code
    return "called"


def _fallback_whatsapp(ctx: AppContext, job_id: str, purpose: str) -> None:
    kind = f"reminder_{purpose}"
    if _sent_today(ctx, job_id, kind):
        return
    with unit_of_work(ctx.engine) as uow:
        state = uow.conn.execute(select(jobs.c.state).where(jobs.c.id == job_id)).scalar()
        k = uow.conn.execute(select(karigars).where(karigars.c.id == state["karigar_id"])).mappings().one()
        lang = k["language"]
        body = t(lang, "reminder_unconfirmed", job_no=state["job_no"], item=item_name(state["item"], lang),
                 gross=format_mg(sum(i["gross_mg"] for i in state["issues"])))
        if purpose != "unconfirmed":
            body = (f"📅 #{state['job_no']} · {item_name(state['item'], lang)} · "
                    f"{fmt_date(state['due_date'], lang)}")
        notify.queue(uow, ctx, shop_id=state["shop_id"], to_role="karigar", karigar_id=k["id"], kind=kind,
                     body=body, job_id=job_id)


def tick(ctx: AppContext, *, only_job: str | None = None) -> dict[str, Any]:
    summary: dict[str, Any] = {"calls": [], "reminders": 0, "nudges": 0, "expired": 0}
    summary["expired"] = agent_calls.expire_unanswered(ctx)
    today = ctx.clock.today()
    local = ctx.clock.local_now()
    with ctx.engine.connect() as conn:
        shop_rows = conn.execute(select(shops.c.id)).all()
        rows = conn.execute(select(jobs.c.id, jobs.c.state, jobs.c.status)).all()

    for row in rows:
        if only_job and row.id != only_job:
            continue
        s = row.state
        due = date.fromisoformat(s["due_date"])
        open_ = s["closed_seq"] is None
        # 1. Parchi not confirmed: WhatsApp after 2 hours, a call at the end of the day.
        if open_ and row.status == Status.ISSUED.value:
            parchi = _last_message(ctx, row.id, ("parchi_issued", "parchi_corrected", "parchi_top_up"))
            if parchi and ctx.clock.now() - parse_iso(parchi["created_at"]) >= \
                    timedelta(hours=ctx.settings.unconfirmed_reminder_hours):
                last_rem = _last_message(ctx, row.id, ("reminder_unconfirmed",))
                if last_rem is None or parse_iso(last_rem["created_at"]) < parse_iso(parchi["created_at"]):
                    _send_unconfirmed_reminder(ctx, s)
                    summary["reminders"] += 1
                elif local.hour >= 18:
                    summary["calls"].append((row.id, "unconfirmed", maybe_call(ctx, row.id, "unconfirmed")))
        # 2. Due tomorrow, or overdue.
        if open_ and row.status in OPEN:
            if due == today + timedelta(days=1):
                summary["calls"].append((row.id, "due_tomorrow", maybe_call(ctx, row.id, "due_tomorrow")))
            elif due < today:
                summary["calls"].append((row.id, "overdue", maybe_call(ctx, row.id, "overdue")))
        # 3. Settled but unpaid: the agent works for the karigar too.
        if row.status == Status.SETTLED.value and (owed_paise(s) or 0) > 0 and s.get("settled_at"):
            age = (ctx.clock.now() - parse_iso(s["settled_at"])).days
            if age >= ctx.settings.unpaid_nudge_days and not _sent_today(ctx, row.id, "owner_nudge_unpaid"):
                with unit_of_work(ctx.engine) as uow:
                    notify.owner_message(uow, ctx, s, "nudge_unpaid", owed=format_paise(owed_paise(s) or 0),
                                         days=age, buttons=[(f"mp:{s['job_id']}", "Mark paid")])
                summary["nudges"] += 1

    if not only_job:
        for (shop_id,) in shop_rows:
            if local.hour >= 21:
                with ctx.engine.connect() as conn:
                    has = conn.execute(select(anchors.c.day).where(and_(anchors.c.shop_id == shop_id,
                                                                        anchors.c.day == today.isoformat()))).first()
                if not has:
                    ledger.record_fingerprint(ctx, shop_id)
            if local.hour >= 23 and ctx.setting(f"last_backup:{shop_id}") != today.isoformat():
                ledger.run_backup(ctx, shop_id)
                ctx.put_setting(f"last_backup:{shop_id}", today.isoformat())
    return summary


def _send_unconfirmed_reminder(ctx: AppContext, s: dict) -> None:
    with unit_of_work(ctx.engine) as uow:
        k = uow.conn.execute(select(karigars).where(karigars.c.id == s["karigar_id"])).mappings().one()
        lang = k["language"]
        body = t(lang, "reminder_unconfirmed", job_no=s["job_no"], item=item_name(s["item"], lang),
                 gross=format_mg(sum(i["gross_mg"] for i in s["issues"])))
        from app.services.links import parchi_url

        notify.queue(uow, ctx, shop_id=s["shop_id"], to_role="karigar", karigar_id=k["id"],
                     kind="reminder_unconfirmed", body=body, job_id=s["job_id"],
                     link=parchi_url(ctx.settings, s["job_id"]),
                     buttons=[(f"c:{s['job_id']}:{s['version_seq']}", t(lang, "btn_confirm")),
                              (f"d:{s['job_id']}:{s['version_seq']}", t(lang, "btn_dispute"))])


class Scheduler:
    """APScheduler wrapper so the app can start and stop it with its lifespan."""

    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self._sched = None

    def start(self) -> None:
        from apscheduler.schedulers.background import BackgroundScheduler

        self._sched = BackgroundScheduler(daemon=True)
        self._sched.add_job(self._safe_tick, "interval", seconds=self.ctx.settings.scheduler_interval_s,
                            id="agent_tick", max_instances=1, coalesce=True)
        self._sched.start()

    def _safe_tick(self) -> None:
        try:
            tick(self.ctx)
        except Exception:
            log.exception("scheduler tick failed")

    def stop(self) -> None:
        if self._sched:
            self._sched.shutdown(wait=False)
