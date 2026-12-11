"""Plivo, moved verbatim behind TelephonyProvider: same URLs, basic auth, stream_sig, XML and
playAudio (no streamId). Written against Plivo's documented Call API and Audio Streaming protocol."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING
from xml.sax.saxutils import escape

import httpx
from plivo.utils import validate_v3_signature
from sqlalchemy import delete, select, text, update

from app.core.clock import iso
from app.db import phone_tickets, write_begin
from app.integrations.whatsapp import to_wa_number
from app.telephony.base import NotSupported, StreamEvent

if TYPE_CHECKING:
    from app.context import AppContext


def stream_sig(ctx: AppContext, call_id: str) -> str:
    return hmac.new(ctx.settings.secret_key.encode(), f"plivo:{call_id}".encode(), hashlib.sha256).hexdigest()[:32]


def check_sig(ctx: AppContext, call_id: str, sig: str | None) -> bool:
    return bool(sig) and hmac.compare_digest(stream_sig(ctx, call_id), sig or "")


def start_outbound(ctx: AppContext, *, call_id: str, to_phone: str) -> str | None:
    s = ctx.settings
    base = s.public_api_url.rstrip("/")
    sig = stream_sig(ctx, call_id)
    r = httpx.post(
        f"https://api.plivo.com/v1/Account/{s.plivo_auth_id}/Call/",
        auth=(s.plivo_auth_id or "", s.plivo_auth_token or ""),
        json={"from": (s.plivo_number or "").lstrip("+"), "to": to_phone.lstrip("+"),
              "answer_url": f"{base}/api/telephony/plivo/answer/{call_id}?sig={sig}", "answer_method": "POST",
              "hangup_url": f"{base}/api/telephony/plivo/hangup/{call_id}?sig={sig}", "hangup_method": "POST",
              "ring_timeout": 45},
        timeout=10,
    )
    r.raise_for_status()
    data = r.json()
    uuid = data.get("request_uuid")
    return uuid[0] if isinstance(uuid, list) else uuid


def inbound_ticket(ctx: AppContext, form: dict[str, str], signature: str, nonce: str) -> str | None:
    if not (signature and nonce and len(signature) <= 512 and len(nonce) <= 128 and ctx.settings.plivo_auth_token):
        return None
    url = f"{ctx.settings.public_api_url.rstrip('/')}/api/telephony/plivo/inbound"
    if not validate_v3_signature("POST", url, nonce, ctx.settings.plivo_auth_token, signature, form):
        return None
    ref = form.get("CallUUID", "")
    caller = to_wa_number(form.get("From", ""))
    if (not re.fullmatch(r"[a-zA-Z0-9-]{8,80}", ref) or not re.fullmatch(r"[1-9][0-9]{6,14}", caller)
            or to_wa_number(form.get("To", "")) != to_wa_number(ctx.settings.plivo_number or "")):
        return None
    now = datetime.now(UTC)
    with write_begin(ctx.engine) as conn:
        conn.execute(delete(phone_tickets).where(phone_tickets.c.expires_at < iso(now - timedelta(hours=1))))
        conn.execute(text(
            "INSERT INTO phone_tickets (call_ref, phone, expires_at) VALUES (:ref, :phone, :expires) "
            "ON CONFLICT (call_ref) DO NOTHING"
        ), {"ref": ref, "phone": f"+{caller}", "expires": iso(now + timedelta(minutes=2))})
    return ref


def take_inbound_ticket(ctx: AppContext, ref: str, sig: str) -> str | None:
    if not check_sig(ctx, f"inbound:{ref}", sig):
        return None
    with write_begin(ctx.engine) as conn:
        ticket = select(phone_tickets.c.phone).where(
            phone_tickets.c.call_ref == ref, phone_tickets.c.expires_at >= iso(datetime.now(UTC)),
            phone_tickets.c.phone.is_not(None),
        )
        if conn.dialect.name == "postgresql":
            ticket = ticket.with_for_update()
        number = conn.execute(ticket).scalar()
        if number:
            conn.execute(update(phone_tickets).where(phone_tickets.c.call_ref == ref).values(phone=None))
        return number


def answer_xml(ctx: AppContext, call_id: str, *, inbound: bool = False) -> str:
    base = ctx.settings.public_api_url.rstrip("/").replace("https://", "wss://").replace("http://", "ws://")
    route = "inbound-stream" if inbound else "stream"
    context_id = f"inbound:{call_id}" if inbound else call_id
    url = f"{base}/api/telephony/plivo/{route}/{call_id}?sig={stream_sig(ctx, context_id)}"
    return ('<?xml version="1.0" encoding="UTF-8"?><Response>'
            '<Stream bidirectional="true" keepCallAlive="true" contentType="audio/x-mulaw;rate=8000">'
            f"{escape(url)}</Stream></Response>")


class PlivoProvider:
    name = "plivo"
    chunk = None  # whole utterance in one playAudio frame, as before

    def place_call(self, ctx, *, call_id: str, to_phone: str) -> str | None:
        return start_outbound(ctx, call_id=call_id, to_phone=to_phone)

    def hangup(self, ctx, provider_call_id: str) -> None:
        raise NotSupported("plivo hangup by API is not used")

    def speak_text(self, ctx, provider_call_id: str, text: str, lang: str) -> None:
        raise NotSupported("plivo has no REST text-to-speech here")

    def answer_xml(self, ctx, *, call_id: str | None, inbound: bool, call_ref: str | None = None) -> str:
        id_ = call_ref if inbound else call_id
        if id_ is None:
            raise ValueError("missing call reference")
        return answer_xml(ctx, id_, inbound=inbound)

    def webhook_ok(self, ctx, *, call_id: str | None, token: str | None) -> bool:
        return bool(call_id) and check_sig(ctx, call_id, token)

    def parse_frame(self, raw: str) -> StreamEvent | None:
        try:
            msg = json.loads(raw)
        except ValueError:
            return None
        ev = msg.get("event") if isinstance(msg, dict) else None
        if ev == "start":
            start = msg.get("start") or {}
            return StreamEvent("start", call_ref=start.get("callId"), stream_id=start.get("streamId"))
        if ev == "dtmf":
            digit = (msg.get("dtmf") or {}).get("digit")
            if isinstance(digit, str) and len(digit) == 1 and digit in "0123456789*#":
                return StreamEvent("dtmf", digit=digit, stream_id=msg.get("streamId"))
        if ev == "media":
            return StreamEvent("media", audio_b64=(msg.get("media") or {}).get("payload", ""))
        if ev == "stop":
            return StreamEvent("closed")
        return None

    def play_frame(self, ulaw: bytes, *, stream_id: str | None) -> str:
        return json.dumps({"event": "playAudio", "media": {
            "contentType": "audio/x-mulaw", "sampleRate": 8000, "payload": base64.b64encode(ulaw).decode()}})

    def clear_frame(self, *, stream_id: str | None) -> str | None:
        return json.dumps({"event": "clearAudio", "streamId": stream_id}) if stream_id else None
