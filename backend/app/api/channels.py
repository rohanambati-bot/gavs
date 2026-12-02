"""Channels: the WhatsApp webhook, the WhatsApp simulator for the demo phone, live updates (SSE),
and the Plivo and Vobiz telephony callbacks."""

from __future__ import annotations

import asyncio
import json
import logging
import secrets
import time

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, WebSocket
from fastapi.responses import PlainTextResponse, Response, StreamingResponse
from sqlalchemy import and_, or_, select

from app.agent import plivo
from app.agent.calls import _load as _load_call
from app.api.deps import ApiError, get_ctx, limit, owner_shop
from app.api.schemas import SimSendIn
from app.context import AppContext
from app.core.realtime import job_topic, karigar_topic, shop_topic
from app.core.security import new_id, verify_meta_signature
from app.db import messages
from app.helpline.ports import HelplineDisabled
from app.integrations.whatsapp import InboundMessage, parse_meta_webhook
from app.services import directory, notify
from app.services import jobs as cmd
from app.services.inbound import handle_inbound
from app.telephony.bridge import Bridge
from app.telephony.browser import BrowserProvider
from app.telephony.vobiz import (
    VobizError,
    VobizProvider,
    callback_signature_ok,
    parse_ref,
    record_hangup,
    reserve_call,
)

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
        await asyncio.to_thread(_update_status, ctx, st.provider_message_id, st.status)
    for msg in inbound:
        try:
            await asyncio.to_thread(handle_inbound, ctx, msg)
        except Exception:  # one bad message must not make Meta retry the whole batch forever
            log.exception("inbound whatsapp message failed")
    return {"ok": True}


def _update_status(ctx: AppContext, provider_id: str, status: str) -> None:
    from app.db import write_begin

    with write_begin(ctx.engine) as conn:
        conn.execute(messages.update().where(messages.c.provider_message_id == provider_id).values(status=status))


# ------------------------------------------------- WhatsApp simulator (demo phone)


def _require_simulator(ctx: AppContext) -> None:
    if ctx.whatsapp.name != "simulator":
        raise ApiError(404, "not_found", "the WhatsApp simulator is off; real WhatsApp is configured")


def _thread(ctx: AppContext, *, karigar_id: str | None = None, shop_id: str | None = None) -> list[dict]:
    with ctx.engine.connect() as conn:
        if karigar_id:
            q = select(messages).where(messages.c.karigar_id == karigar_id)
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
            "provider": ctx.whatsapp.name, "messages": _thread(ctx, karigar_id=k["id"])}


@router.post("/sim/whatsapp/{token}/send", dependencies=[Depends(limit("sim", 120))])
def sim_send(token: str, body: SimSendIn, ctx: AppContext = Depends(get_ctx)):
    _require_simulator(ctx)
    k = _karigar_by_token(ctx, token)
    if not body.text and not body.button_id:
        raise ApiError(400, "empty", "type a message or tap a button")
    msg = InboundMessage(from_phone=k["phone"], provider_message_id=f"sim_in_{secrets.token_hex(6)}",
                         kind="button" if body.button_id else "text", text=body.button_title or body.text,
                         button_id=body.button_id)
    return handle_inbound(ctx, msg)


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
    return await asyncio.to_thread(handle_inbound, ctx, msg, audio=(data, audio.content_type or "audio/webm"))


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
                    yield ": keepalive\n\n"
                    continue
                yield f"event: update\ndata: {json.dumps(msg, ensure_ascii=False)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no",
                                      "Connection": "keep-alive"})


@router.get("/stream")
async def stream_owner(request: Request, shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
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
    if not plivo.check_sig(ctx, call_id, sig):
        await websocket.close(code=4403)
        return
    await websocket.accept()
    await plivo.PlivoBridge(ctx, websocket, call_id).run()


# ---------------------------------------------------------------------- Vobiz

# Inbound calls answered but whose stream has not connected yet: CallUUID -> (helpline session, time).
# shortcut: in-process memory, so one API worker per deployment; use a shared store if that changes.
_pending: dict[str, tuple[object, float]] = {}
PENDING_TTL_S = 120


def _vobiz(ctx: AppContext) -> VobizProvider:
    if not isinstance(ctx.telephony, VobizProvider):
        raise ApiError(404, "not_found", "Vobiz is not the configured phone provider")
    return ctx.telephony


def _new_session(ctx: AppContext, from_phone: str, call_ref: str):
    """The helpline session for one inbound call (Track B's service). Raises HelplineDisabled."""
    from app.helpline import service

    return service.make_session(ctx, from_phone=from_phone, call_ref=call_ref, now=ctx.clock.local_now)


def _helpline_hooks(ctx: AppContext):
    from app.helpline import service

    return (lambda key, vars_, lang: service.prompt_audio(ctx, key, vars_, lang),
            lambda key, vars_, lang: service.prompt_text(ctx, key, vars_, lang))


def _xml(content: str) -> Response:
    return Response(content=content, media_type="application/xml")


def _check_vobiz_callback(ctx: AppContext, vz: VobizProvider, request: Request, call_id: str | None,
                          token: str | None) -> None:
    """The ?k= token is always required. The Vobiz signature is required too unless VOBIZ_REQUIRE_SIGNATURE=false.
    Only booleans are logged (which signature headers were present), never a value."""
    h = {k.lower() for k in request.headers}
    present = {"v3": bool({"x-vobiz-signature-v3", "x-vobiz-signature-ma-v3"} & h),
               "v2": bool({"x-vobiz-signature-v2", "x-vobiz-signature-ma-v2"} & h),
               "nonce": bool({"x-vobiz-signature-v3-nonce", "x-vobiz-signature-v2-nonce"} & h)}
    signed = callback_signature_ok(ctx, request.url.path, request.headers)
    token_ok = vz.webhook_ok(ctx, call_id=call_id, token=token)
    log.info("vobiz callback %s: v3_header=%s v2_header=%s nonce_header=%s signature_valid=%s token_ok=%s",
             request.url.path.rsplit("/", 1)[-1], present["v3"], present["v2"], present["nonce"], signed, token_ok)
    if not (token_ok and (signed or not ctx.settings.vobiz_require_signature)):
        raise ApiError(403, "forbidden", "not allowed")  # nothing about why


async def _form(request: Request) -> dict:
    try:
        data = await request.json() if "json" in request.headers.get("content-type", "") else await request.form()
    except Exception:
        return {}
    return dict(data) if hasattr(data, "items") else {}


@router.post("/telephony/vobiz/answer")
async def vobiz_answer(request: Request, call_id: str | None = Query(None), k: str | None = Query(None),
                       ctx: AppContext = Depends(get_ctx)):
    vz = _vobiz(ctx)
    _check_vobiz_callback(ctx, vz, request, call_id, k)
    form = await _form(request)
    if str(form.get("Direction", "")).lower() != "inbound":
        try:
            await asyncio.to_thread(_load_call, ctx, call_id or "")
        except ValueError:
            raise ApiError(403, "forbidden", "not allowed") from None
        if not ctx.settings.pin_pepper:  # no PIN check possible: no job detail may be spoken, so do not connect
            log.error("outbound call refused: PIN_PEPPER is not set")
            return _xml(vz.hangup_xml())
        return _xml(vz.answer_xml(ctx, call_id=call_id, inbound=False))
    call_uuid, caller = str(form.get("CallUUID") or ""), str(form.get("From") or "")
    if not ctx.settings.pin_pepper or not call_uuid:
        if not ctx.settings.pin_pepper:
            log.error("keypad helpline is off: PIN_PEPPER is not set; answering with a hang-up")
        return _xml(vz.hangup_xml())
    try:
        await asyncio.to_thread(reserve_call, ctx, call_uuid)
    except VobizError:
        log.error("vobiz call cap reached; answering with a hang-up")
        return _xml(vz.hangup_xml())
    try:
        session = await asyncio.to_thread(_new_session, ctx, caller, call_uuid)
    except HelplineDisabled:
        log.error("keypad helpline is off (HelplineDisabled); answering with a hang-up")
        return _xml(vz.hangup_xml())
    now = time.monotonic()
    for key in [c for c, (_, t) in _pending.items() if now - t > PENDING_TTL_S]:
        del _pending[key]
    _pending[call_uuid] = (session, now)
    return _xml(vz.answer_xml(ctx, call_id=None, inbound=True, call_ref=call_uuid))


@router.post("/telephony/vobiz/hangup")
async def vobiz_hangup(request: Request, call_id: str | None = Query(None), k: str | None = Query(None),
                       ctx: AppContext = Depends(get_ctx)):
    vz = _vobiz(ctx)
    _check_vobiz_callback(ctx, vz, request, call_id, k)
    await asyncio.to_thread(record_hangup, ctx, await _form(request))
    if call_id:  # inbound keypad calls have no row of their own; the socket closing ends those
        from app.agent.calls import hang_up

        try:
            await asyncio.to_thread(hang_up, ctx, call_id)
        except ValueError:
            raise ApiError(403, "forbidden", "not allowed") from None
    return {"ok": True}


@router.websocket("/telephony/vobiz/stream/{ref}")
async def vobiz_stream(websocket: WebSocket, ref: str):
    ctx: AppContext = websocket.app.state.ctx
    parsed = parse_ref(ctx, ref) if isinstance(ctx.telephony, VobizProvider) else None
    if parsed is None:
        await websocket.close(code=4403)
        return
    kind, ident = parsed
    if kind == "o":
        audio, text = _helpline_hooks(ctx)
        from app.helpline import service

        try:  # language menu, name check and PIN come first; the agent speaks job details only after them
            session = await asyncio.to_thread(service.make_outbound_session, ctx, ident, now=ctx.clock.local_now)
        except HelplineDisabled:
            await websocket.close(code=4503)
            return
        bridge = Bridge(ctx, websocket, ctx.telephony, call_id=ident, session=session, prompt_audio=audio,
                        prompt_text=text, lang_backend=service.language_backend(ctx))
    else:
        entry = _pending.pop(ident, None)
        if entry is None:
            await websocket.close(code=4403)
            return
        audio, text = _helpline_hooks(ctx)
        bridge = Bridge(ctx, websocket, ctx.telephony, session=entry[0], prompt_audio=audio, prompt_text=text)
    await websocket.accept()
    await bridge.run()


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
        session = await asyncio.to_thread(_new_session, ctx, who["phone"] or "", new_id("browser"))
    except HelplineDisabled:
        log.error("keypad helpline is off: PIN_PEPPER is not set")
        await websocket.close(code=4503)
        return
    audio, text = _helpline_hooks(ctx)
    await websocket.accept()
    await Bridge(ctx, websocket, BrowserProvider(), session=session, prompt_audio=audio, prompt_text=text).run()


def _karigar_row(ctx: AppContext, karigar_id: str) -> dict:
    with ctx.engine.connect() as conn:
        return directory.get_karigar(conn, karigar_id)


__all__ = ["notify"]
