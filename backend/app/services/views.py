"""Read models: what each screen needs, shaped once on the server.

Owner views carry everything. Karigar views (parchi, portal) carry only his own job facts.
Work-record views carry totals only: no shop names, gold values or rupee amounts.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import JSON, TIMESTAMP, Connection, and_, cast, func, select

from app.context import AppContext
from app.core.clock import iso, parse_iso
from app.db import calls, events, gold_rates, jobs, karigars, messages, refiner_requests, shops
from app.domain.job import (
    EventType,
    Status,
    awaiting_confirmation,
    gold_held_mg,
    gold_outstanding_mg,
    issued_gross_mg,
    owed_paise,
    paid_paise,
    pending_due_proposal,
    return_event_mg,
    returned_gross_mg,
)
from app.domain.units import receipt_code
from app.services.desk import pay_days_view
from app.services.directory import display_name, latest_rates
from app.services.links import parchi_url, portal_url


def _fine_mg(state: dict) -> int:
    return sum(i["gross_mg"] * i["fineness"] for i in state["issues"]) // 1000


def flags(state: dict, today: date) -> list[str]:
    out = []
    due = date.fromisoformat(state["due_date"])
    open_ = state["closed_seq"] is None
    if awaiting_confirmation(state):
        out.append("not_confirmed")
    if state["status"] == Status.DISPUTED:
        out.append("disputed")
    if open_ and due < today:
        out.append("overdue")
    elif open_ and due == today:
        out.append("due_today")
    elif open_ and due == today + timedelta(days=1):
        out.append("due_tomorrow")
    prop = pending_due_proposal(state)
    if prop:
        out.append("date_change_pending")
        if prop.get("risk"):
            out.append("occasion_risk")
    if state.get("loss") and state["loss"]["verdict"] == "red" and state["status"] == Status.LOSS_CHECKED:
        out.append("loss_red")
    st = state.get("settlement")
    if st and st.get("dispute") and state["status"] == Status.LOSS_CHECKED:
        out.append("settlement_disputed")
    if st and state["status"] == Status.LOSS_CHECKED and st["approvals"]["owner"] and not st["approvals"]["karigar"]:
        out.append("waiting_karigar_settlement")
    if any(p.get("dispute") for p in state["payments"]):
        out.append("payment_disputed")
    if state["problems"] and open_:
        out.append("problem_reported")
    if state["callbacks"] and open_:
        out.append("callback_requested")
    return out


def job_card(state: dict, karigar: dict | None, today: date) -> dict[str, Any]:
    return {
        "id": state["job_id"], "job_no": state["job_no"], "item": state["item"], "karat": state["karat"],
        "fineness": state["fineness"], "status": state["status"], "due_date": state["due_date"],
        "issued_mg": issued_gross_mg(state), "fine_mg": _fine_mg(state), "wastage_bp": state["wastage_bp"],
        "labour_paise": state["labour_paise"], "gold_held_mg": gold_held_mg(state),
        "returned_gold_mg": returned_gross_mg(state), "outstanding_gold_mg": gold_outstanding_mg(state),
        "owed_paise": owed_paise(state), "verdict": (state.get("loss") or {}).get("verdict"),
        "excess_mg": (state.get("loss") or {}).get("excess_mg"),
        "karigar": {"id": state["karigar_id"], "name": display_name(karigar)},
        "flags": flags(state, today), "occasion": state.get("occasion"), "updated_at": state["last_at"],
    }


def _event_view(e: dict) -> dict[str, Any]:
    return {"seq": e["seq"], "type": e["type"], "actor": e["actor"], "channel": e["channel"],
            "created_at": e["created_at"], "payload": e["payload"], "receipt_code": receipt_code(e["hash"])}


def _term_change_view(change: dict, *, public: bool = False) -> dict:
    """Expose only the old accounting fields needed to review a correction."""
    out = {key: value for key, value in change.items() if key != "basis" or not public}
    if change["kind"] != "correction":
        return out
    basis = change.get("basis", {})
    payload = change["payload"]
    target = next((row for row in [*basis.get("issues", []), *basis.get("returns", [])]
                   if row["seq"] == payload.get("target_seq")), {})
    allowed = {"gross_mg", "piece_mg", "stones_mg", "scrap_mg", "dust_mg", "dust_recovered_fine_mg",
               "fineness", "karat", "item", "labour_paise", "wastage_bp"}
    before = {}
    for key in payload.get("changes", {}):
        if key not in allowed:
            continue
        source = basis if key in {"karat", "item", "labour_paise", "wastage_bp"} else target
        if key in source and (source[key] is None or type(source[key]) in (int, str)):
            before[key] = source[key]
    out["before"] = before
    return out


def job_detail(ctx: AppContext, conn: Connection, job_row: dict) -> dict[str, Any]:
    state = job_row["state"]
    k = conn.execute(select(karigars).where(karigars.c.id == state["karigar_id"])).mappings().first()
    evs = conn.execute(select(events).where(events.c.job_id == state["job_id"]).order_by(events.c.seq)).mappings()
    call_rows = conn.execute(select(calls).where(calls.c.job_id == state["job_id"]).order_by(calls.c.created_at))
    msg_rows = conn.execute(select(*_JOB_MESSAGE_COLUMNS)
                            .where(messages.c.job_id == state["job_id"])
                            .order_by(messages.c.created_at, messages.c.event_seq, messages.c.id))
    return _job_detail_view(ctx, state, k, evs, call_rows.mappings(), msg_rows.mappings())


_JOB_MESSAGE_COLUMNS = (messages.c.id, messages.c.kind, messages.c.status, messages.c.direction,
                        messages.c.created_at, messages.c.error, messages.c.to_role,
                        messages.c.provider, messages.c.event_seq)


def _json_rows(query):
    ordered = query.correlate(jobs).subquery()
    return select(func.json_agg(ordered.table_valued(), type_=JSON)).select_from(ordered).scalar_subquery()


def postgres_job_detail(ctx: AppContext, conn: Connection, shop_id: str, job_id: str) -> dict[str, Any] | None:
    """Read all collections in one round trip, keeping each collection independent."""
    from app.services import gst, refiner

    def job_rows(table, *order, columns=None):
        return _json_rows(select(*(columns or (table,))).where(
            table.c.job_id == jobs.c.id, table.c.shop_id == jobs.c.shop_id,
        ).order_by(*order))

    issued_at = cast(jobs.c.state["issued_at"].as_string(), TIMESTAMP(timezone=True))
    issued_day = func.to_char(func.timezone(ctx.settings.timezone, issued_at), "YYYY-MM-DD")
    rate = select(gold_rates.c.paise_per_g).where(
        gold_rates.c.shop_id == jobs.c.shop_id,
        gold_rates.c.karat == jobs.c.state["karat"].as_integer(),
        gold_rates.c.date <= issued_day,
    ).order_by(gold_rates.c.date.desc()).limit(1).correlate(jobs).scalar_subquery()
    query = select(
        jobs.c.state, shops.c.gstin, rate.label("rate"),
        karigars.c.id.label("worker_id"), karigars.c.name, karigars.c.name_local, karigars.c.erased_at,
        karigars.c.phone, karigars.c.language, karigars.c.upi_id,
        job_rows(events, events.c.seq).label("events"),
        job_rows(calls, calls.c.created_at).label("calls"),
        job_rows(messages, messages.c.created_at, messages.c.event_seq, messages.c.id,
                 columns=_JOB_MESSAGE_COLUMNS).label("messages"),
        job_rows(refiner_requests, refiner_requests.c.created_at).label("refiners"),
    ).select_from(jobs.join(shops, shops.c.id == jobs.c.shop_id).outerjoin(
        karigars, and_(karigars.c.id == jobs.c.karigar_id, karigars.c.shop_id == jobs.c.shop_id),
    )).where(jobs.c.id == job_id, jobs.c.shop_id == shop_id)
    row = conn.execute(query).mappings().first()
    if row is None:
        return None
    state = row["state"]
    worker = None
    if row["worker_id"]:
        worker = {field: row[field] for field in ("name", "name_local", "erased_at", "phone", "language", "upi_id")}
        worker["id"] = row["worker_id"]
    day = parse_iso(state["issued_at"]).astimezone(ctx.clock.tz).date()
    weight = state["issues"][0]["gross_mg"] if state.get("issues") else 0
    value = weight * row["rate"] // 1000 if row["rate"] is not None else None
    return {
        **_job_detail_view(ctx, state, worker, row["events"] or [], row["calls"] or [], row["messages"] or []),
        "refiner": refiner.job_refiner_view(ctx, state, row["refiners"] or []),
        "challan": gst.challan_view(state, day, row["gstin"], value),
    }


def _job_detail_view(ctx: AppContext, state: dict, k, evs, call_rows, msg_rows) -> dict[str, Any]:
    return {
        **job_card(state, dict(k) if k else None, ctx.clock.today()),
        "karigar": {"id": state["karigar_id"], "name": display_name(k), "phone": k["phone"] if k else None,
                    "language": k["language"] if k else None, "upi_id": k.get("upi_id") if k else None},
        "state": {**state, "term_changes": [_term_change_view(change) for change in state.get("term_changes", [])]},
        "timeline": [_event_view(dict(e)) for e in evs],
        "calls": [_call_view(dict(c)) for c in call_rows],
        "messages": [dict(m) for m in msg_rows],
        "parchi_url": parchi_url(ctx.settings, state["job_id"]),
        "paid_paise": paid_paise(state),
    }


def _call_view(c: dict) -> dict[str, Any]:
    fields = ("id", "direction", "purpose", "transport", "status", "transcript", "summary", "outcome", "created_at",
              "started_at", "ended_at", "attempt_date")
    return {k: c[k] for k in fields} | {"trace": c.get("trace") or []}


def parchi_view(ctx: AppContext, conn: Connection, job_row: dict) -> dict[str, Any]:
    """What the karigar (or a judge playing him) sees on the parchi link."""
    state = job_row["state"]
    k = conn.execute(select(karigars).where(karigars.c.id == state["karigar_id"])).mappings().first()
    from app.services.directory import get_shop

    shop = get_shop(conn, state["shop_id"])
    evs = [dict(e) for e in conn.execute(select(events).where(events.c.job_id == state["job_id"])
                                         .order_by(events.c.seq)).mappings()]
    by_seq = {e["seq"]: e for e in evs}
    version = by_seq.get(state["version_seq"])
    confirmed = by_seq.get(state["confirmations"][-1]["seq"]) if state["confirmations"] else None
    st = state.get("settlement")
    all_owed = karigar_dues(conn, state["karigar_id"])
    return {
        "shop": {"name": shop["name"], "name_local": shop["name_local"]},
        "karigar": {"name": display_name(k), "name_local": k["name_local"] if k else None,
                    "language": k["language"] if k else "en"},
        "job": {
            "job_no": state["job_no"], "item": state["item"], "karat": state["karat"], "fineness": state["fineness"],
            "issues": [{"kind": i["kind"], "gross_mg": i["gross_mg"], "fineness": i["fineness"]}
                       for i in state["issues"]],
            "issued_mg": issued_gross_mg(state), "fine_mg": _fine_mg(state), "wastage_bp": state["wastage_bp"],
            "labour_paise": state["labour_paise"], "due_date": state["due_date"], "status": state["status"],
            "issued_at": state["issued_at"],
        },
        "term_changes": [_term_change_view(change, public=True) for change in state.get("term_changes", [])],
        "version_seq": state["version_seq"],
        "receipt": {"id": f"HGH-{state['job_no']:04d}-{state['version_seq']}",
                    "code": receipt_code(version["hash"]) if version else None},
        "owner_side": {"at": version["created_at"] if version else None},
        "karigar_side": {
            "confirmed": state["status"] != Status.ISSUED and state["status"] != Status.DISPUTED
                         and state["confirmed_seq"] is not None,
            "at": confirmed["created_at"] if confirmed else None,
            "code": receipt_code(confirmed["hash"]) if confirmed else None,
            "channel": confirmed["channel"] if confirmed else None,
        },
        "disputes": [{"text": d["text"], "at": d["at"], "resolved": d["resolved_by_seq"] is not None}
                     for d in state["disputes"]],
        "returns": [{"returned_gold_mg": return_event_mg(r), **{
            key: r[key] for key in ("return_no", "piece_mg", "stones_mg", "scrap_mg", "dust_mg")
        }} for r in state["returns"]],
        "loss": _karigar_loss(state),
        "settlement": None if not st else {
            "seq": st["seq"], "option": st["option"], "adjust_paise": st["adjust_paise"],
            "gold_back_mg": st["gold_back_mg"], "owner_approved": bool(st["approvals"]["owner"]),
            "karigar_approved": bool(st["approvals"]["karigar"]), "disputed": st["dispute"] is not None,
            "owed_after_paise": state["labour_paise"] + st["adjust_paise"],
        },
        "payments": [{"seq": p["seq"], "amount_paise": p["amount_paise"], "date": p["date"], "method": p["method"],
                      "disputed": p["dispute"] is not None, "confirmed": bool(p.get("confirmed")),
                      "bank_matched": bool(p.get("bank_match"))} for p in state["payments"]],
        "owed_paise": owed_paise(state),
        "total_owed_paise": all_owed["total_paise"],
        "can_confirm": state["status"] == Status.ISSUED,
        "can_settle": bool(st) and state["status"] == Status.LOSS_CHECKED and not st["approvals"]["karigar"]
                      and st["dispute"] is None,
        "demo": ctx.settings.demo_mode,
    }


def _karigar_loss(state: dict) -> dict | None:
    loss = state.get("loss")
    if not loss:
        return None
    keep = ("issued_mg", "returned_mg", "piece_net_mg", "scrap_mg", "dust_mg", "actual_loss_mg", "agreed_wastage_mg",
            "excess_mg", "excess_value_paise", "rate_paise_per_g", "rate_karat", "rate_date", "rate_source", "verdict",
            "dust_unrefined", "basis")
    return {k: loss[k] for k in keep if k in loss}


def karigar_dues(conn: Connection, karigar_id: str) -> dict[str, Any]:
    rows = conn.execute(select(jobs.c.state).where(jobs.c.karigar_id == karigar_id)).all()
    lines, total, held, pending_labour = [], 0, 0, 0
    for (state,) in rows:
        owed = owed_paise(state)
        held += gold_held_mg(state)
        if owed is None:
            if state["status"] != Status.PAID:
                pending_labour += state["labour_paise"]
            continue
        if owed > 0:
            total += owed
            lines.append({"job_id": state["job_id"], "job_no": state["job_no"], "owed_paise": owed,
                          "since": state["settled_at"]})
    return {"total_paise": total, "lines": sorted(lines, key=lambda x: x["job_no"]), "gold_held_mg": held,
            "labour_pending_settlement_paise": pending_labour}


def karigar_summary(ctx: AppContext, conn: Connection, k: dict) -> dict[str, Any]:
    dues = karigar_dues(conn, k["id"])
    open_jobs = conn.execute(select(jobs.c.state).where(and_(jobs.c.karigar_id == k["id"]))).all()
    open_count = sum(1 for (s,) in open_jobs if s["closed_seq"] is None)
    return {
        "id": k["id"], "name": k["name"], "name_local": k["name_local"], "phone": k["phone"],
        "language": k["language"], "calls_consent": bool(k["calls_consent_at"]),
        "calls_consent_at": k["calls_consent_at"], "erased": bool(k["erased_at"]), "created_at": k["created_at"],
        "owed_paise": dues["total_paise"], "gold_held_mg": dues["gold_held_mg"], "open_jobs": open_count,
        "portal_url": portal_url(ctx.settings, k["id"]) if not k["erased_at"] else None,
        "pin_set": bool(k["pin_hash"]),
        "pin_locked": bool(k["locked_until"]) and k["locked_until"] > ctx.clock.now_iso(),
        "upi_id": k.get("upi_id"),
    }


def owner_job_detail(ctx: AppContext, conn: Connection, shop_id: str, job_id: str) -> dict[str, Any] | None:
    """What GET /api/jobs/{id} returns; also pushed on the owner's live stream. None when the job is not this shop's."""
    if conn.dialect.name == "postgresql":
        return postgres_job_detail(ctx, conn, shop_id, job_id)
    row = conn.execute(select(jobs).where(jobs.c.id == job_id, jobs.c.shop_id == shop_id)).mappings().first()
    if row is None:
        return None
    out = job_detail(ctx, conn, dict(row))
    from app.services import gst, refiner

    challan = gst.job_challan(ctx, conn, shop_id, out["state"])
    return {**out, "refiner": refiner.for_job(ctx, job_id, conn, out["state"]), "challan": challan}


def today_view(ctx: AppContext, conn: Connection, shop_id: str) -> dict[str, Any]:
    today = ctx.clock.today()
    month_start = today.replace(day=1)
    next_month = (month_start + timedelta(days=32)).replace(day=1)
    start = iso(datetime.combine(month_start, time.min, ctx.clock.tz))
    end = iso(datetime.combine(next_month, time.min, ctx.clock.tz))
    issue_events_this_month = set(conn.scalars(select(events.c.seq).where(
        events.c.shop_id == shop_id, events.c.created_at >= start, events.c.created_at < end,
        events.c.type.in_((EventType.JOB_ISSUED, EventType.TOP_UP_ISSUED, EventType.TERMS_CHANGE_DECIDED)),
    )))
    rows = conn.execute(select(jobs.c.state).where(jobs.c.shop_id == shop_id)).all()
    ks = {r["id"]: dict(r) for r in conn.execute(select(karigars).where(karigars.c.shop_id == shop_id)).mappings()}
    rates = {r["karat"]: r for r in latest_rates(conn, shop_id, today.isoformat())}
    cards = []
    issued_month_mg = held_mg = held_value = owed_total = 0
    for (state,) in rows:
        card = job_card(state, ks.get(state["karigar_id"]), today)
        cards.append(card)
        issued_month_mg += sum(i["gross_mg"] for i in state["issues"] if i["seq"] in issue_events_this_month)
        h = gold_held_mg(state)
        held_mg += h
        rate = rates.get(state["karat"])
        if rate:
            held_value += h * rate["paise_per_g"] // 1000
        if card["owed_paise"]:
            owed_total += card["owed_paise"]

    def having(flag):
        return [c for c in cards if flag in c["flags"]]

    open_cards = sorted((c for c in cards if c["status"] in (Status.ISSUED, Status.CONFIRMED, Status.DISPUTED)),
                        key=lambda c: c["due_date"])
    red_flags = [c for c in cards if {"loss_red", "disputed", "settlement_disputed", "payment_disputed",
                                       "occasion_risk", "problem_reported", "overdue"} & set(c["flags"])]
    return {
        "today": today.isoformat(),
        "local_hour": ctx.clock.local_now().hour,
        "clock_offset_s": ctx.clock.offset_s,
        "pay_days": pay_days_view((state for (state,) in rows), ctx.clock.now()),
        "totals": {"issued_this_month_mg": issued_month_mg, "with_karigars_mg": held_mg,
                   "with_karigars_value_paise": held_value, "owed_to_karigars_paise": owed_total},
        "due_today": having("due_today"),
        "due_tomorrow": having("due_tomorrow"),
        "awaiting_confirmation": having("not_confirmed"),
        "awaiting_settlement": [c for c in cards if c["status"] in (Status.RETURNED, Status.LOSS_CHECKED)],
        "date_changes": having("date_change_pending"),
        "red_flags": red_flags,
        "open_jobs": open_cards,
        "recent": sorted(cards, key=lambda c: c["updated_at"] or "", reverse=True)[:8],
        "rates": [{"karat": r["karat"], "paise_per_g": r["paise_per_g"], "date": r["date"], "source": r["source"]}
                  for r in rates.values()],
    }


def list_jobs(ctx: AppContext, conn: Connection, shop_id: str, *, status: str | None = None,
              karigar_id: str | None = None) -> list[dict[str, Any]]:
    q = select(jobs.c.state).where(jobs.c.shop_id == shop_id)
    if status:
        q = q.where(jobs.c.status == status)
    if karigar_id:
        q = q.where(jobs.c.karigar_id == karigar_id)
    ks = {r["id"]: dict(r) for r in conn.execute(select(karigars).where(karigars.c.shop_id == shop_id)).mappings()}
    today = ctx.clock.today()
    cards = [job_card(s, ks.get(s["karigar_id"]), today) for (s,) in conn.execute(q).all()]
    return sorted(cards, key=lambda c: c["job_no"], reverse=True)
