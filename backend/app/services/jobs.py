"""Job commands. Each one is a single transaction: validate, append the event(s), queue the
WhatsApp copy, and publish live updates after commit. The AI prepares; people approve."""

from __future__ import annotations

import logging
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select, update

from app.context import AppContext
from app.core.realtime import job_topic, karigar_topic, shop_topic
from app.core.security import new_id
from app.db import jobs, karigars, read_only, refiner_requests, uploads
from app.domain.job import (
    Actor,
    EventType,
    Status,
    TransitionError,
    owed_paise,
    pending_due_proposal,
)
from app.domain.loss import IssueLine, LossInputError, ReturnLine, compute_loss, piece_without_stones_mg
from app.domain.units import KARAT_FINENESS, UnitError, fineness_to_karat
from app.services import notify
from app.services.directory import DirectoryError, get_karigar, get_shop, rate_for
from app.services.links import parchi_token, token_hash
from app.services.loss_note import write_loss_note
from app.services.store import UnitOfWork, load_job_row, next_job_no, record_job_event, unit_of_work

log = logging.getLogger(__name__)

MAX_GROSS_MG = 10_000_000  # 10 kg: anything above is a typing error, not a job


class CommandError(ValueError):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


@dataclass
class Outcome:
    job: dict[str, Any]
    event: dict[str, Any] | None = None
    result: str = "ok"


def _published(uow: UnitOfWork, ctx: AppContext, state: dict, event: dict) -> None:
    msg = {"kind": "event", "job_id": state["job_id"], "seq": event["seq"], "type": event["type"],
           "status": state["status"], "karigar_id": state["karigar_id"]}

    def _go():
        ctx.hub.publish(job_topic(state["job_id"]), msg)
        ctx.hub.publish(karigar_topic(state["karigar_id"]), msg)
        ctx.hub.publish(shop_topic(state["shop_id"]), _with_job(ctx, state, msg))

    uow.after_commit(_go)


def _with_job(ctx: AppContext, state: dict, msg: dict) -> dict:
    """The owner's live message carries the job exactly as GET /api/jobs/{id} returns it, so the owner's screen
    updates without another trip through the web proxy (~0.5 s on production). Only when someone is listening on the
    shop's own topic; the karigar's streams (job and karigar topics) only ever get the bare notice."""
    if not ctx.hub.listening(shop_topic(state["shop_id"])):
        return msg
    from fastapi.encoders import jsonable_encoder

    from app.services import views

    try:
        with read_only(ctx.engine) as conn:
            detail = views.owner_job_detail(ctx, conn, state["shop_id"], state["job_id"])
    except Exception:  # the bare notice still makes the owner's screen refetch
        log.exception("live job snapshot failed")
        return msg
    return {**msg, "job": jsonable_encoder(detail)} if detail else msg


def _record(uow: UnitOfWork, ctx: AppContext, job_id: str, etype: EventType, payload: dict, actor: Actor,
            channel: str, *, new_job: dict | None = None) -> tuple[dict, dict]:
    try:
        event, state = record_job_event(uow.conn, ctx.clock, job_id=job_id, type=etype.value, payload=payload,
                                        actor=actor.value, channel=channel, new_job=new_job)
    except TransitionError as exc:
        raise CommandError(exc.code, exc.message, status=409) from exc
    _published(uow, ctx, state, event)
    return event, state


def _job_for_shop(uow: UnitOfWork, job_id: str, shop_id: str | None) -> dict:
    try:
        row = load_job_row(uow.conn, job_id, shop_id=shop_id)
    except LookupError as exc:
        raise CommandError("no_job", "job not found", status=404) from exc
    return dict(row._mapping)


# ---------------------------------------------------------------------- issue


def _check_weight(mg: int, label: str) -> None:
    if not 0 < mg <= MAX_GROSS_MG:
        raise CommandError("bad_weight", f"{label} must be between 0.001 g and 10 kg")


def _check_scale_photos(uow: UnitOfWork, shop_id: str, ids: set[str]) -> None:
    if ids:
        owned = uow.conn.execute(select(uploads.c.id).where(
            uploads.c.shop_id == shop_id, uploads.c.kind == "scale_photo", uploads.c.id.in_(ids))).scalars()
        if set(owned) != ids:
            raise CommandError("bad_photo", "choose a scale photo uploaded by this shop")


def issue_job(ctx: AppContext, *, shop_id: str, karigar_id: str, item: str, karat: int, gross_mg: int,
              wastage_bp: int, labour_paise: int, due_date: date, occasion: dict | None = None,
              photo_ids: list[str] | None = None, channel: str = "app",
              transaction: UnitOfWork | None = None) -> Outcome:
    if karat not in KARAT_FINENESS:
        raise CommandError("bad_karat", "choose a supported karat")
    _check_weight(gross_mg, "weight")
    if not 0 <= wastage_bp <= 3000:
        raise CommandError("bad_wastage", "wastage must be between 0% and 30%")
    if not 0 <= labour_paise <= 100_000_000:
        raise CommandError("bad_labour", "labour charge looks wrong")
    if due_date < ctx.clock.today():
        raise CommandError("bad_due_date", "the due date cannot be in the past")
    if due_date > ctx.clock.today() + timedelta(days=365):
        raise CommandError("bad_due_date", "the due date is more than a year away")
    if occasion and occasion.get("date") and date.fromisoformat(occasion["date"]) < due_date:
        raise CommandError("bad_occasion", "the occasion is before the due date")

    with (nullcontext(transaction) if transaction else unit_of_work(ctx.engine)) as uow:
        try:
            k = get_karigar(uow.conn, karigar_id, shop_id=shop_id)
        except DirectoryError as exc:
            raise CommandError(exc.code, exc.message, status=404) from exc
        if k["erased_at"]:
            raise CommandError("karigar_erased", "this karigar's details were erased")
        _check_scale_photos(uow, shop_id, set(photo_ids or []))
        job_id = new_id("job")
        payload = {
            "job_no": next_job_no(uow.conn, shop_id), "item": item, "karat": karat,
            "fineness": KARAT_FINENESS[karat], "gross_mg": gross_mg, "wastage_bp": wastage_bp,
            "labour_paise": labour_paise, "due_date": due_date.isoformat(), "photo_ids": photo_ids or [],
        }
        if occasion:
            payload["occasion"] = {"kind": occasion.get("kind", "wedding")[:40], "date": occasion["date"]}
        event, state = _record(uow, ctx, job_id, EventType.JOB_ISSUED, payload, Actor.OWNER, channel, new_job={
            "shop_id": shop_id, "karigar_id": karigar_id, "job_no": payload["job_no"],
            "parchi_token_hash": token_hash(parchi_token(ctx.settings, job_id)),
        })
        notify.parchi_message(uow, ctx, state, event, variant="issued")
    return Outcome(state, event)


def top_up(ctx: AppContext, *, shop_id: str, job_id: str, gross_mg: int, karat: int | None = None,
           photo_ids: list[str] | None = None) -> Outcome:
    _check_weight(gross_mg, "top-up weight")
    with unit_of_work(ctx.engine) as uow:
        job = _job_for_shop(uow, job_id, shop_id)
        _check_scale_photos(uow, shop_id, set(photo_ids or []))
        fineness = KARAT_FINENESS.get(karat) if karat else job["state"]["fineness"]
        if fineness is None:
            raise CommandError("bad_karat", "choose a supported karat")
        if job["state"]["confirmations"]:
            return _propose_terms(uow, ctx, job["state"], "top_up",
                                  {"gross_mg": gross_mg, "fineness": fineness, "photo_ids": photo_ids or []},
                                  "Additional gold handover")
        event, state = _record(uow, ctx, job_id, EventType.TOP_UP_ISSUED,
                               {"gross_mg": gross_mg, "fineness": fineness, "photo_ids": photo_ids or []},
                               Actor.OWNER, "app")
        notify.parchi_message(uow, ctx, state, event, variant="top_up")
    return Outcome(state, event)


def correct(ctx: AppContext, *, shop_id: str, job_id: str, target_seq: int, changes: dict, reason: str,
            transaction: UnitOfWork | None = None) -> Outcome:
    reason = (reason or "").strip()
    if not reason:
        raise CommandError("reason_needed", "say why the entry is being corrected")
    if "karat" in changes:
        if changes["karat"] not in KARAT_FINENESS:
            raise CommandError("bad_karat", "choose a supported karat")
        changes["fineness"] = KARAT_FINENESS[changes["karat"]]
    for key in ("gross_mg", "piece_mg"):
        if key in changes:
            _check_weight(changes[key], key.replace("_mg", ""))
    for key in ("stones_mg", "scrap_mg", "dust_mg", "dust_recovered_fine_mg"):
        if key in changes and not 0 <= changes[key] <= MAX_GROSS_MG:
            raise CommandError("bad_weight", f"{key.replace('_mg', '')} weight looks wrong")
    if "wastage_bp" in changes and not 0 <= changes["wastage_bp"] <= 3000:
        raise CommandError("bad_wastage", "wastage must be between 0% and 30%")
    if "labour_paise" in changes and not 0 <= changes["labour_paise"] <= 100_000_000:
        raise CommandError("bad_labour", "labour charge looks wrong")
    with (nullcontext(transaction) if transaction else unit_of_work(ctx.engine)) as uow:
        job = _job_for_shop(uow, job_id, shop_id)
        was_closed = job["state"]["closed_seq"] is not None
        if {"dust_mg", "dust_recovered_fine_mg"} & changes.keys():
            ret = next((r for r in job["state"]["returns"] if r["seq"] == target_seq), None)
            if ret:
                fine = changes.get("dust_recovered_fine_mg", ret.get("dust_recovered_fine_mg"))
                if fine is not None and fine > changes.get("dust_mg", ret["dust_mg"]):
                    raise CommandError("bad_weight", "fine gold recovered cannot exceed the weight of the dust")
        if job["state"]["confirmations"] or was_closed:
            return _propose_terms(uow, ctx, job["state"], "correction",
                                  {"target_seq": target_seq, "changes": changes, "reason": reason[:300]}, reason[:300])
        event, state = _record(uow, ctx, job_id, EventType.CORRECTION,
                               {"target_seq": target_seq, "changes": changes, "reason": reason[:300]},
                               Actor.OWNER, "app")
        if not was_closed:
            notify.parchi_message(uow, ctx, state, event, variant="corrected")
        elif state["status"] == Status.RETURNED:
            # A return was corrected (e.g. the refiner's report on the dust): run the check again.
            event, state = _loss_check(uow, ctx, state)
            notify.karigar_text(uow, ctx, state, "return_corrected", event=event)
    return Outcome(state, event)


# ------------------------------------------------------------------ karigar side


def karigar_confirm(ctx: AppContext, *, job_id: str, version_seq: int | None, channel: str,
                    message_id: str | None = None, karigar_id: str | None = None,
                    transaction: UnitOfWork | None = None) -> Outcome:
    with (nullcontext(transaction) if transaction else unit_of_work(ctx.engine)) as uow:
        job = _job_for_shop(uow, job_id, None)
        if karigar_id is not None and job["karigar_id"] != karigar_id:
            raise CommandError("not_yours", "this parchi belongs to someone else", status=403)
        state = job["state"]
        if state["status"] == Status.CONFIRMED or (state["confirmed_seq"] and state["closed_seq"]):
            return Outcome(state, None, "already_confirmed")
        payload = {"version_seq": state["version_seq"] if version_seq is None else version_seq}
        if message_id:
            payload["message_id"] = message_id[:120]
        try:
            event, state = _record(uow, ctx, job_id, EventType.KARIGAR_CONFIRMED, payload, Actor.KARIGAR, channel)
        except CommandError as exc:
            if exc.code in ("already_confirmed", "stale_version", "disputed", "job_closed"):
                return Outcome(state, None, exc.code)
            raise
        notify.karigar_text(uow, ctx, state, "confirm_ack", event=event)
    return Outcome(state, event, "confirmed")


def karigar_mark_ready(ctx: AppContext, *, job_id: str, karigar_id: str, channel: str = "keypad",
                       call_ref: str | None = None, version_seq: int | None = None) -> Outcome:
    """The karigar says the piece is ready. Changes no gold, money or status; the owner gets one line."""
    with unit_of_work(ctx.engine) as uow:
        job = _job_for_shop(uow, job_id, None)
        if job["karigar_id"] != karigar_id:
            raise CommandError("not_yours", "this parchi belongs to someone else", status=403)
        state = job["state"]
        if version_seq is not None and version_seq != state["version_seq"]:
            return Outcome(state, None, "stale_version")
        if any(m["version_seq"] == state["version_seq"] for m in state.get("ready_marks", [])):
            return Outcome(state, None, "already_marked")
        payload: dict[str, Any] = {"version_seq": state["version_seq"]}
        if call_ref:
            payload["call_ref"] = call_ref
        try:
            event, state = _record(uow, ctx, job_id, EventType.KARIGAR_MARKED_READY, payload, Actor.KARIGAR, channel)
        except CommandError as exc:
            if exc.code in ("not_confirmed", "job_closed"):
                return Outcome(state, None, exc.code)
            raise
        notify.owner_message(uow, ctx, state, "ready")
        notify.karigar_text(uow, ctx, state, "ready_ack", event=event)
    return Outcome(state, event, "marked")


def _attach_dispute_audio(uow: UnitOfWork, job: dict, payload: dict, audio_id: str) -> None:
    upload = uow.conn.execute(select(uploads.c.reading, uploads.c.sha256).where(
        uploads.c.id == audio_id, uploads.c.shop_id == job["shop_id"], uploads.c.kind == "voice_note",
    )).first()
    if upload is None or (upload.reading or {}).get("job_id") != job["id"]:
        raise CommandError("bad_audio", "record a voice note for this parchi")
    payload.update(audio_id=audio_id, audio_sha256=upload.sha256)


def karigar_dispute(ctx: AppContext, *, job_id: str, version_seq: int | None, text: str, channel: str,
                    audio_id: str | None = None, karigar_id: str | None = None) -> Outcome:
    text = (text or "").strip()[:500]
    if not text and not audio_id:
        raise CommandError("text_needed", "say what is wrong")
    with unit_of_work(ctx.engine) as uow:
        job = _job_for_shop(uow, job_id, None)
        if karigar_id is not None and job["karigar_id"] != karigar_id:
            raise CommandError("not_yours", "this parchi belongs to someone else", status=403)
        state = job["state"]
        payload = {"version_seq": state["version_seq"] if version_seq is None else version_seq, "text": text}
        if audio_id:
            _attach_dispute_audio(uow, job, payload, audio_id)
        try:
            event, state = _record(uow, ctx, job_id, EventType.KARIGAR_DISPUTED, payload, Actor.KARIGAR, channel)
        except CommandError as exc:
            if exc.code in ("already_confirmed", "stale_version", "disputed", "job_closed"):
                return Outcome(state, None, exc.code)
            raise
        notify.karigar_text(uow, ctx, state, "dispute_ack", event=event, text=text or "🎙")
        notify.owner_message(uow, ctx, state, "dispute", text=text or "voice note")
    return Outcome(state, event, "disputed")


# ------------------------------------------------------------------ due dates


def propose_due_date(ctx: AppContext, *, job_id: str, new_date: date, reason: str, actor: Actor = Actor.AGENT,
                     channel: str = "phone", call_id: str | None = None, shop_id: str | None = None) -> Outcome:
    if actor == Actor.OWNER:
        raise CommandError("use_terms_change", "owner date edits require a terms-change proposal", 409)
    if new_date < ctx.clock.today():
        raise CommandError("bad_due_date", "the new date is in the past")
    with unit_of_work(ctx.engine) as uow:
        job = _job_for_shop(uow, job_id, shop_id)
        state = job["state"]
        risk = None
        occ = state.get("occasion")
        if occ and occ.get("date"):
            buffer_day = date.fromisoformat(occ["date"]) - timedelta(days=1)
            if new_date > buffer_day:
                risk = {"kind": occ.get("kind", "occasion"), "date": occ["date"],
                        "message": f"new date leaves no time before the {occ.get('kind', 'occasion')}"}
        payload = {"proposal_id": new_id("prop"), "new_date": new_date.isoformat(), "reason": (reason or "")[:300]}
        if call_id:
            payload["call_id"] = call_id
        if risk:
            payload["risk"] = risk
        event, state = _record(uow, ctx, job_id, EventType.DUE_DATE_PROPOSED, payload, actor, channel)
        from app.i18n import fmt_date

        shop = get_shop(uow.conn, state["shop_id"])
        risk_txt = ""
        if risk:
            from app.i18n import owner_t

            risk_txt = owner_t(shop["language"], "risk", occasion=risk["kind"],
                               occasion_date=fmt_date(risk["date"], shop["language"]))
        notify.owner_message(uow, ctx, state, "date_request", old=fmt_date(state["due_date"], shop["language"]),
                             new=fmt_date(new_date, shop["language"]), reason=reason or "—", risk=risk_txt)
        worker = get_karigar(uow.conn, state["karigar_id"])
        notify.karigar_text(uow, ctx, state, "due_requested", event=event,
                            due=fmt_date(new_date, worker["language"]))
    return Outcome(state, event)


def decide_due_date(ctx: AppContext, *, shop_id: str, job_id: str, proposal_id: str, approve: bool) -> Outcome:
    with unit_of_work(ctx.engine) as uow:
        job = _job_for_shop(uow, job_id, shop_id)
        prop = pending_due_proposal(job["state"])
        if prop is None or prop["proposal_id"] != proposal_id:
            raise CommandError("no_proposal", "no such date change is waiting", status=409)
        if approve:
            event, state = _record(uow, ctx, job_id, EventType.DUE_DATE_CHANGED,
                                   {"proposal_id": proposal_id, "new_date": prop["new_date"],
                                    "old_date": prop["old_date"]}, Actor.OWNER, "app")
            from app.i18n import fmt_date

            k = get_karigar(uow.conn, state["karigar_id"])
            notify.karigar_text(uow, ctx, state, "due_changed", event=event,
                                due=fmt_date(state["due_date"], k["language"]))
        else:
            event, state = _record(uow, ctx, job_id, EventType.DUE_DATE_REJECTED, {"proposal_id": proposal_id},
                                   Actor.OWNER, "app")
            from app.i18n import fmt_date

            worker = get_karigar(uow.conn, state["karigar_id"])
            notify.karigar_text(uow, ctx, state, "due_rejected", event=event,
                                due=fmt_date(state["due_date"], worker["language"]))
    return Outcome(state, event)


def set_due_date(ctx: AppContext, *, shop_id: str, job_id: str, new_date: date) -> Outcome:
    """Owner proposes replacement terms; the existing date stays effective until accepted."""
    if new_date < ctx.clock.today():
        raise CommandError("bad_due_date", "the new date is in the past")
    with unit_of_work(ctx.engine) as uow:
        job = _job_for_shop(uow, job_id, shop_id)
        if pending_due_proposal(job["state"]):
            raise CommandError("proposal_pending", "answer the waiting date change first", status=409)
        return _propose_terms(uow, ctx, job["state"], "due_date",
                              {"new_date": new_date.isoformat(), "old_date": job["state"]["due_date"]},
                              "Owner requested a new deadline")


def _terms_message(uow: UnitOfWork, ctx: AppContext, state: dict, event: dict, status: str) -> None:
    from app.services.links import parchi_url

    worker = get_karigar(uow.conn, state["karigar_id"])
    texts = {
        "en": ("Terms change: {status}. The existing agreement stays effective until both sides approve. "
               "Review your parchi."),
        "hi": "शर्तों में बदलाव: {status}। दोनों की मंज़ूरी तक पुराना समझौता लागू रहेगा। अपनी पर्ची देखें।",
        "kn": "ನಿಯಮ ಬದಲಾವಣೆ: {status}. ಇಬ್ಬರೂ ಒಪ್ಪುವವರೆಗೆ ಹಳೆಯ ಒಪ್ಪಂದ ಜಾರಿಯಲ್ಲಿರುತ್ತದೆ. ಪರ್ಚಿ ನೋಡಿ.",
        "te": "నిబంధనల మార్పు: {status}. ఇద్దరూ అంగీకరించే వరకు పాత ఒప్పందమే అమల్లో ఉంటుంది. పర్చీ చూడండి.",
    }
    status_words = {
        "en": {"pending": "awaiting your decision", "approved": "approved", "rejected": "rejected"},
        "hi": {"pending": "आपके निर्णय का इंतज़ार", "approved": "मंज़ूर", "rejected": "नामंज़ूर"},
        "kn": {"pending": "ನಿಮ್ಮ ನಿರ್ಧಾರ ಬಾಕಿಯಿದೆ", "approved": "ಒಪ್ಪಲಾಗಿದೆ", "rejected": "ತಿರಸ್ಕೃತ"},
        "te": {"pending": "మీ నిర్ణయం కోసం వేచి ఉంది", "approved": "ఆమోదించారు", "rejected": "తిరస్కరించారు"},
    }
    lang = worker["language"] if worker["language"] in texts else "en"
    notify.queue(uow, ctx, shop_id=state["shop_id"], karigar_id=state["karigar_id"], to_role="karigar",
                 kind="terms_change", body=texts[lang].format(status=status_words[lang][status]),
                 link=parchi_url(ctx.settings, state["job_id"]), job_id=state["job_id"], event=event)


def _propose_terms(uow: UnitOfWork, ctx: AppContext, state: dict, kind: str, payload: dict, reason: str) -> Outcome:
    event, state = _record(uow, ctx, state["job_id"], EventType.TERMS_CHANGE_PROPOSED,
                           {"kind": kind, "payload": payload, "reason": reason}, Actor.OWNER, "app")
    _terms_message(uow, ctx, state, event, "pending")
    return Outcome(state, event, "pending")


def decide_term_change(ctx: AppContext, *, job_id: str, proposal_seq: int, approve: bool, actor: Actor,
                       reason: str = "", shop_id: str | None = None,
                       karigar_id: str | None = None, channel: str = "app") -> Outcome:
    if actor not in (Actor.OWNER, Actor.KARIGAR):
        raise CommandError("not_allowed", "only the two parties may decide", 403)
    if actor == Actor.OWNER and shop_id is None:
        raise CommandError("not_allowed", "owner authentication required", 403)
    with unit_of_work(ctx.engine) as uow:
        job = _job_for_shop(uow, job_id, shop_id)
        if karigar_id is not None and job["karigar_id"] != karigar_id:
            raise CommandError("not_yours", "this parchi belongs to someone else", 403)
        event, state = _record(uow, ctx, job_id, EventType.TERMS_CHANGE_DECIDED,
                               {"proposal_seq": proposal_seq, "approve": approve, "reason": reason[:300]},
                               actor, channel)
        prop = next(x for x in state["term_changes"] if x["seq"] == proposal_seq)
        # An assay proposal only becomes "applied" when its correction is mutually accepted.
        linked = refiner_requests.c.job_id == job_id, refiner_requests.c.applied_seq == proposal_seq
        if prop["status"] == "approved":
            uow.conn.execute(update(refiner_requests).where(*linked).values(applied_at=ctx.clock.now_iso()))
        elif prop["status"] == "rejected":
            uow.conn.execute(update(refiner_requests).where(*linked).values(applied_seq=None))
        if prop["status"] == "approved" and state["status"] == Status.RETURNED:
            _, state = _loss_check(uow, ctx, state)
        _terms_message(uow, ctx, state, event, prop["status"])
    return Outcome(state, event, prop["status"])



# -------------------------------------------------------------- agent records


def agent_record(ctx: AppContext, *, job_id: str, etype: EventType, payload: dict, actor: Actor = Actor.AGENT,
                 channel: str = "phone") -> Outcome:
    """Notes, problems, callback requests and call results. None of them changes gold or money."""
    if etype not in (EventType.NOTE_LOGGED, EventType.PROBLEM_REPORTED, EventType.CALLBACK_REQUESTED,
                     EventType.CALL_COMPLETED):
        raise CommandError("not_allowed", "the agent cannot write this", status=403)
    with unit_of_work(ctx.engine) as uow:
        _job_for_shop(uow, job_id, None)
        event, state = _record(uow, ctx, job_id, etype, payload, actor, channel)
        if etype is EventType.PROBLEM_REPORTED:
            notify.owner_message(uow, ctx, state, "problem", text=payload.get("text", ""))
        elif etype is EventType.CALLBACK_REQUESTED:
            notify.owner_message(uow, ctx, state, "callback")
    return Outcome(state, event)


# -------------------------------------------------------------- return & loss


def log_return(ctx: AppContext, *, shop_id: str, job_id: str, piece_mg: int, stones_mg: int, scrap_mg: int,
               dust_mg: int, karat: int | None, final: bool, photo_ids: dict[str, str] | None = None,
               huid: str | None = None,
               transaction: UnitOfWork | None = None) -> Outcome:
    for v, label in ((piece_mg, "piece"), (stones_mg, "stones"), (scrap_mg, "scrap"), (dust_mg, "dust")):
        if not 0 <= v <= MAX_GROSS_MG:
            raise CommandError("bad_weight", f"{label} weight looks wrong")
    if piece_mg + scrap_mg + dust_mg == 0:
        raise CommandError("bad_weight", "enter at least one weight")
    if stones_mg > piece_mg:
        raise CommandError("bad_weight", "stones cannot weigh more than the piece")
    with (nullcontext(transaction) if transaction else unit_of_work(ctx.engine)) as uow:
        job = _job_for_shop(uow, job_id, shop_id)
        _check_scale_photos(uow, shop_id, set((photo_ids or {}).values()))
        fineness = KARAT_FINENESS.get(karat) if karat else job["state"]["fineness"]
        if fineness is None:
            raise CommandError("bad_karat", "choose a supported karat")
        payload = {"piece_mg": piece_mg, "stones_mg": stones_mg, "scrap_mg": scrap_mg, "dust_mg": dust_mg,
                   "fineness": fineness, "photo_ids": photo_ids or {}}
        if huid:  # only when given, so earlier entries (and their receipt codes) are unchanged
            payload["huid"] = huid
        event, state = _record(uow, ctx, job_id, EventType.RETURN_LOGGED, payload, Actor.OWNER, "app")
        from app.domain.units import format_mg

        notify.karigar_text(uow, ctx, state, "return_logged", event=event,
                            piece=format_mg(piece_without_stones_mg(piece_mg, stones_mg)),
                            scrap=format_mg(scrap_mg), dust=format_mg(dust_mg))
        if final:
            event, state = _record(uow, ctx, job_id, EventType.JOB_CLOSED, {}, Actor.OWNER, "app")
            event, state = _loss_check(uow, ctx, state)
    return Outcome(state, event)


def close_job(ctx: AppContext, *, shop_id: str, job_id: str) -> Outcome:
    with unit_of_work(ctx.engine) as uow:
        _job_for_shop(uow, job_id, shop_id)
        event, state = _record(uow, ctx, job_id, EventType.JOB_CLOSED, {}, Actor.OWNER, "app")
        event, state = _loss_check(uow, ctx, state)
    return Outcome(state, event)


def _loss_check(uow: UnitOfWork, ctx: AppContext, state: dict) -> tuple[dict, dict]:
    shop = get_shop(uow.conn, state["shop_id"])
    try:
        rate = rate_for(uow.conn, state["shop_id"], karat=fineness_to_karat(state["fineness"]),
                        day=ctx.clock.today().isoformat())
        result = compute_loss(
            issues=[IssueLine(i["gross_mg"], i["fineness"]) for i in state["issues"]],
            returns=[ReturnLine(piece_mg=r["piece_mg"], stones_mg=r["stones_mg"], scrap_mg=r["scrap_mg"],
                                dust_mg=r["dust_mg"], fineness=r["fineness"],
                                dust_recovered_fine_mg=r.get("dust_recovered_fine_mg"))
                     for r in state["returns"]],
            wastage_bp=state["wastage_bp"], job_fineness=state["fineness"], rate=rate,
            tolerance_mg=shop["loss_tolerance_mg"],
        )
    except DirectoryError as exc:
        raise CommandError(exc.code, exc.message, status=409) from exc
    except (LossInputError, UnitError) as exc:
        raise CommandError("bad_loss_input", str(exc), status=409) from exc
    note = write_loss_note(ctx, uow.conn, state, result)
    return _record(uow, ctx, state["job_id"], EventType.LOSS_CHECKED,
                   {"result": result.to_payload(), "note": note}, Actor.SYSTEM, "app")


# ------------------------------------------------------------------ settlement


def propose_settlement(ctx: AppContext, *, shop_id: str, job_id: str, option: str, adjust_paise: int | None = None,
                       gold_back_mg: int | None = None) -> Outcome:
    """Owner picks a settlement and approves it in one step; the karigar then approves or disputes."""
    with unit_of_work(ctx.engine) as uow:
        job = _job_for_shop(uow, job_id, shop_id)
        st = job["state"]
        loss = st.get("loss")
        if not loss:
            raise CommandError("not_ready", "run the loss check first", status=409)
        excess_value = max(loss["excess_value_paise"], 0)
        excess_mg = max(loss["excess_mg"], 0)
        if option == "adjust_pay":
            amount = excess_value if adjust_paise is None else adjust_paise
            if type(amount) is not int or not 0 <= amount <= min(excess_value, st["labour_paise"]):
                raise CommandError("bad_adjustment",
                                   "the deduction must be between zero and the smaller of the excess and the labour")
            adj, gold = -amount, 0
        elif option == "gold_back":
            gold = excess_mg if gold_back_mg is None else gold_back_mg
            if not 0 < gold <= excess_mg:
                raise CommandError("bad_gold_back", "gold to return must be more than zero and at most the excess")
            adj = 0
        elif option == "absorb":
            adj, gold = 0, 0
        else:
            raise CommandError("bad_option", "choose absorb, gold back, or adjust against pay")
        rate = {"paise_per_g": loss["rate_paise_per_g"], "karat": loss["rate_karat"], "date": loss["rate_date"],
                "source": loss["rate_source"]}
        prop_event, state = _record(uow, ctx, job_id, EventType.SETTLEMENT_PROPOSED,
                                    {"option": option, "adjust_paise": adj, "gold_back_mg": gold,
                                     "loss_seq": st["loss_seq"], "rate": rate}, Actor.OWNER, "app")
        event, state = _record(uow, ctx, job_id, EventType.SETTLEMENT_APPROVED,
                               {"side": "owner", "proposal_seq": prop_event["seq"]}, Actor.OWNER, "app")
        notify.settlement_message(uow, ctx, state, prop_event)
    return Outcome(state, event)


def karigar_settlement(ctx: AppContext, *, job_id: str, approve: bool, proposal_seq: int | None, channel: str,
                       text: str = "", karigar_id: str | None = None, audio_id: str | None = None) -> Outcome:
    with unit_of_work(ctx.engine) as uow:
        job = _job_for_shop(uow, job_id, None)
        if karigar_id is not None and job["karigar_id"] != karigar_id:
            raise CommandError("not_yours", "this parchi belongs to someone else", status=403)
        state = job["state"]
        st = state.get("settlement")
        if st is None:
            raise CommandError("no_settlement", "nothing to approve yet", status=409)
        # An unversioned reply can refer only to the first proposal, never a replacement.
        if proposal_seq is None and state["settlement_history"]:
            return Outcome(state, None, "stale_proposal")
        seq = st["seq"] if proposal_seq is None else proposal_seq
        if approve:
            try:
                event, state = _record(uow, ctx, job_id, EventType.SETTLEMENT_APPROVED,
                                       {"side": "karigar", "proposal_seq": seq}, Actor.KARIGAR, channel)
            except CommandError as exc:
                if exc.code in ("already_approved", "already_settled", "stale_proposal", "disputed"):
                    return Outcome(state, None, exc.code)
                raise
            notify.karigar_text(uow, ctx, state, "settlement_ack", event=event,
                                owed=notify.format_paise(owed_paise(state) or 0))
            return Outcome(state, event, "approved")
        text = (text or "").strip()[:500]
        if not text and not audio_id:
            raise CommandError("text_needed", "say what looks wrong")
        payload = {"proposal_seq": seq, "text": text}
        if audio_id:
            _attach_dispute_audio(uow, job, payload, audio_id)
        try:
            event, state = _record(uow, ctx, job_id, EventType.SETTLEMENT_DISPUTED, payload, Actor.KARIGAR, channel)
        except CommandError as exc:
            if exc.code in ("already_approved", "already_settled", "stale_proposal", "disputed"):
                return Outcome(state, None, exc.code)
            raise
        notify.karigar_text(uow, ctx, state, "settlement_dispute_ack", event=event, text=text or "🎙")
        notify.owner_message(uow, ctx, state, "settlement_dispute", text=text or "🎙")
        return Outcome(state, event, "disputed")


# ------------------------------------------------------------------- payments


def record_payment(ctx: AppContext, *, shop_id: str, job_id: str, amount_paise: int, on: date, method: str,
                   reference: str | None = None, channel: str = "app",
                   transaction: UnitOfWork | None = None) -> Outcome:
    if method not in ("cash", "upi", "bank", "other"):
        raise CommandError("bad_method", "choose cash, UPI, bank or other")
    if on > ctx.clock.today():
        raise CommandError("bad_date", "the payment date cannot be in the future")
    with (nullcontext(transaction) if transaction else unit_of_work(ctx.engine)) as uow:
        _job_for_shop(uow, job_id, shop_id)
        payload = {"amount_paise": amount_paise, "date": on.isoformat(), "method": method}
        if reference:
            payload["reference"] = reference.strip()[:60]
        event, state = _record(uow, ctx, job_id, EventType.PAYMENT_RECORDED, payload, Actor.OWNER, channel)
        notify.payment_message(uow, ctx, state, event)
    return Outcome(state, event)


def verify_payment(ctx: AppContext, *, job_id: str, payment_seq: int, shop_id: str | None = None,
                   statement_reference: str | None = None, karigar_id: str | None = None,
                   channel: str = "parchi_link") -> Outcome:
    matching = shop_id is not None
    with unit_of_work(ctx.engine) as uow:
        job = _job_for_shop(uow, job_id, shop_id)
        if karigar_id is not None and job["karigar_id"] != karigar_id:
            raise CommandError("not_yours", "this parchi belongs to someone else", status=403)
        payload = {"payment_seq": payment_seq}
        if matching:
            payload["statement_reference"] = (statement_reference or "").strip()
        try:
            event, state = _record(
                uow, ctx, job_id, EventType.PAYMENT_MATCHED if matching else EventType.PAYMENT_CONFIRMED,
                payload, Actor.OWNER if matching else Actor.KARIGAR, "app" if matching else channel,
            )
        except CommandError as exc:
            if exc.code == "already_verified":
                return Outcome(job["state"], None, exc.code)
            raise
        if not matching:
            notify.karigar_text(uow, ctx, state, "payment_confirm_ack", event=event)
    return Outcome(state, event)


def karigar_dispute_payment(ctx: AppContext, *, job_id: str, payment_seq: int, text: str, channel: str,
                            karigar_id: str | None = None) -> Outcome:
    with unit_of_work(ctx.engine) as uow:
        job = _job_for_shop(uow, job_id, None)
        if karigar_id is not None and job["karigar_id"] != karigar_id:
            raise CommandError("not_yours", "this parchi belongs to someone else", status=403)
        try:
            event, state = _record(uow, ctx, job_id, EventType.PAYMENT_DISPUTED,
                                   {"payment_seq": payment_seq, "text": (text or "").strip()[:500]},
                                   Actor.KARIGAR, channel)
        except CommandError as exc:
            if exc.code == "disputed":
                return Outcome(job["state"], None, "already_disputed")
            raise
        p = next(x for x in state["payments"] if x["seq"] == payment_seq)
        notify.karigar_text(uow, ctx, state, "payment_dispute_ack", event=event)
        notify.owner_message(uow, ctx, state, "payment_dispute", payment_no=p["payment_no"])
    return Outcome(state, event, "disputed")


# ------------------------------------------------------------------- lookups


def job_by_parchi_token(ctx: AppContext, token: str) -> dict | None:
    if not token or len(token) > 64:
        return None
    with read_only(ctx.engine) as conn:
        row = conn.execute(select(jobs).join(karigars, karigars.c.id == jobs.c.karigar_id).where(
            jobs.c.parchi_token_hash == token_hash(token), karigars.c.erased_at.is_(None))).mappings().first()
    return dict(row) if row else None


def karigar_of(ctx: AppContext, karigar_id: str) -> dict:
    with ctx.engine.connect() as conn:
        return dict(conn.execute(select(karigars).where(karigars.c.id == karigar_id)).mappings().one())
