"""Outbound WhatsApp, as an outbox.

Messages are written in the same transaction as the event they describe (so a receipt code can
never be sent for an event that was rolled back), then sent after commit. Every message to the
karigar that answers one of his actions ends with that event's receipt code.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Connection, insert, select, update

from app.context import AppContext
from app.core.clock import parse_iso
from app.core.realtime import karigar_topic, shop_topic
from app.core.security import new_id
from app.db import karigars, messages, shops, write_begin
from app.domain.job import owed_paise
from app.domain.units import format_mg, format_paise, receipt_code
from app.i18n import fmt_date, item_name, owner_t, rate_rupees, t
from app.integrations.whatsapp import OutboundMessage
from app.services.directory import display_name
from app.services.links import parchi_url
from app.services.store import UnitOfWork

log = logging.getLogger(__name__)

WINDOW = timedelta(hours=24)


def queue(uow: UnitOfWork, ctx: AppContext, *, shop_id: str, to_role: str, kind: str, body: str,
          karigar_id: str | None = None, buttons: list[tuple[str, str]] | None = None, link: str | None = None,
          job_id: str | None = None, event: dict | None = None, template_text: str | None = None) -> str:
    mid = new_id("msg")
    uow.conn.execute(insert(messages).values(
        id=mid, shop_id=shop_id, karigar_id=karigar_id, to_role=to_role, direction="out", kind=kind, body=body,
        buttons=[{"id": b, "title": tt} for b, tt in (buttons or [])] or None, link=link, job_id=job_id,
        event_seq=event["seq"] if event else None, receipt_code=receipt_code(event["hash"]) if event else None,
        provider=ctx.whatsapp.name, status="queued", created_at=ctx.clock.now_iso(),
    ))
    uow.after_commit(lambda: dispatch(ctx, mid, template_text=template_text))
    return mid


def log_inbound(conn: Connection, ctx: AppContext, *, shop_id: str, karigar_id: str | None, to_role: str,
                body: str, provider_message_id: str | None, kind: str = "inbound", job_id: str | None = None) -> str:
    mid = new_id("msg")
    conn.execute(insert(messages).values(
        id=mid, shop_id=shop_id, karigar_id=karigar_id, to_role=to_role, direction="in", kind=kind, body=body,
        provider=ctx.whatsapp.name, provider_message_id=provider_message_id, status="received", job_id=job_id,
        created_at=ctx.clock.now_iso(),
    ))
    return mid


def _window_open(last_inbound_at: str | None, now: datetime) -> bool:
    if not last_inbound_at:
        return False
    return now - parse_iso(last_inbound_at) < WINDOW


def dispatch(ctx: AppContext, message_id: str, *, template_text: str | None = None) -> None:
    """Send one queued message. Failures are recorded on the message, never raised into a request."""
    with ctx.engine.connect() as conn:
        m = conn.execute(select(messages).where(messages.c.id == message_id)).mappings().first()
        if m is None or m["status"] != "queued":
            return
        if m["to_role"] == "karigar":
            person = conn.execute(select(karigars.c.phone, karigars.c.last_inbound_at)
                                  .where(karigars.c.id == m["karigar_id"])).first()
            phone, last_in = (person.phone, person.last_inbound_at) if person else (None, None)
        else:
            phone = conn.execute(select(shops.c.owner_phone).where(shops.c.id == m["shop_id"])).scalar()
            last_in = ctx.setting(f"owner_last_inbound:{m['shop_id']}")
    if not phone:
        _set_status(ctx, message_id, "failed", error="no phone number on record")
        return
    buttons = [(b["id"], b["title"]) for b in (m["buttons"] or [])]
    body = m["body"] + (f"\n\n{m['link']}" if m["link"] and m["link"] not in m["body"] else "")
    window = ctx.whatsapp.name == "simulator" or _window_open(last_in, ctx.clock.now())
    try:
        result = ctx.whatsapp.send(OutboundMessage(to_phone=phone, body=body, buttons=buttons,
                                                   template_text=template_text), window_open=window)
    except Exception as exc:  # a provider bug must not break the request that queued the message
        log.exception("whatsapp dispatch crashed")
        _set_status(ctx, message_id, "failed", error=f"{exc.__class__.__name__}")
        return
    _set_status(ctx, message_id, result.status, provider_id=result.provider_message_id, error=result.error)
    topic = karigar_topic(m["karigar_id"]) if m["to_role"] == "karigar" else f"owner:{m['shop_id']}"
    ctx.hub.publish(topic, {"kind": "message", "id": message_id})
    ctx.hub.publish(shop_topic(m["shop_id"]), {"kind": "message", "id": message_id, "status": result.status,
                                                "karigar_id": m["karigar_id"], "job_id": m["job_id"]})


def _set_status(ctx: AppContext, message_id: str, status: str, *, provider_id: str | None = None,
                error: str | None = None) -> None:
    with write_begin(ctx.engine) as conn:
        values: dict[str, Any] = {"status": status, "error": error}
        if provider_id:
            values["provider_message_id"] = provider_id
        conn.execute(update(messages).where(messages.c.id == message_id).values(**values))


# ------------------------------------------------------------------ composers


def _who(conn: Connection, job: dict) -> tuple[dict, dict]:
    k = conn.execute(select(karigars).where(karigars.c.id == job["karigar_id"])).mappings().first()
    s = conn.execute(select(shops).where(shops.c.id == job["shop_id"])).mappings().first()
    return dict(k), dict(s)


def _demo_suffix(ctx: AppContext, lang: str) -> str:
    return f"\n\n· {t(lang, 'demo_tag')} ·" if ctx.settings.demo_mode else ""


def parchi_message(uow: UnitOfWork, ctx: AppContext, state: dict, event: dict, *, variant: str = "issued") -> None:
    k, shop = _who(uow.conn, state)
    lang = k["language"]
    gross = sum(i["gross_mg"] for i in state["issues"])
    fine = sum(i["gross_mg"] * i["fineness"] for i in state["issues"]) // 1000
    title_key = {"issued": "parchi_title", "corrected": "parchi_title_corrected",
                 "top_up": "parchi_title_top_up"}[variant]
    body = t(lang, title_key, shop=shop["name_local"] if lang == "hi" and shop["name_local"] else shop["name"])
    body += "\n\n" + t(
        lang, "parchi_body", job_no=state["job_no"], item=item_name(state["item"], lang), gross=format_mg(gross),
        karat=state["karat"], fineness=state["fineness"], fine=format_mg(fine),
        wastage=_pct(state["wastage_bp"]), wastage_mg=format_mg(gross * state["wastage_bp"] // 10_000),
        labour=format_paise(state["labour_paise"]), due=fmt_date(state["due_date"], lang),
    )
    if variant == "top_up":
        body += "\n" + t(lang, "parchi_top_up_line", gross=format_mg(state["issues"][-1]["gross_mg"]),
                         total=format_mg(gross))
    link = parchi_url(ctx.settings, state["job_id"])
    body += "\n\n" + t(lang, "parchi_footer", link=link, code=receipt_code(event["hash"])) + _demo_suffix(ctx, lang)
    version = state["version_seq"]
    queue(uow, ctx, shop_id=state["shop_id"], to_role="karigar", karigar_id=k["id"], kind=f"parchi_{variant}",
          body=body, link=link, job_id=state["job_id"], event=event,
          buttons=[(f"c:{state['job_id']}:{version}", t(lang, "btn_confirm")),
                   (f"d:{state['job_id']}:{version}", t(lang, "btn_dispute"))],
          template_text=f"#{state['job_no']} {item_name(state['item'], lang)} {format_mg(gross)}")


def _pct(bp: int) -> str:
    whole, frac = divmod(bp, 100)
    return f"{whole}" if frac == 0 else f"{whole}.{frac:02d}".rstrip("0")


def karigar_text(uow: UnitOfWork, ctx: AppContext, state: dict, key: str, *, event: dict | None = None,
                 kind: str | None = None, buttons: list[tuple[str, str]] | None = None, **kw) -> None:
    k, shop = _who(uow.conn, state)
    lang = k["language"]
    code = receipt_code(event["hash"]) if event else ""
    body = t(lang, key, job_no=state["job_no"], code=code,
             shop=shop["name_local"] if lang == "hi" and shop["name_local"] else shop["name"], **kw)
    queue(uow, ctx, shop_id=state["shop_id"], to_role="karigar", karigar_id=k["id"], kind=kind or key, body=body,
          job_id=state["job_id"], event=event, buttons=buttons)


def settlement_message(uow: UnitOfWork, ctx: AppContext, state: dict, event: dict) -> None:
    k, _shop = _who(uow.conn, state)
    lang = k["language"]
    loss, st = state["loss"], state["settlement"]
    decision = {
        "absorb": t(lang, "decision_absorb"),
        "gold_back": t(lang, "decision_gold_back", gold=format_mg(st["gold_back_mg"])),
        "adjust_pay": t(lang, "decision_adjust_pay", amount=format_paise(-st["adjust_paise"])),
    }[st["option"]]
    excess_line = (t(lang, "excess_line_red", excess=format_mg(loss["excess_mg"]),
                     value=format_paise(loss["excess_value_paise"]))
                   if loss["excess_mg"] > 0 else t(lang, "excess_line_ok"))
    owed_after = state["labour_paise"] + st["adjust_paise"]
    body = t(lang, "settlement_title", job_no=state["job_no"]) + "\n\n" + t(
        lang, "settlement_body", issued=format_mg(loss["issued_mg"]), returned=format_mg(loss["returned_mg"]),
        agreed=format_mg(loss["agreed_wastage_mg"]), actual=format_mg(loss["actual_loss_mg"]),
        excess_line=excess_line, decision=decision, owed=format_paise(owed_after),
        rate=rate_rupees(loss["rate_paise_per_g"]), rate_source=loss["rate_source"],
        rate_date=fmt_date(loss["rate_date"], lang),
    )
    link = parchi_url(ctx.settings, state["job_id"])
    body += "\n\n" + t(lang, "parchi_footer", link=link, code=receipt_code(event["hash"])) + _demo_suffix(ctx, lang)
    queue(uow, ctx, shop_id=state["shop_id"], to_role="karigar", karigar_id=k["id"], kind="settlement", body=body,
          link=link, job_id=state["job_id"], event=event,
          buttons=[(f"sa:{state['job_id']}:{st['seq']}", t(lang, "btn_approve")),
                   (f"sd:{state['job_id']}:{st['seq']}", t(lang, "btn_disagree"))],
          template_text=f"#{state['job_no']} {format_paise(owed_after)}")


def payment_message(uow: UnitOfWork, ctx: AppContext, state: dict, event: dict) -> None:
    k, _ = _who(uow.conn, state)
    lang = k["language"]
    p = state["payments"][-1]
    karigar_text(uow, ctx, state, "payment_receipt", event=event, kind="payment_receipt",
                 amount=format_paise(p["amount_paise"]), method=t(lang, f"method_{p['method']}"),
                 date=fmt_date(p["date"], lang), owed=format_paise(owed_paise(state) or 0),
                 buttons=[(f"pd:{state['job_id']}:{p['seq']}", t(lang, "btn_not_received"))])


def owner_message(uow: UnitOfWork, ctx: AppContext, state: dict, key: str, *, buttons=None, **kw) -> None:
    k, shop = _who(uow.conn, state)
    lang = shop["language"]
    body = owner_t(lang, key, karigar=display_name(k, lang), job_no=state["job_no"], **kw)
    if not shop["owner_phone"]:
        return
    queue(uow, ctx, shop_id=state["shop_id"], to_role="owner", kind=f"owner_{key}", body=body,
          job_id=state["job_id"], buttons=buttons)


__all__ = ["dispatch", "karigar_text", "log_inbound", "owner_message", "parchi_message", "payment_message",
           "queue", "settlement_message"]
