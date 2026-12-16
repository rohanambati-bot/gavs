"""Channels: the WhatsApp webhook, the WhatsApp simulator for the demo phone, live updates (SSE),
the Plivo telephony callbacks, and the browser phone's keypad line (helpline and the agent's calls)."""

from __future__ import annotations

import asyncio
import json
import logging
import secrets
import time

import httpx
from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, WebSocket
from fastapi.responses import PlainTextResponse, Response, StreamingResponse
from sqlalchemy import and_, or_, select

from app.agent import plivo
from app.agent.calls import call_by_token
from app.api.deps import ApiError, get_ctx, limit, owner_shop
from app.api.schemas import SimSendIn
from app.context import AppContext
from app.core.realtime import job_topic, karigar_topic, shop_topic
from app.core.security import new_id, sign, unsign, verify_meta_signature, verify_webhook_signature
from app.db import messages
from app.helpline.ports import HelplineDisabled
from app.integrations import openwa
from app.integrations.whatsapp import InboundMessage, parse_meta_webhook
from app.services import directory, idempotency, notify
from app.services import jobs as cmd
from app.services.inbound import VERSIONED_CONFIRM_RE, confirm_simulated_button, handle_inbound
from app.services.staff import StaffIdentity, active_account, current_staff
from app.telephony.bridge import Bridge
from app.telephony.browser import BrowserProvider
from app.telephony.plivo import PlivoProvider, inbound_ticket, take_inbound_ticket

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api")

KEEPALIVE_S = 15


# ------------------------------------------------------------ WhatsApp (Meta)


@router.get("/whatsapp/webhook")
def wa_verify(request: Request, ctx: AppContext = Depends(get_ctx)):
    q = request.query_params
    token = ctx.settings.meta_wa_verify_token
    if q.get("hub.mode") == "subscribe" and token and secrets.compare_digest(q.get("hub.verify_token", ""), token):
        return PlainTextResponse(q.get("hub.challenge", ""))
    raise ApiError(403, "bad_verify_token", "verification failed")


@router.post("/whatsapp/webhook")
async def wa_receive(request: Request, ctx: AppContext = Depends(get_ctx)):
    if ctx.whatsapp.name == "openwa":
        raise ApiError(404, "not_found", "the Meta webhook is off")
    raw = await request.body()
    secret = ctx.settings.meta_wa_app_secret
    if not secret or not verify_meta_signature(raw, request.headers.get("x-hub-signature-256"), secret):
        raise ApiError(401, "bad_signature", "signature check failed")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ApiError(400, "bad_json", "body is not JSON") from exc
    inbound, statuses = parse_meta_webhook(payload)
    for st in statuses:
        await asyncio.to_thread(notify.apply_status, ctx, st)
    for msg in inbound:
        try:
            await asyncio.to_thread(handle_inbound, ctx, msg)
        except Exception:  # one bad message must not make Meta retry the whole batch forever
            log.exception("inbound whatsapp message failed")
    return {"ok": True}


@router.post("/whatsapp/openwa/webhook")
async def openwa_receive(request: Request, ctx: AppContext = Depends(get_ctx)):
    provider = ctx.whatsapp
    if not isinstance(provider, openwa.OpenWA):
        raise ApiError(404, "not_found", "the OpenWA webhook is off")
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > 1_500_000:
            raise ApiError(413, "payload_too_large", "OpenWA webhook is too large")
    secret = ctx.settings.openwa_webhook_secret
    if not secret or not verify_webhook_signature(raw, request.headers.get("x-openwa-signature"), secret):
        raise ApiError(401, "bad_signature", "signature check failed")
    try:
        payload = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ApiError(400, "bad_json", "body is not JSON") from exc
    if not isinstance(payload, dict) or payload.get("sessionId") != ctx.settings.openwa_session_id:
        raise ApiError(403, "bad_session", "OpenWA session does not match")
    event, data = payload.get("event"), payload.get("data")
    if not isinstance(data, dict):
        raise ApiError(400, "bad_event", "OpenWA event data is missing")
    if event in ("message.ack", "message.failed"):
        receipt = openwa.receipt(event, data)
        if receipt and not await asyncio.to_thread(notify.openwa_receipt, ctx, receipt):
            raise ApiError(503, "send_in_progress", "retry the receipt after the send completes")
    if event == "message.received" and data.get("kind") in (None, "individual"):
        sender, message_id = data.get("from"), data.get("id")
        if (isinstance(sender, str) and isinstance(message_id, str) and 0 < len(message_id) <= 120
                and not data.get("isGroup") and not data.get("fromMe")):
            try:
                phone = await asyncio.to_thread(provider.phone_for_sender, sender)
            except (httpx.HTTPError, ValueError, AttributeError) as exc:
                raise ApiError(503, "contact_lookup_pending", "retry the OpenWA contact lookup") from exc
            if phone:
                msg, audio = openwa.inbound_message(data, phone)
                await asyncio.to_thread(handle_inbound, ctx, msg, audio=audio)
    return {"ok": True}


# ------------------------------------------------- WhatsApp simulator (demo phone)


def _require_simulator(ctx: AppContext) -> None:
    if not ctx.settings.demo_mode or ctx.whatsapp.name != "simulator":
        raise ApiError(404, "not_found", "the WhatsApp simulator is off")


def _thread(ctx: AppContext, *, karigar_id: str | None = None, shop_id: str | None = None) -> list[dict]:
    with ctx.engine.connect() as conn:
        if karigar_id:
            q = select(messages).where(messages.c.karigar_id == karigar_id, messages.c.to_role == "karigar")
        else:
            q = select(messages).where(and_(messages.c.shop_id == shop_id, messages.c.to_role == "owner",
                                            or_(messages.c.karigar_id.is_(None), messages.c.direction == "out")))
        rows = conn.execute(q.order_by(messages.c.created_at.desc(), messages.c.id).limit(80)).mappings().all()
    keep = ("id", "direction", "kind", "body", "buttons", "link", "receipt_code", "status", "created_at", "error")
    return [{k: r[k] for k in keep} for r in reversed(rows)]


def _karigar_by_token(ctx: AppContext, token: str) -> dict:
    with ctx.engine.connect() as conn:
        k = directory.find_by_portal_token(conn, token)
    if k is None:
        raise ApiError(404, "no_link", "this link is not valid")
    return k


@router.get("/sim/whatsapp/{token}", dependencies=[Depends(limit("sim", 120))])
def sim_thread(token: str, ctx: AppContext = Depends(get_ctx)):
    k = _karigar_by_token(ctx, token)
    with ctx.engine.connect() as conn:
        shop = directory.get_shop(conn, k["shop_id"])
    return {"name": directory.display_name(k), "phone": k["phone"], "language": k["language"],
            "shop": shop["name_local"] if k["language"] == "hi" and shop["name_local"] else shop["name"],
            "provider": ctx.whatsapp.name, "messages": _thread(ctx, karigar_id=k["id"]),
            "language_chosen": bool(ctx.setting(f"lang_chosen:{k['id']}", False))}


@router.post("/sim/whatsapp/{token}/send", dependencies=[Depends(limit("sim", 120))])
def sim_send(token: str, body: SimSendIn, request: Request, response: Response,
             ctx: AppContext = Depends(get_ctx)):
    _require_simulator(ctx)
    k = _karigar_by_token(ctx, token)
    if not body.text and not body.button_id:
        raise ApiError(400, "empty", "type a message or tap a button")
    msg = InboundMessage(from_phone=k["phone"], provider_message_id=f"sim_in_{secrets.token_hex(6)}",
                         kind="button" if body.button_id else "text", text=body.button_title or body.text,
                         button_id=body.button_id)
    confirm = VERSIONED_CONFIRM_RE.fullmatch(body.button_id or "")
    if confirm and request.headers.get("idempotency-key") is not None:
        version = int(confirm[2])
        if version > 2**63 - 1:
            return {"result": "ignored"}
        return idempotency.once(
            ctx, request, response, k["shop_id"], f"sim-confirm:{k['id']}", 200, body,
            lambda uow: confirm_simulated_button(uow, ctx, k, msg, confirm[1], version),
        )
    return handle_inbound(ctx, msg, karigar_id=k["id"])


@router.post("/sim/whatsapp/{token}/voice-note", dependencies=[Depends(limit("sim", 60))])
async def sim_voice(token: str, audio: UploadFile = File(...), text: str = Form(""),
                    ctx: AppContext = Depends(get_ctx)):
    """A voice note from the demo phone. If speech is not configured, the phone sends its own
    browser transcript alongside so the flow still works."""
    _require_simulator(ctx)
    k = _karigar_by_token(ctx, token)
    data = await audio.read(ctx.settings.max_upload_bytes + 1)
    msg = InboundMessage(from_phone=k["phone"], provider_message_id=f"sim_in_{secrets.token_hex(6)}",
                         kind="text" if text and not ctx.sarvam.enabled else "audio", text=text or None)
    return await asyncio.to_thread(handle_inbound, ctx, msg, audio=(data, audio.content_type or "audio/webm"),
                                   karigar_id=k["id"])


@router.get("/sim/owner")
def sim_owner_thread(shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    return {"messages": _thread(ctx, shop_id=shop_id), "provider": ctx.whatsapp.name}


@router.post("/sim/owner/send")
def sim_owner_send(body: SimSendIn, shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    _require_simulator(ctx)
    with ctx.engine.connect() as conn:
        shop = directory.get_shop(conn, shop_id)
    if not shop["owner_phone"]:
        raise ApiError(400, "no_owner_phone", "add the owner's phone number first")
    msg = InboundMessage(from_phone=shop["owner_phone"], provider_message_id=f"sim_in_{secrets.token_hex(6)}",
                         kind="button" if body.button_id else "text", text=body.button_title or body.text,
                         button_id=body.button_id)
    return handle_inbound(ctx, msg)


# ------------------------------------------------------------------ live updates


async def _sse(request: Request, ctx: AppContext, *topics: str) -> StreamingResponse:
    async def gen():
        async with ctx.hub.subscribe(*topics) as queue:
            yield "retry: 2000\n\n"
            yield f"event: hello\ndata: {json.dumps({'topics': len(topics)})}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=KEEPALIVE_S)
                except TimeoutError:
                    msg = None
                staff = getattr(request.state, "staff", None)
                if staff is not None and not await asyncio.to_thread(
                    active_account, ctx.engine, staff.shop_id, staff.id,
                ):
                    break
                if msg is None:  # a named event, so the page can tell a silent dead stream from a quiet shop
                    yield "event: ping\ndata: {}\n\n"
                    continue
                yield f"event: update\ndata: {json.dumps(msg, ensure_ascii=False)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no",
                                      "Connection": "keep-alive"})


@router.get("/stream")
async def stream_owner(request: Request, shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    return await _sse(request, ctx, shop_topic(shop_id), f"owner:{shop_id}")


TICKET_S = 60  # a ticket only opens a stream; the stream itself stays up


def _ticket_secret(ctx: AppContext) -> str:
    return ctx.settings.secret_key + ":sse"  # never valid as a session cookie, and a cookie is never a ticket


@router.get("/stream/ticket")
def stream_ticket(shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    """Live updates go straight to the API origin: Vercel's rewrite closes a stream after ~2 minutes and the
    page then misses what happened until it reconnects (17 Dec test: cut at 135 s). The session cookie belongs to
    the web origin, so the page trades it here for a short-lived signed ticket."""
    staff = current_staff.get()
    ticket = sign({"shop": shop_id, "staff": staff.id if staff else None, "iat": int(time.time())}, _ticket_secret(ctx))
    return {"url": f"{ctx.settings.public_api_url.rstrip('/')}/api/stream/live?t={ticket}", "expires_s": TICKET_S}


@router.get("/stream/live")
async def stream_live(request: Request, t: str = Query(..., max_length=600), ctx: AppContext = Depends(get_ctx)):
    payload = unsign(t, _ticket_secret(ctx), max_age_s=TICKET_S)
    if not payload or not payload.get("shop"):
        raise ApiError(401, "ticket_expired", "ask for a new stream ticket")
    shop_id, staff_id = payload["shop"], payload.get("staff")
    if staff_id:
        row = await asyncio.to_thread(active_account, ctx.engine, shop_id, staff_id)
        if row is None:
            raise ApiError(401, "login_required", "this staff sign-in has been revoked")
        request.state.staff = StaffIdentity(row.id, shop_id, row.name)
    return await _sse(request, ctx, shop_topic(shop_id), f"owner:{shop_id}")


@router.get("/stream/p/{token}")
async def stream_parchi(token: str, request: Request, ctx: AppContext = Depends(get_ctx)):
    job = cmd.job_by_parchi_token(ctx, token)
    if job is None:
        raise ApiError(404, "no_parchi", "this parchi link is not valid")
    return await _sse(request, ctx, job_topic(job["id"]))


@router.get("/stream/k/{token}")
async def stream_karigar(token: str, request: Request, ctx: AppContext = Depends(get_ctx)):
    k = _karigar_by_token(ctx, token)
    return await _sse(request, ctx, karigar_topic(k["id"]))


@router.get("/stream/calls/{call_id}")
async def stream_call(call_id: str, request: Request, token: str = Query(...), ctx: AppContext = Depends(get_ctx)):
    from app.agent.calls import call_by_token

    if call_by_token(ctx, call_id, token) is None:
        raise ApiError(404, "no_call", "call not found")
    return await _sse(request, ctx, f"call:{call_id}")


# ---------------------------------------------------------------------- Plivo


@router.post("/telephony/plivo/answer/{call_id}")
def plivo_answer(call_id: str, sig: str = Query(""), ctx: AppContext = Depends(get_ctx)):
    if not plivo.check_sig(ctx, call_id, sig):
        raise ApiError(403, "bad_signature", "bad signature")
    return Response(content=plivo.answer_xml(ctx, call_id), media_type="application/xml")


@router.post("/telephony/plivo/hangup/{call_id}")
def plivo_hangup(call_id: str, sig: str = Query(""), ctx: AppContext = Depends(get_ctx)):
    if not plivo.check_sig(ctx, call_id, sig):
        raise ApiError(403, "bad_signature", "bad signature")
    from app.agent.calls import hang_up

    hang_up(ctx, call_id)
    return {"ok": True}


@router.websocket("/telephony/plivo/stream/{call_id}")
async def plivo_stream(websocket: WebSocket, call_id: str, sig: str = Query("")):
    ctx: AppContext = websocket.app.state.ctx
    if ctx.settings.telephony_provider != "plivo" or not plivo.check_sig(ctx, call_id, sig):
        await websocket.close(code=4403)
        return
    from app.helpline import service

    try:
        session = await asyncio.to_thread(service.make_outbound_session, ctx, call_id, now=ctx.clock.local_now)
    except HelplineDisabled:
        await websocket.close(code=4503)
        return
    if not ctx.sarvam.enabled:
        await websocket.close(code=4503)
        return
    audio, captions = _helpline_hooks(ctx)
    await websocket.accept()
    await Bridge(ctx, websocket, PlivoProvider(), call_id=call_id, session=session, prompt_audio=audio,
                 prompt_text=captions, lang_backend=service.language_backend(ctx)).run()


# ---------------------------------------------------------------------- helpline plumbing


def _new_session(ctx: AppContext, from_phone: str, call_ref: str, karigar_id: str | None = None):
    """The helpline session for one inbound call. Raises HelplineDisabled."""
    from app.helpline import service

    return service.make_session(ctx, from_phone=from_phone, call_ref=call_ref, now=ctx.clock.local_now,
                                karigar_id=karigar_id)


def _helpline_hooks(ctx: AppContext):
    from app.helpline import service

    return (lambda key, vars_, lang: service.prompt_audio(ctx, key, vars_, lang),
            lambda key, vars_, lang: service.prompt_text(ctx, key, vars_, lang))


@router.post("/telephony/plivo/inbound", dependencies=[Depends(limit("plivo_inbound", 120))])
async def plivo_inbound(request: Request, ctx: AppContext = Depends(get_ctx)):
    if ctx.settings.telephony_provider != "plivo":
        raise ApiError(404, "not_found", "the carrier line is off")
    if not ctx.settings.pin_pepper or not ctx.sarvam.enabled:
        raise ApiError(503, "phone_unavailable", "keypad PIN and audio must be configured")
    raw = await request.form()
    if request.url.query or len(raw) != len(raw.multi_items()) or any(not isinstance(v, str) for v in raw.values()):
        raise ApiError(400, "bad_request", "invalid call callback")
    ref = await asyncio.to_thread(inbound_ticket, ctx, dict(raw),
                                 request.headers.get("x-plivo-signature-v3", ""),
                                 request.headers.get("x-plivo-signature-v3-nonce", ""))
    if ref is None:
        raise ApiError(403, "bad_signature", "call could not be verified")
    return Response(content=plivo.answer_xml(ctx, ref, inbound=True), media_type="application/xml")


@router.websocket("/telephony/plivo/inbound-stream/{call_ref}")
async def plivo_inbound_stream(websocket: WebSocket, call_ref: str, sig: str = Query("")):
    from app.helpline import service

    ctx: AppContext = websocket.app.state.ctx
    if ctx.settings.telephony_provider != "plivo" or not ctx.settings.pin_pepper or not ctx.sarvam.enabled:
        await websocket.close(code=4403)
        return
    phone = await asyncio.to_thread(take_inbound_ticket, ctx, call_ref, sig)
    if phone is None:
        await websocket.close(code=4403)
        return
    session = _new_session(ctx, phone, call_ref)
    audio, captions = _helpline_hooks(ctx)
    await websocket.accept()
    await Bridge(ctx, websocket, PlivoProvider(), session=session, prompt_audio=audio,
                 prompt_text=captions, lang_backend=service.language_backend(ctx)).run()


# ----------------------------------------------------- browser keypad helpline (TELEPHONY_PROVIDER=browser)


def _helpline_callers(ctx: AppContext, token: str) -> dict:
    me = _karigar_by_token(ctx, token)
    if not ctx.settings.demo_mode:
        return {"demo": False, "callers": [], "me": me["id"]}
    with ctx.engine.connect() as conn:
        others = directory.list_karigars(conn, me["shop_id"])
    return {"demo": True, "me": me["id"], "callers": [
        {"id": k["id"], "name": directory.display_name(k), "language": k["language"]} for k in others
        if not k["erased_at"]]}


@router.get("/k/{token}/helpline/callers", dependencies=[Depends(limit("sim", 60))])
def helpline_callers(token: str, ctx: AppContext = Depends(get_ctx)):
    """Demo only: whom the browser phone may call the helpline as (the picker). Empty outside demo mode."""
    return _helpline_callers(ctx, token)


@router.websocket("/telephony/browser/helpline")
async def browser_helpline(websocket: WebSocket, token: str = Query(""), as_: str | None = Query(None, alias="as")):
    ctx: AppContext = websocket.app.state.ctx
    if ctx.settings.telephony_provider != "browser":
        await websocket.close(code=4403)
        return
    try:
        who = await asyncio.to_thread(_karigar_by_token, ctx, token)
        if as_ and as_ != who["id"]:  # "call as another karigar" exists in demo mode only, within the same shop
            allowed = {c["id"] for c in (await asyncio.to_thread(_helpline_callers, ctx, token))["callers"]}
            if as_ not in allowed:
                raise ApiError(403, "forbidden", "not allowed")
            who = await asyncio.to_thread(lambda: _karigar_row(ctx, as_))
    except ApiError:
        await websocket.close(code=4403)
        return
    try:
        session = await asyncio.to_thread(_new_session, ctx, who["phone"] or "", new_id("browser"), who["id"])
    except HelplineDisabled:
        log.error("keypad helpline is off: PIN_PEPPER is not set")
        await websocket.close(code=4503)
        return
    audio, text = _helpline_hooks(ctx)
    await websocket.accept()
    await Bridge(ctx, websocket, BrowserProvider(), session=session, prompt_audio=audio, prompt_text=text).run()


@router.websocket("/telephony/browser/call/{call_id}")
async def browser_call(websocket: WebSocket, call_id: str, token: str = Query("")):
    """The agent rings the demo phone and he answers: the same language menu, name check and keypad PIN a real call
    has, then the page's call screen continues the conversation (HTTP turns, browser speech). The call token from
    the ring authorises this socket, exactly as it authorises the HTTP turns."""
    ctx: AppContext = websocket.app.state.ctx
    call = await asyncio.to_thread(call_by_token, ctx, call_id, token)
    if (ctx.settings.telephony_provider != "browser" or call is None or call["direction"] != "outbound"
            or call["status"] not in ("ringing", "in_progress")):
        await websocket.close(code=4403)
        return
    from app.helpline import service

    try:
        session = await asyncio.to_thread(service.make_outbound_session, ctx, call_id, now=ctx.clock.local_now)
    except HelplineDisabled:
        log.error("agent call refused on the browser phone: PIN_PEPPER is not set")
        await websocket.close(code=4503)
        return
    audio, text = _helpline_hooks(ctx)
    await websocket.accept()
    await Bridge(ctx, websocket, BrowserProvider(), call_id=call_id, session=session, prompt_audio=audio,
                 prompt_text=text, lang_backend=service.language_backend(ctx)).run()


def _karigar_row(ctx: AppContext, karigar_id: str) -> dict:
    with ctx.engine.connect() as conn:
        return directory.get_karigar(conn, karigar_id)


__all__ = ["notify"]
