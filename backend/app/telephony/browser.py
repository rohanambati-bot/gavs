"""The browser phone: the demo's phone line, over our own WebSocket.

The page speaks the same JSON frames a media-stream provider does (start, media, dtmf in; playAudio,
clearAudio out), so the very same Bridge, HelplineSession and prompt audio run. Frames to the page also
carry a caption (the prompt's text), and when there is no audio the page speaks that text itself.

Once the keypad part is done (the PIN was right, or key 9 asked for the assistant), the conversation moves
to the call screen, which talks to the agent over HTTP and uses the browser's own speech recognition: the
`ai_frame` tells the page which call to continue. No Sarvam key is needed anywhere on this path.
"""

from __future__ import annotations

import base64
import json

from app.telephony.base import NotSupported, StreamEvent

DIGITS = set("0123456789*#ABCD")


class BrowserProvider:
    name = "browser"
    chunk = None  # the page decodes a whole clip at once
    http_handoff = True  # after the PIN (or key 9) the call screen takes over over HTTP

    # REST side: there is no phone network behind the page
    def place_call(self, ctx, *, call_id: str, to_phone: str) -> str | None:
        return None  # the page rings when it gets the live "call_ringing" message

    def hangup(self, ctx, provider_call_id: str) -> None:
        return None  # the route returns and the socket closes, which ends the call on the page

    def speak_text(self, ctx, provider_call_id: str, text: str, lang: str) -> None:
        raise NotSupported("the page speaks captions itself")

    # WebSocket side
    def parse_frame(self, raw: str) -> StreamEvent | None:
        try:
            msg = json.loads(raw)
        except ValueError:
            return None
        if not isinstance(msg, dict):
            return None
        ev = msg.get("event")
        body = msg.get(ev) if isinstance(ev, str) else None
        if not isinstance(body, dict):
            return None
        if ev == "start":
            rate = (body.get("mediaFormat") or {}).get("sampleRate") if isinstance(body.get("mediaFormat"), dict) \
                else None
            return StreamEvent("start", call_ref=body.get("callId"), stream_id=body.get("streamId"),
                               sample_rate=rate if isinstance(rate, int) else None)
        if ev == "media":
            return StreamEvent("media", audio_b64=body.get("payload") or "")
        if ev == "dtmf" and isinstance(body.get("digit"), str) and body["digit"] in DIGITS:
            return StreamEvent("dtmf", digit=body["digit"])
        return None

    def play_frame(self, ulaw: bytes, *, stream_id: str | None) -> str:
        return json.dumps({"event": "playAudio", "streamId": stream_id, "media": {
            "contentType": "audio/x-mulaw", "sampleRate": 8000, "payload": base64.b64encode(ulaw).decode()}})

    def clear_frame(self, *, stream_id: str | None) -> str | None:
        return json.dumps({"event": "clearAudio", "streamId": stream_id})

    def caption_frame(self, key: str, text: str, audio: bool) -> str:
        return json.dumps({"event": "caption", "key": key, "text": text, "audio": audio})

    @staticmethod
    def ai_frame(*, call_id: str, token: str, lines: list[str], lang: str, ended: bool, outcome: str | None,
                 purpose: str, speech: bool) -> str:
        """The keypad part is over: the page continues this call on the call screen (HTTP turns)."""
        return json.dumps({"event": "ai", "call_id": call_id, "token": token, "purpose": purpose, "opening": {
            "lines": lines, "ended": ended, "outcome": outcome, "status": "in_progress", "speech": speech,
            "lang": lang}})
