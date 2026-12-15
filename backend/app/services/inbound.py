"""Everything the karigar (or owner) sends on WhatsApp: button taps, text, voice notes.

The real webhook and the demo phone both land here, so the demo exercises the production path.
A button only acts on a job that belongs to the sender: a forwarded or forged button id from
another number is ignored.
"""

from __future__ import annotations

import logging
import re
from datetime import timedelta
from typing import Any

from sqlalchemy import Connection, delete, insert, select

from app.context import AppContext
from app.core.clock import iso, parse_iso
from app.db import conversation_state, jobs, karigars, messages, pending_confirmations, write_begin
from app.domain.job import gold_held_mg
from app.domain.units import format_mg, format_paise, receipt_code
from app.i18n import fmt_date, item_name, owner_t, t
from app.integrations.sarvam import SpeechUnavailable
from app.integrations.whatsapp import InboundMessage
from app.services import jobs as job_cmds
from app.services import notify, records
from app.services.directory import display_name, find_by_phone, set_karigar_language, touch_inbound
from app.services.store import UnitOfWork, unit_of_work
from app.services.views import karigar_dues

log = logging.getLogger(__name__)

STATE_TTL = timedelta(hours=6)
BUTTON_RE = re.compile(r"^(c|d|sa|sd|pc|pd|mp):(job_[0-9a-f]{12}):?(\d+)?$")
VERSIONED_CONFIRM_RE = re.compile(r"c:(job_[0-9a-f]{12}):([0-9]{1,19})")

CMD_JOBS = re.compile(r"^\s*(kaam|kam|jobs?|काम|ಕೆಲಸ|ಕೆಲಸಗಳು|పని|పనులు)\s*[?.!]*\s*$", re.I)
CMD_DUES = re.compile(r"^\s*(baaki|baki|dues?|बाकी|बाक़ी|पैसा|ಬಾಕಿ|బాకీ)\s*[?.!]*\s*$", re.I)
CMD_RECORD = re.compile(r"^\s*(record|रिकॉर्ड|रेकॉर्ड|ದಾಖಲೆ|రికార్డు)\s*[?.!]*\s*$", re.I)
CMD_RECORD_OFF = re.compile(r"^\s*(record\s*(band|off|stop)|रिकॉर्ड\s*बंद|ದಾಖಲೆ\s*ನಿಲ್ಲಿಸಿ|రికార్డు\s*ఆపు)\s*$", re.I)


LANGUAGE_INPUT = {
    "english": "en", "hindi": "hi", "हिंदी": "hi", "हिन्दी": "hi", "kannada": "kn", "ಕನ್ನಡ": "kn",
    "telugu": "te", "తెలుగు": "te",
}
LANGUAGE_MENU = "Reply with a language · English / हिंदी / ಕನ್ನಡ / తెలుగు"


def _reply(ctx: AppContext, karigar: dict, body: str, *, kind: str = "reply", link: str | None = None) -> None:
    with unit_of_work(ctx.engine) as uow:
        notify.queue(uow, ctx, shop_id=karigar["shop_id"], to_role="karigar", karigar_id=karigar["id"], kind=kind,
                     body=body, link=link)


def _set_state(ctx: AppContext, karigar_id: str, kind: str, data: dict) -> None:
    with write_begin(ctx.engine) as conn:
        conn.execute(delete(conversation_state).where(conversation_state.c.karigar_id == karigar_id))
        conn.execute(insert(conversation_state).values(karigar_id=karigar_id, kind=kind, data=data,
                                                       expires_at=iso(ctx.clock.now() + STATE_TTL)))


def _pop_state(ctx: AppContext, karigar_id: str) -> dict | None:
    with write_begin(ctx.engine) as conn:
        row = conn.execute(select(conversation_state).where(conversation_state.c.karigar_id == karigar_id)) \
            .mappings().first()
        conn.execute(delete(conversation_state).where(conversation_state.c.karigar_id == karigar_id))
    if row is None or parse_iso(row["expires_at"]) <= ctx.clock.now():
        return None
    return {"kind": row["kind"], **row["data"]}


def handle_inbound(ctx: AppContext, msg: InboundMessage, *, audio: tuple[bytes, str] | None = None,
                   audio_id: str | None = None, karigar_id: str | None = None) -> dict[str, Any]:
    button = BUTTON_RE.match(msg.button_id or "")
    confirmation_id = None
    with write_begin(ctx.engine) as conn:
        who = find_by_phone(conn, msg.from_phone, karigar_id=karigar_id, job_id=button.group(2) if button else None)
        if who is None:
            log.info("whatsapp from unknown number ignored")
            return {"result": "unknown_sender"}
        role, person = who
        if role == "karigar":
            logged = notify.log_inbound(
                conn, ctx, shop_id=person["shop_id"], karigar_id=person["id"], to_role="karigar",
                body=msg.text or ("🎙 voice note" if msg.kind == "audio" else msg.kind),
                provider_message_id=msg.provider_message_id, button_id=msg.button_id,
            )
            if logged is None:
                return {"result": "duplicate"}
            touch_inbound(conn, ctx.clock, person["id"])
            if ctx.whatsapp.name in notify.INBOUND_PREFIX and msg.kind == "button" and button and button[1] == "c":
                job_id = button[2]
                state = conn.execute(select(jobs.c.state).where(
                    jobs.c.id == job_id, jobs.c.shop_id == person["shop_id"], jobs.c.karigar_id == person["id"],
                )).scalar_one_or_none()
                if state is None:
                    return {"result": "not_yours"}
                # Bind even an unversioned reply to the slip the worker could see at intake.
                version = (button[3] or str(state["version_seq"])).lstrip("0") or "0"
                if len(version) > 19 or int(version) > 2**63 - 1:
                    return {"result": "ignored"}
                conn.execute(insert(pending_confirmations).values(
                    message_id=logged, job_id=job_id, version_seq=int(version)))
                confirmation_id = logged
        else:
            logged = notify.log_inbound(conn, ctx, shop_id=person["id"], karigar_id=None, to_role="owner",
                                        body=msg.text or msg.kind, provider_message_id=msg.provider_message_id)
            if logged is None:
                return {"result": "duplicate"}
    if role == "owner":
        ctx.put_setting(f"owner_last_inbound:{person['id']}", ctx.clock.now_iso())
        return _owner(ctx, person, msg)
    ctx.hub.publish(f"karigar:{person['id']}", {"kind": "message"})

    if confirmation_id:
        return complete_confirmation(ctx, confirmation_id)
    if msg.kind == "button" and msg.button_id:
        return _button(ctx, person, msg)

    text = (msg.text or "").strip()
    if msg.kind == "audio":
        text = _transcribe(ctx, person, msg, audio)
        if text is None:
            _reply(ctx, person, t(person["language"], "dispute_prompt"))
            return {"result": "audio_not_understood"}

    language = text.casefold().removeprefix("language ").strip()
    if language in LANGUAGE_INPUT:
        chosen = LANGUAGE_INPUT[language]
        set_karigar_language(ctx, person["id"], chosen)
        _reply(ctx, person, t(chosen, "language_saved"))
        return {"result": "language_changed", "language": chosen}
    if language in ("language", "भाषा", "ಭಾಷೆ", "భాష"):
        _reply(ctx, person, LANGUAGE_MENU)
        return {"result": "language_menu"}

    pending = _pop_state(ctx, person["id"])
    if pending and text:
        if pending["kind"] == "dispute_issue":
            out = job_cmds.karigar_dispute(ctx, job_id=pending["job_id"], version_seq=pending.get("version_seq"),
                                           text=text, channel="whatsapp", audio_id=audio_id, karigar_id=person["id"])
            return {"result": out.result}
        if pending["kind"] == "settlement_dispute":
            out = job_cmds.karigar_settlement(ctx, job_id=pending["job_id"], approve=False,
                                              proposal_seq=pending.get("proposal_seq"), channel="whatsapp", text=text,
                                              karigar_id=person["id"])
            return {"result": out.result}
    return _command(ctx, person, text)


def _transcribe(ctx: AppContext, person: dict, msg: InboundMessage, audio: tuple[bytes, str] | None) -> str | None:
    try:
        if audio is None and msg.media_id:
            audio = ctx.whatsapp.download_media(msg.media_id)
        if audio is None:
            return None
        return ctx.sarvam.transcribe(audio[0], audio[1], language=person["language"]).text or None
    except (SpeechUnavailable, LookupError, OSError) as exc:
        log.info("voice note not transcribed: %s", exc)
        return None
    except Exception:  # provider errors must never drop the karigar's message silently
        log.exception("voice note download failed")
        return None


def _button(ctx: AppContext, person: dict, msg: InboundMessage) -> dict[str, Any]:
    m = BUTTON_RE.match(msg.button_id or "")
    if not m:
        return _command(ctx, person, msg.text or "")
    action, job_id, num = m.group(1), m.group(2), int(m.group(3)) if m.group(3) else None
    with ctx.engine.connect() as conn:
        job = conn.execute(select(jobs).where(jobs.c.id == job_id)).mappings().first()
    if job is None or job["karigar_id"] != person["id"]:
        log.warning("button for a job that is not the sender's was ignored")
        return {"result": "not_yours"}
    lang = person["language"]
    if action == "c":
        with unit_of_work(ctx.engine) as uow:
            return _confirm(uow, ctx, person, job_id, num, msg.provider_message_id)
    if action == "d":
        if job["state"]["status"] != "issued":
            with ctx.engine.connect() as conn:
                code = _confirmation_code(conn, job["state"])
            _reply(ctx, person, t(lang, "already_confirmed", code=code))
            return {"result": "already_answered"}
        _set_state(ctx, person["id"], "dispute_issue", {"job_id": job_id, "version_seq": num})
        _reply(ctx, person, t(lang, "dispute_prompt"), kind="dispute_prompt")
        return {"result": "awaiting_dispute_text"}
    if action == "sa":
        out = job_cmds.karigar_settlement(ctx, job_id=job_id, approve=True, proposal_seq=num, channel="whatsapp",
                                          karigar_id=person["id"])
        return {"result": out.result}
    if action == "sd":
        _set_state(ctx, person["id"], "settlement_dispute", {"job_id": job_id, "proposal_seq": num})
        _reply(ctx, person, t(lang, "settlement_dispute_prompt"), kind="dispute_prompt")
        return {"result": "awaiting_dispute_text"}
    if action == "pc" and num is not None:
        out = job_cmds.verify_payment(ctx, job_id=job_id, payment_seq=num, karigar_id=person["id"],
                                     channel="whatsapp")
        return {"result": out.result}
    if action == "pd" and num is not None:
        out = job_cmds.karigar_dispute_payment(ctx, job_id=job_id, payment_seq=num, text="not received",
                                               channel="whatsapp", karigar_id=person["id"])
        return {"result": out.result}
    return {"result": "ignored"}


def complete_confirmation(ctx: AppContext, message_id: str) -> dict[str, Any]:
    """Consume the pending command, append the event and queue its receipt in one commit."""
    with unit_of_work(ctx.engine) as uow:
        pending = uow.conn.execute(delete(pending_confirmations).where(
            pending_confirmations.c.message_id == message_id).returning(
                pending_confirmations.c.job_id, pending_confirmations.c.version_seq)).first()
        if pending is None:
            return {"result": "duplicate"}
        sender = uow.conn.execute(select(karigars, messages.c.provider_message_id).join(
            messages, messages.c.karigar_id == karigars.c.id).where(
                messages.c.id == message_id, messages.c.shop_id == karigars.c.shop_id,
                karigars.c.erased_at.is_(None)).with_for_update(of=karigars)).mappings().first()
        if sender is None:
            return {"result": "unknown_sender"}
        return _confirm(uow, ctx, dict(sender), pending.job_id, pending.version_seq, sender["provider_message_id"])


def confirm_simulated_button(uow: UnitOfWork, ctx: AppContext, person: dict, msg: InboundMessage,
                             job_id: str, version: int) -> dict[str, Any]:
    """Commit the chat reply and job confirmation with the simulator's idempotency result."""
    conn = uow.conn
    owns_job = conn.execute(select(jobs.c.id).where(
        jobs.c.id == job_id, jobs.c.shop_id == person["shop_id"], jobs.c.karigar_id == person["id"],
    )).scalar_one_or_none()
    if owns_job is None:
        return {"result": "not_yours"}
    notify.log_inbound(conn, ctx, shop_id=person["shop_id"], karigar_id=person["id"], to_role="karigar",
                       body=msg.text or msg.kind, provider_message_id=msg.provider_message_id,
                       button_id=msg.button_id)
    touch_inbound(conn, ctx.clock, person["id"])
    uow.after_commit(lambda: ctx.hub.publish(f"karigar:{person['id']}", {"kind": "message"}))
    return _confirm(uow, ctx, person, job_id, version, msg.provider_message_id)


def _confirm(uow: UnitOfWork, ctx: AppContext, person: dict, job_id: str, version: int | None,
             provider_id: str | None) -> dict[str, Any]:
    from app.services.links import parchi_url

    out = job_cmds.karigar_confirm(ctx, job_id=job_id, version_seq=version, channel="whatsapp",
                                   message_id=provider_id, karigar_id=person["id"], transaction=uow)
    if out.result == "already_confirmed":
        body = t(person["language"], "already_confirmed", code=_confirmation_code(uow.conn, out.job))
    elif out.result == "stale_version":
        body = t(person["language"], "stale_parchi", link=parchi_url(ctx.settings, job_id))
    else:
        return {"result": out.result}
    notify.queue(uow, ctx, shop_id=person["shop_id"], to_role="karigar", karigar_id=person["id"], kind="reply",
                 body=body)
    return {"result": out.result}


def _confirmation_code(conn: Connection, state: dict) -> str:
    from app.db import events

    if not state.get("confirmations"):
        return "—"
    seq = state["confirmations"][-1]["seq"]
    h = conn.execute(select(events.c.hash).where(events.c.job_id == state["job_id"], events.c.seq == seq)).scalar()
    return receipt_code(h) if h else "—"


def _command(ctx: AppContext, person: dict, text: str) -> dict[str, Any]:
    lang = person["language"]
    if CMD_RECORD_OFF.match(text):
        records.revoke_all(ctx, person["id"])
        _reply(ctx, person, t(lang, "cmd_record_off"))
        return {"result": "record_off"}
    if CMD_RECORD.match(text):
        share = records.create_share(ctx, person["id"])
        _reply(ctx, person, t(lang, "cmd_record", link=share["url"]), kind="record_link")
        return {"result": "record_link"}
    if CMD_JOBS.match(text):
        with ctx.engine.connect() as conn:
            states = [s for (s,) in conn.execute(select(jobs.c.state).where(jobs.c.karigar_id == person["id"])).all()
                      if s["closed_seq"] is None]
        if not states:
            _reply(ctx, person, t(lang, "cmd_jobs_none"))
        else:
            lines = [t(lang, "cmd_jobs_line", job_no=s["job_no"], item=item_name(s["item"], lang),
                       held=format_mg(gold_held_mg(s)), due=fmt_date(s["due_date"], lang))
                     for s in sorted(states, key=lambda s: s["due_date"])]
            _reply(ctx, person, t(lang, "cmd_jobs_head") + "\n" + "\n".join(lines))
        return {"result": "jobs"}
    if CMD_DUES.match(text):
        with ctx.engine.connect() as conn:
            dues = karigar_dues(conn, person["id"])
        if dues["total_paise"] <= 0:
            _reply(ctx, person, t(lang, "cmd_dues_none"))
        else:
            lines = "\n".join(t(lang, "cmd_dues_line", job_no=x["job_no"], owed=format_paise(x["owed_paise"]))
                              for x in dues["lines"])
            _reply(ctx, person, t(lang, "cmd_dues", total=format_paise(dues["total_paise"]), lines=lines))
        return {"result": "dues"}
    if len(text.split()) >= 2:
        from app.db import shops
        from app.services.assistant import answer_karigar

        with ctx.engine.connect() as conn:
            shop = conn.execute(select(shops).where(shops.c.id == person["shop_id"])).mappings().one()
        shop_name = shop["name_local"] if lang == "hi" and shop["name_local"] else shop["name"]
        answer = answer_karigar(ctx, person, text, shop_name=shop_name)
        if answer:
            _reply(ctx, person, answer, kind="ai_answer")
            return {"result": "ai_answer", "provider": ctx.ai.last_provider}
    _reply(ctx, person, t(lang, "help", name=display_name(person, lang)), kind="help")
    return {"result": "help"}


def _owner(ctx: AppContext, shop: dict, msg: InboundMessage) -> dict[str, Any]:
    m = BUTTON_RE.match(msg.button_id or "")
    if not (m and m.group(1) == "mp"):
        return {"result": "owner_message_logged"}
    job_id = m.group(2)
    with ctx.engine.connect() as conn:
        job = conn.execute(select(jobs).where(jobs.c.id == job_id, jobs.c.shop_id == shop["id"])).mappings().first()
    if job is None:
        return {"result": "not_yours"}
    from app.domain.job import owed_paise

    owed = owed_paise(job["state"]) or 0
    if owed <= 0:
        return {"result": "nothing_owed"}
    out = job_cmds.record_payment(ctx, shop_id=shop["id"], job_id=job_id, amount_paise=owed, on=ctx.clock.today(),
                                  method="other", reference="marked paid on WhatsApp", channel="whatsapp")
    with unit_of_work(ctx.engine) as uow:
        notify.owner_message(uow, ctx, out.job, "marked_paid", amount=format_paise(owed))
    return {"result": "paid"}


__all__ = ["handle_inbound", "owner_t"]
