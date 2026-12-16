"""Authenticated carrier callbacks and the isolated practice phone card."""

from __future__ import annotations

import asyncio
import contextlib
import hmac
from typing import Literal
from urllib.parse import parse_qsl
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field, StrictBool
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
    normalize_indian_mobile,
    normalize_number,
)

router = APIRouter()
HANGUP = '<Response><Hangup/></Response>'


class NumberIn(BaseModel):
    phone: str = Field(max_length=40)
    language: Literal["en", "hi", "kn", "te"] = "en"  # unused by the call: he picks a language on the menu
    consent: StrictBool = False
    attempt: UUID


def _carrier(ctx: AppContext):
    if not ctx.settings.vobiz_live_enabled or ctx.vobiz is None or ctx.carrier_ctx is None:
        raise ApiError(404, "line_off", "The carrier line is disabled")
    return ctx.vobiz


def _worker(ctx: AppContext, shop: str):
    worker = store.worker_for(ctx, shop)
    if not worker:
        raise ApiError(403, "practice_required", "Open your practice workspace first")
    return worker


@router.get("/api/demo/phone-line", dependencies=[Depends(limit("phone_card", 45))])
def card(response: Response, shop: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    worker = _worker(ctx, shop)
    response.headers["Cache-Control"] = "private, no-store"
    simulator = "/phone/" + portal_url(ctx.settings, worker).rsplit("/", 1)[-1]
    if not ctx.settings.vobiz_live_enabled or ctx.vobiz is None or ctx.carrier_ctx is None:
        return {"reason": "line_off", "simulator": simulator, "status": "idle"}
    box = store.read(ctx)
    last = store.latest(box, shop)
    status = store.status(last)
    reason = (store.cap_reason(ctx, box, last.get("number")) or store.budget_reason(ctx)) if status not in (
        "ringing", "connected",
    ) else None
    from app.agent.call_flow import call_policy

    carrier = ctx.carrier_ctx
    brain = call_policy(carrier, carrier.settings.call_brain)
    from app.agent.tools import ToolBox

    jobs = ToolBox(ctx, karigar_id=worker, call_id="", job_id=None).list_open_jobs()["open_jobs"]
    job_id = ToolBox(ctx, karigar_id=worker, call_id="", job_id=None).get_job(jobs[0]["job_no"])["id"] if jobs else None
    return {"reason": reason, "simulator": simulator, "status": status, "call_id": last.get("agent_call"),
            "brain": brain.name, "job_id": job_id,  # the job the call talks about (its first)
            "phase": last.get("phase"), "call_language": last.get("call_language"),
            "calls_left": store.calls_left(ctx, box),
            **({"pin": store.workspace_pin(ctx, shop)} if reason is None else {})}


@router.post("/api/demo/phone-line", dependencies=[Depends(limit("phone_submit", 5))])
def dial(body: NumberIn, request: Request, shop: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    provider = _carrier(ctx)
    worker = _worker(ctx, shop)
    if not request.app.state.limiter.hit(shop, "phone_submit_session", 3):
        raise ApiError(429, "rate_limited", "Too many requests; wait a minute")
    if not body.consent:
        raise ApiError(400, "consent_required", "Agree to one demo call first")
    try:
        number = normalize_indian_mobile(body.phone)
    except ValueError:
        raise ApiError(400, "bad_number", "Enter an Indian mobile number") from None
    ident = new_id("callback")
    try:
        row, reserved = store.reserve(ctx, shop, worker, number, body.language, str(body.attempt), ident)
    except store.LineUnavailable as exc:
        raise ApiError(409, str(exc), "Use the browser phone") from None
    if not reserved:
        return {"status": store.status(row)}
    store.announce(ctx, shop, "ringing")
    try:
        provider.place_call(ctx, call_id=ident, to_phone=number)
    except VobizError:
        store.finish(ctx, ident, failed=True)
    row = store.read(ctx).get("calls", {}).get(ident, row)
    return {"status": store.status(row)}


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
            or not callback_id or not _callback_id(callback_id)):
        raise ApiError(400, "bad_carrier_event", "Missing or invalid carrier call reference")
    if not callback_form_ok(ctx, request.url.path, form, request.headers.get("x-vobiz-signature", "")):
        raise ApiError(403, "carrier_unauthorized", "The carrier callback could not be verified")
    binding = query.get("sig", "")
    if len(binding) != 64 or not hmac.compare_digest(
        binding.encode(), digest(ctx, "callback", callback_id).encode(),
    ):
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
    accepted = caller == ctx.settings.vobiz_number and await run_in_threadpool(
        store.attach_outbound, ctx, callback_id, ref, callee)
    xml = provider.answer_xml(ctx, call_id=callback_id, inbound=False) if accepted else HANGUP
    return Response(xml, media_type="application/xml", headers={"Cache-Control": "no-store"})


@router.post(PREFIX + "/hangup", dependencies=[Depends(limit("carrier_hangup", 120))])
async def hangup(request: Request, ctx: AppContext = Depends(get_ctx)):
    _, _, ref, callback_id = await _webhook(request, ctx)
    await run_in_threadpool(store.finish, ctx, callback_id, provider_ref=ref)
    return {"ok": True}


@router.websocket(PREFIX + "/stream/{ident}")
async def stream(ws: WebSocket, ident: str, sig: str = ""):
    ctx = ws.app.state.ctx
    if (not ctx.settings.vobiz_live_enabled or not ctx.carrier_ctx or not _callback_id(ident)
            or len(sig) != 64 or not hmac.compare_digest(sig.encode(), digest(ctx, "stream", ident).encode())):
        await ws.close(code=4403)
        return
    row = await run_in_threadpool(store.take_stream, ctx, ident)
    if not row:
        await ws.close(code=4403)
        return
    ref = row["ref"]
    carrier = ctx.carrier_ctx
    gate = CarrierGate(carrier, ident, row)
    bridge = Bridge(
        carrier, ws, ctx.vobiz, session=gate, expected_call_ref=ref,
        prompt_audio=lambda key, values, lang: service.prompt_audio(carrier, key, values, lang),
        prompt_text=lambda key, values, lang: service.prompt_text(carrier, key, values, lang),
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


class DryRunIn(BaseModel):
    language: Literal["en", "hi", "kn", "te"]
    utterances: list[str] = Field(min_length=1, max_length=10)


@router.post("/api/demo/phone-line/dry-run", dependencies=[Depends(limit("phone_dry_run", 6))])
def dry_run(body: DryRunIn, request: Request, shop: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    """The production call brain on typed answers, no phone call: each utterance is the first answer of a fresh
    practice call (after the opening question), so one result never depends on another. Practice workspace only."""
    from app.agent import calls as agent_calls

    expected = ctx.settings.dry_run_token
    if not expected:
        raise ApiError(404, "not_found", "Not found")
    if not hmac.compare_digest(request.headers.get("x-dry-run-token", "").encode(), expected.encode()):
        raise ApiError(403, "forbidden", "A dry-run token is required")
    worker = _worker(ctx, shop)
    if not ctx.settings.vobiz_live_enabled or ctx.carrier_ctx is None:
        raise ApiError(404, "line_off", "The carrier line is disabled")
    carrier = ctx.carrier_ctx
    turns = []
    for text in body.utterances:
        text = text.strip()[:300]
        call_id = agent_calls.start_inbound(carrier, from_phone="", transport="vobiz", karigar_id=worker,
                                            practice_shop=shop, voice_language=body.language)["call_id"]
        if not call_id:
            raise ApiError(409, "workspace_unavailable", "The practice workspace has no worker")
        try:
            before = len(agent_calls._load(carrier, call_id)["state"].get("actions", []))
            reply = agent_calls.say(carrier, call_id, text)
            row = agent_calls._load(carrier, call_id)
            step = next((s for s in reversed(row.get("trace") or []) if s.get("kind") == "brain"), {})
            turns.append({"said": text, "via": step.get("via"), "ms": step.get("ms"), "errors": step.get("errors", []),
                          "reply": reply.lines, "english": reply.english, "lang": row["state"].get("voice_language"),
                          "tools": [a["tool"] for a in row["state"].get("actions", [])[before:]]})
        finally:
            if agent_calls._load(carrier, call_id)["status"] == "in_progress":
                agent_calls.hang_up(carrier, call_id, by="dry_run")
    return {"call_brain": carrier.settings.call_brain, "turns": turns}
