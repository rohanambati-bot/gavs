"""Karigar-side and public API: no login, each link is its own (unguessable) key.

* /api/p/{token}       the digital parchi (also what a judge sees after scanning the QR)
* /api/k/{token}       the karigar's own page: his jobs, dues, record sharing, phone line
* /api/r/{token}       a work record he chose to share (expires in 7 days)
* /api/check/{code}    anyone can check a receipt code against the log
* /api/calls/{id}/...  the browser phone for agent calls (call token)
"""

from __future__ import annotations

import asyncio
import contextlib

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import insert, select

from app.agent import calls as agent_calls
from app.agent.script import line
from app.api.deps import ApiError, get_ctx, limit, session_payload
from app.api.schemas import (
    ConfirmIn,
    DisputeIn,
    MoreDaysIn,
    PaymentConfirmIn,
    PaymentDisputeIn,
    PortalLinksIn,
    SayIn,
    SettleDecisionIn,
    TermChangeDecisionIn,
)
from app.context import AppContext
from app.core.security import new_id
from app.db import calls, jobs, read_only, uploads, write_begin
from app.integrations.sarvam import SpeechUnavailable
from app.integrations.storage import UploadRejected
from app.services import directory, ledger, pin, records, views
from app.services import jobs as cmd

router = APIRouter(prefix="/api")

PUBLIC_LIMIT = [Depends(limit("public"))]


def _job(ctx: AppContext, token: str) -> dict:
    job = cmd.job_by_parchi_token(ctx, token)
    if job is None:
        raise ApiError(404, "no_parchi", "this parchi link is not valid")
    return job


def _parchi(ctx: AppContext, job_id: str) -> dict:
    with read_only(ctx.engine) as conn:
        row = conn.execute(select(jobs).where(jobs.c.id == job_id)).mappings().one()
        return views.parchi_view(ctx, conn, dict(row))


# ---------------------------------------------------------------------- parchi


@router.get("/p/{token}", dependencies=PUBLIC_LIMIT)
def parchi_get(token: str, request: Request, ctx: AppContext = Depends(get_ctx)):
    job = _job(ctx, token)
    view = _parchi(ctx, job["id"])
    session = session_payload(request, ctx)
    if ctx.settings.demo_mode and job["shop_id"].startswith("shop_jury_") and session:
        view["practice_workspace"] = job["shop_id"] if session.get("shop") == job["shop_id"] else None
    return view


@router.post("/p/{token}/confirm", dependencies=PUBLIC_LIMIT)
def parchi_confirm(token: str, body: ConfirmIn, ctx: AppContext = Depends(get_ctx)):
    job = _job(ctx, token)
    out = cmd.karigar_confirm(ctx, job_id=job["id"], version_seq=body.version_seq, channel="parchi_link")
    return {"result": out.result, "parchi": _parchi(ctx, job["id"])}


@router.post("/p/{token}/more-days", dependencies=PUBLIC_LIMIT)
def parchi_more_days(token: str, body: MoreDaysIn, ctx: AppContext = Depends(get_ctx)):
    """The karigar asks for more time; the owner approves or declines it on his side."""
    from datetime import date, timedelta

    from app.domain.job import Actor

    job = _job(ctx, token)
    new_date = date.fromisoformat(job["state"]["due_date"]) + timedelta(days=body.days)
    out = cmd.propose_due_date(ctx, job_id=job["id"], new_date=max(new_date, ctx.clock.today()), reason=body.reason,
                               actor=Actor.KARIGAR, channel="parchi_link")
    return {"result": out.result, "parchi": _parchi(ctx, job["id"])}


@router.post("/p/{token}/dispute", dependencies=PUBLIC_LIMIT)
def parchi_dispute(token: str, body: DisputeIn, ctx: AppContext = Depends(get_ctx)):
    job = _job(ctx, token)
    out = cmd.karigar_dispute(ctx, job_id=job["id"], version_seq=body.version_seq, text=body.text,
                              channel="parchi_link", audio_id=body.audio_id)
    return {"result": out.result, "parchi": _parchi(ctx, job["id"])}


@router.post("/p/{token}/voice-note", status_code=201, dependencies=PUBLIC_LIMIT)
async def parchi_voice_note(token: str, audio: UploadFile = File(...), language: str | None = Form(None),
                           ctx: AppContext = Depends(get_ctx)):
    """A karigar who would rather speak than type: keep the recording, and transcribe it if we can."""
    job = _job(ctx, token)
    data = await audio.read(ctx.settings.max_upload_bytes + 1)
    try:
        stored = ctx.storage.save(data, audio.content_type or "", kind="voice_note")
    except UploadRejected as exc:
        raise ApiError(415, "bad_upload", str(exc)) from exc
    text = ""
    with contextlib.suppress(SpeechUnavailable):
        text = (await asyncio.to_thread(ctx.sarvam.transcribe, data, stored.content_type, language=language)).text
    upload_id = new_id("up")
    with write_begin(ctx.engine) as conn:
        conn.execute(insert(uploads).values(id=upload_id, shop_id=job["shop_id"], kind="voice_note",
                                            content_type=stored.content_type, path=stored.path, sha256=stored.sha256,
                                            size=stored.size, reading={"text": text, "job_id": job["id"]},
                                            created_at=ctx.clock.now_iso()))
    return {"audio_id": upload_id, "text": text}


@router.post("/p/{token}/settlement", dependencies=PUBLIC_LIMIT)
def parchi_settlement(token: str, body: SettleDecisionIn, ctx: AppContext = Depends(get_ctx)):
    job = _job(ctx, token)
    if not body.pin:
        raise ApiError(401, "karigar_pin_required", "Enter the karigar’s PIN to decide this settlement")
    if not ctx.settings.pin_pepper:
        raise ApiError(503, "karigar_pin_unavailable", "PIN verification is unavailable")
    result = pin.check_pin(ctx, job["karigar_id"], body.pin, call_ref="settlement:" + job["id"])
    if result == "locked":
        raise ApiError(429, "karigar_pin_locked", "PIN is temporarily locked. Try again later")
    if result != "ok":
        raise ApiError(401, "invalid_karigar_pin", "That PIN did not match")
    out = cmd.karigar_settlement(ctx, job_id=job["id"], approve=body.approve, proposal_seq=body.proposal_seq,
                                 channel="parchi_link", text=body.text, audio_id=body.audio_id)
    return {"result": out.result, "parchi": _parchi(ctx, job["id"])}


@router.post("/p/{token}/payment-confirm", dependencies=PUBLIC_LIMIT)
def parchi_payment_confirm(token: str, body: PaymentConfirmIn, ctx: AppContext = Depends(get_ctx)):
    job = _job(ctx, token)
    out = cmd.verify_payment(ctx, job_id=job["id"], payment_seq=body.payment_seq)
    return {"result": out.result, "parchi": _parchi(ctx, job["id"])}


@router.post("/p/{token}/payment-dispute", dependencies=PUBLIC_LIMIT)
def parchi_payment_dispute(token: str, body: PaymentDisputeIn, ctx: AppContext = Depends(get_ctx)):
    job = _job(ctx, token)
    out = cmd.karigar_dispute_payment(ctx, job_id=job["id"], payment_seq=body.payment_seq, text=body.text,
                                      channel="parchi_link")
    return {"result": out.result, "parchi": _parchi(ctx, job["id"])}


# --------------------------------------------------------------- karigar page


def _karigar(ctx: AppContext, token: str) -> dict:
    with ctx.engine.connect() as conn:
        k = directory.find_by_portal_token(conn, token)
    if k is None:
        raise ApiError(404, "no_link", "this link is not valid")
    return k


@router.get("/k/{token}", dependencies=PUBLIC_LIMIT)
def portal_get(token: str, ctx: AppContext = Depends(get_ctx)):
    return _portal(ctx, _karigar(ctx, token), None if ctx.settings.demo_mode else set())


def _authorized_ids(ctx: AppContext, k: dict, body: PortalLinksIn) -> set[str]:
    # The owner also knows this shop's portal URL. Require independent possession of each additional portal.
    with ctx.engine.connect() as conn:
        others = [directory.find_by_portal_token(conn, token) for token in set(body.portals)]
        ids = {other["id"] for other in others if other}
        allowed = {row["id"] for row in directory.linked_karigars(conn, k, allowed_ids=ids)}
    if None in others or ids != allowed:
        raise ApiError(400, "invalid_portal", "use a confirmed worker link for the same person at another shop")
    return allowed


@router.post("/k/{token}/shops", dependencies=PUBLIC_LIMIT)
def portal_shops(token: str, body: PortalLinksIn, ctx: AppContext = Depends(get_ctx)):
    k = _karigar(ctx, token)
    return _portal(ctx, k, _authorized_ids(ctx, k, body))


def _portal(ctx: AppContext, k: dict, allowed_ids: set[str] | None) -> dict:
    with ctx.engine.connect() as conn:
        shop = directory.get_shop(conn, k["shop_id"])
        states = [r.state for r in conn.execute(select(jobs.c.state).where(jobs.c.karigar_id == k["id"]))]
        dues = views.karigar_dues(conn, k["id"])
        rates = directory.latest_rates(conn, k["shop_id"], ctx.clock.today().isoformat())
        rate = next((r for r in rates if r["karat"] == 22), None)
    from app.services.links import parchi_token

    today = ctx.clock.today()
    return {
        "karigar": {"id": k["id"], "name": directory.display_name(k), "name_local": k["name_local"],
                    "language": k["language"],
                    "calls_consent": bool(k["calls_consent_at"])},
        "shop": {"name": shop["name"], "name_local": shop["name_local"]},
        "jobs": sorted(({**views.job_card(s, k, today), "parchi_token": parchi_token(ctx.settings, s["job_id"]),
                         "version_seq": s["version_seq"]}
                        for s in states), key=lambda c: c["job_no"], reverse=True),
        "dues": dues,
        # The shop's own reference rate for the day: a figure the owner entered, never a live market quote.
        "rate": {"karat": 22, "paise_per_g": rate["paise_per_g"], "date": rate["date"], "source": rate["source"]}
        if rate else None,
        "shares": records.list_shares(ctx, k["id"]),
        "other_shops": _other_shops(ctx, k, today, allowed_ids),
        "keypad_number": ctx.settings.plivo_number if ctx.settings.telephony_provider == "plivo" else None,
        "demo": ctx.settings.demo_mode,
    }


def _other_shops(ctx: AppContext, k: dict, today, allowed_ids: set[str] | None) -> list[dict]:
    """His work with other jewellers, on his own page only (each shop still sees just its own jobs)."""
    from app.services.links import parchi_token

    out = []
    with ctx.engine.connect() as conn:
        for other in directory.linked_karigars(conn, k, allowed_ids=allowed_ids):
            shop = directory.get_shop(conn, other["shop_id"])
            states = [r.state for r in conn.execute(select(jobs.c.state).where(jobs.c.karigar_id == other["id"]))]
            out.append({
                "shop": {"name": shop["name"], "name_local": shop["name_local"]},
                "jobs": sorted(({**views.job_card(s, other, today), "parchi_token": parchi_token(ctx.settings,
                                                                                               s["job_id"])}
                                for s in states), key=lambda c: c["job_no"], reverse=True),
                "dues": views.karigar_dues(conn, other["id"]),
            })
    return out


@router.post("/k/{token}/record-share", status_code=201, dependencies=PUBLIC_LIMIT)
def portal_share(token: str, body: PortalLinksIn | None = None, ctx: AppContext = Depends(get_ctx)):
    k = _karigar(ctx, token)
    scope = sorted(_authorized_ids(ctx, k, body)) if body and body.portals else None
    share = records.create_share(ctx, k["id"], linked_ids=scope)
    return {"url": share["url"], "expires_at": share["expires_at"]}


@router.delete("/k/{token}/record-share", dependencies=PUBLIC_LIMIT)
def portal_unshare(token: str, ctx: AppContext = Depends(get_ctx)):
    k = _karigar(ctx, token)
    return {"revoked": records.revoke_all(ctx, k["id"])}


@router.post("/k/{token}/call-line", dependencies=PUBLIC_LIMIT)
def portal_call_line(token: str, ctx: AppContext = Depends(get_ctx)):
    """The karigar 'dials' the shop's ledger line from his phone page (browser transport)."""
    k = _karigar(ctx, token)
    started = agent_calls.start_inbound(ctx, from_phone=k["phone"], transport="browser", karigar_id=k["id"])
    return started


@router.get("/k/{token}/calls/active", dependencies=PUBLIC_LIMIT)
def portal_active_call(token: str, ctx: AppContext = Depends(get_ctx)):
    k = _karigar(ctx, token)
    agent_calls.expire_unanswered(ctx)
    with ctx.engine.connect() as conn:
        row = conn.execute(select(calls).where(calls.c.karigar_id == k["id"], calls.c.status == "ringing")
                           .order_by(calls.c.created_at.desc()).limit(1)).mappings().first()
    if row is None:
        return {"ringing": None}
    return {"ringing": {"call_id": row["id"], "token": agent_calls.call_token(ctx, row["id"]),
                        "purpose": row["purpose"]}}


# --------------------------------------------------------------- work record


@router.get("/r/{token}", dependencies=PUBLIC_LIMIT)
def record_get(token: str, ctx: AppContext = Depends(get_ctx)):
    scope = records.resolve_share(ctx, token)
    if scope is None:
        raise ApiError(404, "no_record", "this link has expired or was switched off")
    karigar_id, linked_ids = scope
    return records.work_record(ctx, karigar_id, linked_ids=linked_ids)


# --------------------------------------------------------------- refiner's report


@router.get("/f/{token}", dependencies=PUBLIC_LIMIT)
def refiner_get(token: str, ctx: AppContext = Depends(get_ctx)):
    from app.services import refiner

    try:
        return refiner.public_view(ctx, token)
    except refiner.RefinerError as exc:
        raise ApiError(exc.status, exc.code, exc.message) from exc


@router.post("/f/{token}", dependencies=PUBLIC_LIMIT)
async def refiner_post(token: str, fine_g: str = Form(...), note: str = Form(""),
                       photo: UploadFile | None = File(None), ctx: AppContext = Depends(get_ctx)):
    from app.integrations.storage import UploadRejected
    from app.services import refiner

    data = None
    if photo is not None:
        raw = await photo.read(ctx.settings.max_upload_bytes + 1)
        data = (raw, photo.content_type or "") if raw else None
    try:
        return refiner.submit(ctx, token, fine_g=fine_g, note=note, photo=data)
    except refiner.RefinerError as exc:
        raise ApiError(exc.status, exc.code, exc.message) from exc
    except UploadRejected as exc:
        raise ApiError(415, "bad_upload", str(exc)) from exc


@router.get("/check/{code}", dependencies=[Depends(limit("check", 20))])
def receipt_check(code: str, request: Request, response: Response, ctx: AppContext = Depends(get_ctx)):
    if len(code) > 20:
        raise ApiError(400, "bad_code", "a receipt code looks like 7F3A-91C2")
    session = session_payload(request, ctx) or {}
    response.headers["Cache-Control"] = "private, no-store"
    return ledger.check_receipt_code(ctx, code, practice_shop=session.get("shop"))


# ---------------------------------------------------------------- calls


def _call(ctx: AppContext, call_id: str, token: str) -> dict:
    call = agent_calls.call_by_token(ctx, call_id, token)
    if call is None:
        raise ApiError(404, "no_call", "call not found")
    return call


def _turns(ctx: AppContext, call_id: str, reply) -> dict:
    call = agent_calls._load(ctx, call_id)
    return {"lines": reply.lines, "ended": reply.end is not None, "outcome": reply.end[0] if reply.end else None,
            "status": call["status"], "speech": ctx.sarvam.enabled,
            "lang": agent_calls._facts(ctx, call).lang}


@router.get("/calls/{call_id}/session", dependencies=PUBLIC_LIMIT)
def call_session(call_id: str, token: str = Query(...), ctx: AppContext = Depends(get_ctx)):
    return agent_calls.call_view(ctx, _call(ctx, call_id, token))


@router.post("/calls/{call_id}/answer", dependencies=PUBLIC_LIMIT)
def call_answer(call_id: str, token: str = Query(...), ctx: AppContext = Depends(get_ctx)):
    _call(ctx, call_id, token)
    try:
        return _turns(ctx, call_id, agent_calls.answer(ctx, call_id))
    except agent_calls.CallRefused as exc:
        raise ApiError(409, exc.code, exc.message) from exc


@router.post("/calls/{call_id}/say", dependencies=PUBLIC_LIMIT)
def call_say(call_id: str, body: SayIn, token: str = Query(...), ctx: AppContext = Depends(get_ctx)):
    _call(ctx, call_id, token)
    try:
        return _turns(ctx, call_id, agent_calls.say(ctx, call_id, body.text))
    except agent_calls.CallRefused as exc:
        raise ApiError(409, exc.code, exc.message) from exc


@router.post("/calls/{call_id}/say-audio", dependencies=PUBLIC_LIMIT)
async def call_say_audio(call_id: str, token: str = Query(...), audio: UploadFile = File(...),
                         language: str = Form("en"), ctx: AppContext = Depends(get_ctx)):
    try:
        agent_calls.require_open_turn(_call(ctx, call_id, token))
    except agent_calls.CallRefused as exc:
        raise ApiError(409, exc.code, exc.message) from exc
    data = await audio.read(ctx.settings.max_upload_bytes + 1)
    if not data or len(data) > ctx.settings.max_upload_bytes:
        raise ApiError(413, "too_large", "recording is empty or too long")
    try:
        heard = await asyncio.to_thread(ctx.sarvam.transcribe, data, audio.content_type or "audio/webm",
                                        language=language)
    except SpeechUnavailable as exc:
        raise ApiError(503, "speech_unavailable", str(exc)) from exc
    if not heard.text:
        return {"heard": "", "lines": [line(language, "unclear")], "ended": False, "status": "in_progress"}
    try:
        reply = await asyncio.to_thread(agent_calls.say, ctx, call_id, heard.text)
    except agent_calls.CallRefused as exc:
        raise ApiError(409, exc.code, exc.message) from exc
    return {"heard": heard.text, **_turns(ctx, call_id, reply)}


@router.post("/calls/{call_id}/hangup", dependencies=PUBLIC_LIMIT)
def call_hangup(call_id: str, token: str = Query(...), decline: bool = False, ctx: AppContext = Depends(get_ctx)):
    _call(ctx, call_id, token)
    agent_calls.hang_up(ctx, call_id, by="decline" if decline else "karigar")
    return {"ok": True}


@router.post("/calls/{call_id}/tts", dependencies=[Depends(limit("tts", 60))])
def call_tts(call_id: str, body: SayIn, token: str = Query(...), ctx: AppContext = Depends(get_ctx)):
    """Agent speech as audio for the browser phone. Only lines the agent actually said can be voiced."""
    call = _call(ctx, call_id, token)
    said = {t["text"] for t in (call["transcript"] or []) if t["role"] == "agent"}
    if body.text not in said:
        raise ApiError(403, "not_said", "only the agent's own lines can be voiced")
    lang = agent_calls._facts(ctx, call).lang
    try:
        wav = ctx.sarvam.synthesize(body.text, language=lang)
    except SpeechUnavailable as exc:
        raise ApiError(503, "speech_unavailable", str(exc)) from exc
    return Response(content=wav, media_type="audio/wav", headers={"Cache-Control": "no-store"})


@router.post("/p/{token}/term-change", dependencies=PUBLIC_LIMIT)
def parchi_term_change(token: str, body: TermChangeDecisionIn, ctx: AppContext = Depends(get_ctx)):
    from app.domain.job import Actor

    job = _job(ctx, token)
    out = cmd.decide_term_change(ctx, job_id=job["id"], proposal_seq=body.proposal_seq,
                                 approve=body.approve, reason=body.reason, actor=Actor.KARIGAR,
                                 karigar_id=job["karigar_id"], channel="parchi_link")
    return {"result": out.result, "parchi": _parchi(ctx, job["id"])}
