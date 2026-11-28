"""Real phone calls through Plivo, with the same agent brain as the browser phone.

Pipeline per call: Plivo bidirectional media stream (8 kHz mu-law over WebSocket) -> end-of-
utterance detection -> Sarvam speech-to-text -> agent policy (tools, guardrails) -> Sarvam
text-to-speech at 8 kHz -> mu-law -> playAudio back to Plivo. It uses only REST speech calls,
so it has no extra dependencies; the agent brain is transport-agnostic and can sit behind a
Pipecat pipeline instead without changing its tools or rules.

Status: written against Plivo's documented Call API and Audio Streaming protocol, but not yet
exercised against a live Plivo number. Run the browser phone for the demo until it is.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import logging
from xml.sax.saxutils import escape

import httpx
from fastapi import WebSocket

from app.agent import calls as agent_calls
from app.agent.audio import EndOfUtterance, pcm16_to_ulaw, resample, ulaw_to_pcm16, wav_unwrap, wav_wrap
from app.context import AppContext
from app.integrations.sarvam import SpeechUnavailable

log = logging.getLogger(__name__)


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


class PlivoBridge:
    def __init__(self, ctx: AppContext, ws: WebSocket, call_id: str):
        self.ctx, self.ws, self.call_id = ctx, ws, call_id
        self.vad = EndOfUtterance()
        self.lang = "hi"
        self.busy = False
        self.done = False

    async def speak(self, lines: list[str]) -> None:
        for text in lines:
            try:
                wav = await asyncio.to_thread(self.ctx.sarvam.synthesize, text, language=self.lang, sample_rate=8000)
                pcm, rate = wav_unwrap(wav)
                pcm = resample(pcm, rate, 8000)
            except (SpeechUnavailable, ValueError) as exc:
                log.warning("tts failed on call %s: %s", self.call_id, exc)
                continue
            payload = base64.b64encode(pcm16_to_ulaw(pcm)).decode()
            await self.ws.send_text(json.dumps({"event": "playAudio", "media": {
                "contentType": "audio/x-mulaw", "sampleRate": 8000, "payload": payload}}))

    async def on_start(self) -> None:
        call = await asyncio.to_thread(agent_calls._load, self.ctx, self.call_id)
        self.lang = agent_calls._facts(self.ctx, call).lang
        reply = await asyncio.to_thread(agent_calls.answer, self.ctx, self.call_id)
        await self.speak(reply.lines)
        self.done = reply.end is not None

    async def on_media(self, payload_b64: str) -> None:
        if self.busy or self.done:
            return
        utterance = self.vad.feed(ulaw_to_pcm16(base64.b64decode(payload_b64)))
        if utterance is None:
            return
        self.busy = True
        try:
            wav = wav_wrap(utterance, 8000)
            try:
                heard = await asyncio.to_thread(self.ctx.sarvam.transcribe, wav, "audio/wav", language=self.lang)
            except SpeechUnavailable:
                return
            if not heard.text:
                return
            reply = await asyncio.to_thread(agent_calls.say, self.ctx, self.call_id, heard.text)
            await self.speak(reply.lines)
            self.done = reply.end is not None
        finally:
            self.busy = False
            self.vad.reset()

    async def run(self) -> None:
        try:
            while True:
                msg = json.loads(await self.ws.receive_text())
                ev = msg.get("event")
                if ev == "start":
                    await self.on_start()
                elif ev == "media":
                    await self.on_media((msg.get("media") or {}).get("payload", ""))
                elif ev == "stop":
                    break
        finally:
            await asyncio.to_thread(agent_calls.hang_up, self.ctx, self.call_id)
