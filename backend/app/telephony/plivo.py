"""Plivo, moved verbatim behind TelephonyProvider: same URLs, basic auth, stream_sig, XML and
playAudio (no streamId). Written against Plivo's documented Call API and Audio Streaming protocol."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from typing import TYPE_CHECKING
from xml.sax.saxutils import escape

import httpx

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


def answer_xml(ctx: AppContext, call_id: str) -> str:
    base = ctx.settings.public_api_url.rstrip("/").replace("https://", "wss://").replace("http://", "ws://")
    url = f"{base}/api/telephony/plivo/stream/{call_id}?sig={stream_sig(ctx, call_id)}"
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
        if inbound or not call_id:
            raise NotSupported("plivo has no inbound line")
        return answer_xml(ctx, call_id)

    def webhook_ok(self, ctx, *, call_id: str | None, token: str | None) -> bool:
        return bool(call_id) and check_sig(ctx, call_id, token)

    def parse_frame(self, raw: str) -> StreamEvent | None:
        try:
            msg = json.loads(raw)
        except ValueError:
            return None
        ev = msg.get("event") if isinstance(msg, dict) else None
        if ev == "start":
            return StreamEvent("start", call_ref=(msg.get("start") or {}).get("callId"))
        if ev == "media":
            return StreamEvent("media", audio_b64=(msg.get("media") or {}).get("payload", ""))
        if ev == "stop":
            return StreamEvent("closed")
        return None

    def play_frame(self, ulaw: bytes, *, stream_id: str | None) -> str:
        return json.dumps({"event": "playAudio", "media": {
            "contentType": "audio/x-mulaw", "sampleRate": 8000, "payload": base64.b64encode(ulaw).decode()}})

    def clear_frame(self, *, stream_id: str | None) -> str | None:
        return None
