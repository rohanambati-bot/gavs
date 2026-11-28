"""Channels: the WhatsApp webhook, the WhatsApp simulator for the demo phone, live updates (SSE),
and the Plivo telephony callbacks."""

from __future__ import annotations

import asyncio
import json
import logging
import secrets

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, WebSocket
from fastapi.responses import PlainTextResponse, Response, StreamingResponse
from sqlalchemy import and_, or_, select

from app.agent import plivo
from app.api.deps import ApiError, get_ctx, limit, owner_shop
from app.api.schemas import SimSendIn
from app.context import AppContext
from app.core.realtime import job_topic, karigar_topic, shop_topic
from app.core.security import verify_meta_signature
from app.db import messages
from app.integrations.whatsapp import InboundMessage, parse_meta_webhook
from app.services import directory, notify
from app.services import jobs as cmd
from app.services.inbound import handle_inbound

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


__all__ = ["notify"]
