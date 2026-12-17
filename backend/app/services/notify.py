"""Outbound WhatsApp, as an outbox.

Messages are written in the same transaction as the event they describe (so a receipt code can
never be sent for an event that was rolled back), then sent after commit. Every message to the
karigar that answers one of his actions ends with that event's receipt code.
"""

from __future__ import annotations

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from hashlib import sha256

from sqlalchemy import Connection, insert, or_, select, update
from sqlalchemy.exc import IntegrityError

from app.context import AppContext
from app.core.clock import iso, parse_iso
from app.core.realtime import karigar_topic, shop_topic
from app.core.security import new_id
from app.db import karigars, messages, pending_confirmations, shops, write_begin
from app.domain.job import owed_paise
from app.domain.units import format_mg, format_paise, receipt_code
from app.i18n import fmt_date, item_name, owner_t, rate_rupees, t
from app.integrations.whatsapp import OutboundMessage, StatusUpdate
from app.services.directory import display_name
from app.services.links import parchi_url
from app.services.store import UnitOfWork

log = logging.getLogger(__name__)

# One worker, so messages leave in the order they were written.
_sender = ThreadPoolExecutor(max_workers=1, thread_name_prefix="message-send")


def _send_soon(ctx: AppContext, message_id: str) -> None:
    """On the far production database a send is two more transactions (~0.8 s): send after the response instead of
    making the person who tapped wait. The message is already committed as queued, so nothing is lost if the send
    fails. SQLite (tests, local runs) sends inline, so a test sees the result at once."""
    if ctx.engine.dialect.name != "postgresql":
        dispatch(ctx, message_id)
        return

    def run() -> None:
        try:
            dispatch(ctx, message_id)
        except Exception:  # the message stays queued/sending for the retry sweep; never lost
            log.exception("message send failed: %s", message_id)

    _sender.submit(run)


def wait_for_sends(timeout: float = 10.0) -> None:
    """Return once every send queued so far has run (one worker, so a no-op job finishes last)."""
    _sender.submit(lambda: None).result(timeout)

WINDOW = timedelta(hours=24)
INBOUND_PREFIX = {"openwa": "owa_", "meta": "mwa_"}


def queue(uow: UnitOfWork, ctx: AppContext, *, shop_id: str, to_role: str, kind: str, body: str,
          karigar_id: str | None = None, buttons: list[tuple[str, str]] | None = None, link: str | None = None,
          job_id: str | None = None, event: dict | None = None, template_text: str | None = None) -> str:
    mid = new_id("msg")
    if karigar_id and to_role == "karigar":
        known = uow.rows.get(("karigar", karigar_id))
        language = known["language"] if known else uow.conn.execute(
            select(karigars.c.language).where(karigars.c.id == karigar_id)).scalar()
    else:
        language = uow.conn.execute(select(shops.c.language).where(shops.c.id == shop_id)).scalar()
    uow.conn.execute(insert(messages).values(
        id=mid, shop_id=shop_id, karigar_id=karigar_id, to_role=to_role, direction="out", kind=kind, body=body,
        buttons=[{"id": b, "title": tt} for b, tt in (buttons or [])] or None, link=link, job_id=job_id,
        event_seq=event["seq"] if event else None, receipt_code=receipt_code(event["hash"]) if event else None,
        provider="simulator" if shop_id.startswith("shop_jury_") else ctx.whatsapp.name,
        status="queued", created_at=ctx.clock.now_iso(),
        template_text=template_text, language=language or "en",
    ))
    if ctx.wake_whatsapp is not None:
        uow.after_commit(ctx.wake_whatsapp)
    else:
        uow.after_commit(lambda: _send_soon(ctx, mid))
    return mid


def log_inbound(conn: Connection, ctx: AppContext, *, shop_id: str, karigar_id: str | None, to_role: str,
                body: str, provider_message_id: str | None, kind: str = "inbound", job_id: str | None = None,
                button_id: str | None = None) -> str | None:
    prefix = INBOUND_PREFIX.get(ctx.whatsapp.name)
    if prefix and provider_message_id:
        # Older Meta rows used random IDs. The deterministic PK also covers concurrent deliveries.
        if ctx.whatsapp.name == "meta" and conn.scalar(select(messages.c.id).where(
            messages.c.provider == "meta", messages.c.direction == "in",
            messages.c.provider_message_id == provider_message_id,
        ).limit(1)):
            return None
        mid = prefix + sha256(provider_message_id.encode()).hexdigest()[:36]
    else:
        mid = new_id("msg")
    stmt = insert(messages).values(
        id=mid, shop_id=shop_id, karigar_id=karigar_id, to_role=to_role, direction="in", kind=kind, body=body,
        provider=ctx.whatsapp.name, provider_message_id=provider_message_id, status="received", job_id=job_id,
        created_at=ctx.clock.now_iso(), buttons=[{"id": button_id, "title": body}] if button_id else None,
    )
    if prefix and provider_message_id:
        try:
            with conn.begin_nested():
                conn.execute(stmt)
        except IntegrityError:
            if conn.execute(select(messages.c.id).where(messages.c.id == mid)).scalar():
                return None
            raise
    else:
        conn.execute(stmt)
    return mid


def _window_open(last_inbound_at: str | None, now: datetime) -> bool:
    if not last_inbound_at:
        return False
    return now - parse_iso(last_inbound_at) < WINDOW


def _publish(ctx: AppContext, row, status: str) -> None:
    data = {"kind": "message", "id": row["id"], "status": status,
            "karigar_id": row["karigar_id"], "job_id": row["job_id"]}
    if row["to_role"] == "karigar" and row["karigar_id"]:
        ctx.hub.publish(karigar_topic(row["karigar_id"]), data)
    else:
        ctx.hub.publish(f"owner:{row['shop_id']}", data)
    ctx.hub.publish(shop_topic(row["shop_id"]), data)


def dispatch(ctx: AppContext, message_id: str) -> None:
    """Claim once before sending. An uncertain response is kept for reconciliation."""
    allowed = (messages.c.id == message_id, messages.c.status == "queued",
               messages.c.provider == ctx.whatsapp.name, messages.c.direction == "out")
    with write_begin(ctx.engine) as conn:
        claim = conn.execute(update(messages).where(*allowed).values(
            status="sending", attempted_at=iso(datetime.now(UTC)),
        ))
        if claim.rowcount != 1:
            return
        row = conn.execute(select(messages).where(messages.c.id == message_id)).mappings().one()
        if row["to_role"] == "karigar":
            person = conn.execute(select(karigars.c.phone, karigars.c.last_inbound_at)
                                  .where(karigars.c.id == row["karigar_id"])).first()
            phone, last_in = (person.phone, person.last_inbound_at) if person else (None, None)
        else:
            phone = conn.execute(select(shops.c.owner_phone).where(shops.c.id == row["shop_id"])).scalar()
            last_in = None
    if ctx.whatsapp.name != "simulator":
        _publish(ctx, row, "sending")
    if row["to_role"] == "owner":
        last_in = ctx.setting(f"owner_last_inbound:{row['shop_id']}")
    status, provider_id, error = "failed", None, "no phone number on record"
    if phone:
        buttons = [(b["id"], b["title"]) for b in (row["buttons"] or [])]
        body = row["body"] + (f"\n\n{row['link']}" if row["link"] and row["link"] not in row["body"] else "")
        window = ctx.whatsapp.name == "simulator" or _window_open(last_in, ctx.clock.now())
        try:
            result = ctx.whatsapp.send(OutboundMessage(
                to_phone=phone, body=body, buttons=buttons, template_text=row["template_text"],
                language=row["language"] or "en", callback_ref=message_id,
            ), window_open=window)
            status, provider_id, error = result.status, result.provider_message_id, result.error
        except Exception as exc:
            log.warning("whatsapp dispatch did not complete: %s", type(exc).__name__)
            status, error = "unknown", "provider response unavailable"
    with write_begin(ctx.engine) as conn:
        changed = conn.execute(update(messages).where(messages.c.id == message_id, messages.c.status == "sending")
                               .values(status=status, error=error, provider_message_id=provider_id)).rowcount
    if changed:
        _publish(ctx, row, status)


_PREVIOUS = {
    "sent": ("sending", "unknown", "accepted"),
    "delivered": ("sending", "unknown", "accepted", "sent", "failed"),
    "read": ("sending", "unknown", "accepted", "sent", "delivered", "failed"),
    "failed": ("sending", "unknown", "accepted", "sent"),
}


def apply_status(ctx: AppContext, update_: StatusUpdate) -> None:
    previous = _PREVIOUS.get(update_.status)
    if not previous:
        return
    match = messages.c.provider_message_id == update_.provider_message_id
    if update_.callback_ref:
        match = or_(match, (messages.c.id == update_.callback_ref) & messages.c.provider_message_id.is_(None))
    with write_begin(ctx.engine) as conn:
        updated = conn.execute(update(messages).where(
            messages.c.provider == ctx.whatsapp.name, messages.c.direction == "out", match,
            messages.c.status.in_(previous),
        ).values(status=update_.status, error=update_.error if update_.status == "failed" else None,
                 provider_message_id=update_.provider_message_id).returning(
                     messages.c.id, messages.c.shop_id, messages.c.karigar_id, messages.c.job_id, messages.c.to_role,
                 )).mappings().all()
    for row in updated:
        _publish(ctx, row, update_.status)


def openwa_receipt(ctx: AppContext, receipt: StatusUpdate) -> bool:
    """Ask for redelivery if a receipt beats the response that provides the message ID."""
    with ctx.engine.connect() as conn:
        rows = conn.execute(select(messages.c.provider_message_id).where(
            messages.c.provider == "openwa", messages.c.direction == "out",
            or_(messages.c.provider_message_id == receipt.provider_message_id, messages.c.status == "sending"),
        )).scalars().all()
    if receipt.provider_message_id in rows:
        apply_status(ctx, receipt)
        return True
    return not rows


class Outbox:
    """Recover pending WhatsApp confirmations and send committed outbound messages."""

    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self.wake = threading.Event()
        self.stopping = threading.Event()
        self.thread = threading.Thread(target=self._run, name="whatsapp-outbox", daemon=True)

    def start(self) -> None:
        if self.ctx.whatsapp.name != "simulator":
            self.ctx.wake_whatsapp = self.wake.set
            self.wake.set()
            self.thread.start()

    def stop(self) -> None:
        if self.thread.is_alive():
            self.stopping.set()
            self.wake.set()
            self.thread.join(timeout=12)
        self.ctx.wake_whatsapp = None

    def _run(self) -> None:
        while not self.stopping.is_set():
            self.wake.wait(timeout=2)
            self.wake.clear()
            if self.stopping.is_set():
                return
            try:
                if self.ctx.whatsapp.name in INBOUND_PREFIX:
                    self._recover_confirmations()
                with write_begin(self.ctx.engine) as conn:
                    stale = iso(datetime.now(UTC) - timedelta(minutes=1))
                    interrupted = conn.execute(update(messages).where(
                        messages.c.provider == self.ctx.whatsapp.name,
                        messages.c.status == "sending", messages.c.attempted_at < stale,
                    ).values(status="unknown", error="send was interrupted").returning(
                        messages.c.id, messages.c.shop_id, messages.c.karigar_id, messages.c.job_id, messages.c.to_role,
                    )).mappings().all()
                    queued = conn.execute(select(messages.c.id).where(
                        messages.c.provider == self.ctx.whatsapp.name,
                        messages.c.status == "queued", messages.c.direction == "out",
                    ).order_by(messages.c.created_at, messages.c.event_seq, messages.c.id).limit(25)).scalars().all()
                for row in interrupted:
                    _publish(self.ctx, row, "unknown")
                for mid in queued:
                    if self.stopping.is_set():
                        return
                    dispatch(self.ctx, mid)
                if len(queued) == 25:
                    self.wake.set()
            except Exception:
                log.exception("whatsapp outbox cycle failed")

    def _recover_confirmations(self) -> None:
        from app.services.inbound import complete_confirmation

        with self.ctx.engine.connect() as conn:
            pending = conn.execute(select(pending_confirmations.c.message_id).join(
                messages, messages.c.id == pending_confirmations.c.message_id,
            ).where(messages.c.provider == self.ctx.whatsapp.name).order_by(
                pending_confirmations.c.message_id).limit(25)).scalars().all()
        for message_id in pending:
            if self.stopping.is_set():
                return
            try:
                complete_confirmation(self.ctx, message_id)
            except Exception as exc:
                log.warning("pending WhatsApp confirmation %s will retry (%s)", message_id, type(exc).__name__)


# ------------------------------------------------------------------ composers


def _who(uow: UnitOfWork, job: dict) -> tuple[dict, dict]:
    """The job's karigar and shop, read once per transaction (copies, so a caller's change never leaks)."""
    for table, key, id_ in ((karigars, "karigar", job["karigar_id"]), (shops, "shop", job["shop_id"])):
        if (key, id_) not in uow.rows:
            uow.rows[(key, id_)] = dict(uow.conn.execute(select(table).where(table.c.id == id_)).mappings().one())
    return dict(uow.rows[("karigar", job["karigar_id"])]), dict(uow.rows[("shop", job["shop_id"])])


def _demo_suffix(ctx: AppContext, lang: str) -> str:
    return f"\n\n· {t(lang, 'demo_tag')} ·" if ctx.settings.demo_mode else ""


def parchi_message(uow: UnitOfWork, ctx: AppContext, state: dict, event: dict, *, variant: str = "issued") -> None:
    k, shop = _who(uow, state)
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
                   (f"d:{state['job_id']}:{version}", t(lang, "btn_dispute"))])


def _pct(bp: int) -> str:
    whole, frac = divmod(bp, 100)
    return f"{whole}" if frac == 0 else f"{whole}.{frac:02d}".rstrip("0")


def karigar_text(uow: UnitOfWork, ctx: AppContext, state: dict, key: str, *, event: dict | None = None,
                 kind: str | None = None, buttons: list[tuple[str, str]] | None = None, **kw) -> None:
    k, shop = _who(uow, state)
    lang = k["language"]
    code = receipt_code(event["hash"]) if event else ""
    body = t(lang, key, job_no=state["job_no"], code=code,
             shop=shop["name_local"] if lang == "hi" and shop["name_local"] else shop["name"], **kw)
    queue(uow, ctx, shop_id=state["shop_id"], to_role="karigar", karigar_id=k["id"], kind=kind or key, body=body,
          job_id=state["job_id"], event=event, buttons=buttons)


def settlement_message(uow: UnitOfWork, ctx: AppContext, state: dict, event: dict) -> None:
    k, _shop = _who(uow, state)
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
                   (f"sd:{state['job_id']}:{st['seq']}", t(lang, "btn_disagree"))])


def payment_message(uow: UnitOfWork, ctx: AppContext, state: dict, event: dict) -> None:
    k, _ = _who(uow, state)
    lang = k["language"]
    p = state["payments"][-1]
    karigar_text(uow, ctx, state, "payment_receipt", event=event, kind="payment_receipt",
                 amount=format_paise(p["amount_paise"], exact=True), method=t(lang, f"method_{p['method']}"),
                 date=fmt_date(p["date"], lang), owed=format_paise(owed_paise(state) or 0, exact=True),
                 buttons=[(f"pc:{state['job_id']}:{p['seq']}", t(lang, "btn_received")),
                          (f"pd:{state['job_id']}:{p['seq']}", t(lang, "btn_not_received"))])


def owner_message(uow: UnitOfWork, ctx: AppContext, state: dict, key: str, *, buttons=None, **kw) -> None:
    k, shop = _who(uow, state)
    lang = shop["language"]
    body = owner_t(lang, key, karigar=display_name(k, lang), job_no=state["job_no"], **kw)
    if not shop["owner_phone"]:
        return
    queue(uow, ctx, shop_id=state["shop_id"], to_role="owner", kind=f"owner_{key}", body=body,
          job_id=state["job_id"], buttons=buttons)


__all__ = ["dispatch", "karigar_text", "log_inbound", "owner_message", "parchi_message", "payment_message",
           "queue", "settlement_message"]
