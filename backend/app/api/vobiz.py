"""Authenticated carrier callbacks and the isolated practice phone card."""

from __future__ import annotations

import asyncio
import contextlib
import hmac
from urllib.parse import parse_qsl

from fastapi import APIRouter, Depends, Request, Response, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from app.api.deps import ApiError, get_ctx, limit, owner_shop
from app.context import AppContext
from app.core.security import new_id
from app.helpline import service
from app.helpline.carrier_gate import CarrierGate
from app.services.links import portal_url
from app.telephony import vobiz_state as store
from app.telephony.bridge import Bridge
from app.telephony.vobiz import (
    PREFIX,
    REFERENCE,
    VobizError,
    call_limit,
    callback_form_ok,
    callback_signature_ok,
    digest,
    normalize_number,
)

router = APIRouter()
HANGUP = '<Response><Hangup/></Response>'


class NumberIn(BaseModel):
    phone: str = Field(min_length=7, max_length=32)


def _carrier(ctx: AppContext):
    if not ctx.settings.vobiz_live_enabled or ctx.vobiz is None or ctx.carrier_ctx is None:
        raise ApiError(404, "line_off", "The carrier line is disabled")
    return ctx.vobiz


def _worker(ctx: AppContext, shop: str):
    worker = store.worker_for(ctx, shop)
    if not worker:
        raise ApiError(403, "practice_required", "Open your practice workspace first")
    return worker


def _phone(raw: str) -> str:
    try:
        return normalize_number(raw)
    except ValueError:
        raise ApiError(400, "bad_number", "Use a telephone number with its country code") from None


@router.get("/api/demo/phone-line", dependencies=[Depends(limit("phone_card", 30))])
def card(response: Response, shop: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    worker = _worker(ctx, shop)
    response.headers["Cache-Control"] = "private, no-store"
    box = store.read(ctx) if ctx.vobiz else {}
    verified = box.get("verified", {}).get(shop, {})
    issued = next((c for c in box.get("codes", {}).values() if c["shop"] == shop and c["expires"] > store.now()), {})
    problem = box.get("reasons", {}).get(shop, {})
    key = issued.get("number") or verified.get("number")
    reason = "line_off"
    if ctx.settings.vobiz_live_enabled and ctx.vobiz and ctx.carrier_ctx:
        reason = (problem.get("reason") if problem.get("expires", 0) > store.now() else None) or (
            store.cap_reason(ctx, box, key) or store.budget_reason(ctx))
    return {
        "number": ctx.settings.vobiz_number if reason is None else None,
        "reason": reason,
        "callback_ready": bool(verified.get("expires", 0) > store.now()
                               and verified.get("number") not in box.get("used", {})),
        "simulator": "/phone/" + portal_url(ctx.settings, worker).rsplit("/", 1)[-1],
    }


@router.post("/api/demo/phone-line/code", dependencies=[Depends(limit("phone_code", 5))])
def issue_code(body: NumberIn, response: Response, shop: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    _carrier(ctx)
    response.headers["Cache-Control"] = "private, no-store"
    number = _phone(body.phone)
    try:
        code, expiry = store.issue(ctx, shop, _worker(ctx, shop), number)
    except store.LineUnavailable as exc:
        raise ApiError(409, str(exc), "Use the browser phone") from None
    return {"code": code, "expires_at": expiry}


@router.post("/api/demo/phone-line/callback", dependencies=[Depends(limit("phone_callback", 5))])
def callback(body: NumberIn, shop: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    provider = _carrier(ctx)
    _worker(ctx, shop)
    number = _phone(body.phone)
    ident = new_id("callback")
    try:
        store.mark_callback(ctx, shop, number, ident)
    except store.LineUnavailable as exc:
        raise ApiError(409, str(exc), "Use the browser phone") from None
    store.announce(ctx, shop, "ringing")
    try:
        provider.place_call(ctx, call_id=ident, to_phone=number)
    except VobizError:
        store.finish(ctx, ident)
        raise ApiError(503, "callback_unconfirmed", "The carrier did not confirm the callback. Use the browser phone") \
            from None
    return {"accepted": True}


async def _webhook(request: Request, ctx: AppContext):
    provider = _carrier(ctx)
    query = request.query_params
    if (len(query) != len(query.multi_items()) or set(query) - {"k", "call_id", "sig"}
            or not provider.webhook_ok(ctx, call_id=None, token=query.get("k"))
            or not callback_signature_ok(ctx, request.url.path, request.headers)):
        raise ApiError(403, "carrier_unauthorized", "The carrier callback could not be verified")
    if request.headers.get("content-type", "").split(";")[0] != "application/x-www-form-urlencoded":
        raise ApiError(400, "bad_carrier_event", "Expected a carrier form")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > 8192:
            raise ApiError(413, "bad_carrier_event", "Carrier form is too large")
    try:
        pairs = parse_qsl(data.decode(), max_num_fields=50, errors="strict", keep_blank_values=True)
    except ValueError:
        raise ApiError(400, "bad_carrier_event", "Invalid carrier form") from None
    form = dict(pairs)
    ref = form.get("CallUUID", "")
    callback_id = query.get("call_id")
    if (len(form) != len(pairs) or not REFERENCE.fullmatch(ref)
            or (callback_id is not None and not _callback_id(callback_id))):
        raise ApiError(400, "bad_carrier_event", "Missing or invalid carrier call reference")
    if not callback_form_ok(ctx, request.url.path, form, request.headers.get("x-vobiz-signature", "")):
        raise ApiError(403, "carrier_unauthorized", "The carrier callback could not be verified")
    if callback_id is not None:
        binding = query.get("sig", "")
        if len(binding) != 64 or not hmac.compare_digest(
            binding.encode(), digest(ctx, "callback", callback_id).encode(),
        ):
            raise ApiError(403, "carrier_unauthorized", "The carrier callback could not be verified")
    elif "sig" in query:
        raise ApiError(403, "carrier_unauthorized", "The carrier callback could not be verified")
    proof = digest(ctx, "event", repr((callback_id, sorted(form.items()))))
    if not await run_in_threadpool(store.remember_nonce, ctx, request.url.path,
                                  request.headers["x-vobiz-signature-v3-nonce"], proof):
        raise ApiError(403, "carrier_unauthorized", "The carrier callback could not be verified")
    return provider, form, ref, callback_id


def _callback_id(value: str) -> bool:
    return value.startswith("callback_") and bool(REFERENCE.fullmatch(value))


@router.post(PREFIX + "/answer", dependencies=[Depends(limit("carrier_answer", 120))])
async def answer(request: Request, ctx: AppContext = Depends(get_ctx)):
    provider, form, ref, callback_id = await _webhook(request, ctx)
    try:
        caller = normalize_number(form.get("From", ""))
        callee = normalize_number(form.get("To", ""))
    except ValueError:
        return Response(HANGUP, media_type="application/xml")
    if callback_id:
        ident = callback_id
        accepted = caller == ctx.settings.vobiz_number and await run_in_threadpool(
            store.attach_outbound, ctx, ident, ref, callee)
    else:
        ident = "in_" + ref
        accepted = callee == ctx.settings.vobiz_number and len(ident) <= 100 and await run_in_threadpool(
            store.admit_inbound, ctx, ident, caller)
    xml = provider.answer_xml(ctx, call_id=ident, inbound=not callback_id) if accepted else HANGUP
    return Response(xml, media_type="application/xml", headers={"Cache-Control": "no-store"})


@router.post(PREFIX + "/hangup", dependencies=[Depends(limit("carrier_hangup", 120))])
async def hangup(request: Request, ctx: AppContext = Depends(get_ctx)):
    _, _, ref, callback_id = await _webhook(request, ctx)
    ident = callback_id or "in_" + ref
    await run_in_threadpool(store.finish, ctx, ident, provider_ref=ref)
    return {"ok": True}


@router.websocket(PREFIX + "/stream/{ident}")
async def stream(ws: WebSocket, ident: str, sig: str = ""):
    ctx = ws.app.state.ctx
    if (not ctx.settings.vobiz_live_enabled or not ctx.carrier_ctx or not REFERENCE.fullmatch(ident)
            or len(sig) != 64 or not hmac.compare_digest(sig.encode(), digest(ctx, "stream", ident).encode())):
        await ws.close(code=4403)
        return
    row = await run_in_threadpool(store.take_stream, ctx, ident)
    if not row:
        await ws.close(code=4403)
        return
    ref = row.get("ref") if row["direction"] == "outbound" else ident.removeprefix("in_")
    carrier = ctx.carrier_ctx
    gate = CarrierGate(carrier, ident, ref, row)
    bridge = Bridge(
        carrier, ws, ctx.vobiz, session=gate, expected_call_ref=ref,
        prompt_audio=lambda key, values, lang: service.prompt_audio(carrier, key, values, lang),
        prompt_text=lambda key, values, lang: service.prompt_text(carrier, key, values, lang),
        lang_backend=service.language_backend(carrier),
    )

    async def watch_terminal():
        while True:
            await asyncio.sleep(1.5)
            snapshot = await run_in_threadpool(store.read, ctx)
            if snapshot.get("calls", {}).get(ident, {}).get("status") != "streaming":
                return

    await ws.accept()
    runner = asyncio.create_task(bridge.run())
    monitor = asyncio.create_task(watch_terminal())
    try:
        await asyncio.wait((runner, monitor), timeout=call_limit(ctx), return_when=asyncio.FIRST_COMPLETED)
    finally:
        runner.cancel()
        monitor.cancel()
        # The Stream XML also ends the carrier call as soon as this socket closes.
        with contextlib.suppress(RuntimeError, WebSocketDisconnect):
            await ws.close()
        await asyncio.gather(runner, monitor, return_exceptions=True)
        await run_in_threadpool(store.finish, ctx, ident)
