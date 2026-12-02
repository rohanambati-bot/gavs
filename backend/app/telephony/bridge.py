"""One phone call over a provider's media WebSocket.

AI mode: 8 kHz mu-law -> end-of-utterance detection -> Sarvam STT -> agent policy -> Sarvam TTS ->
play frame (the old PlivoBridge loop). Keypad mode (helpline): digits go to a HelplineSession and
every media frame is dropped before it is decoded, buffered or sent anywhere, so no spoken word
reaches STT before the caller has signed in. Digits are never logged.
"""

from __future__ import annotations

import asyncio
import base64
import logging
from collections.abc import Callable

from fastapi import WebSocket, WebSocketDisconnect

from app.agent import calls as agent_calls
from app.agent.audio import EndOfUtterance, pcm16_to_ulaw, resample, ulaw_to_pcm16, wav_unwrap, wav_wrap
from app.helpline.ports import HandOff, Hangup, Say
from app.integrations.sarvam import SpeechUnavailable

log = logging.getLogger(__name__)
IDLE_S = 1.0  # how often a keypad call is nudged with on_idle
MAX_GOODBYE_S = 20.0  # longest we wait for a last prompt to finish before hanging up

# (key, vars, lang) -> mu-law 8 kHz bytes, or None when the audio is unavailable
PromptAudio = Callable[[str, dict, str], bytes | None]
# (key, vars, lang) -> the sentence as text, for the provider's own text-to-speech fallback
PromptText = Callable[[str, dict, str], str | None]


class Bridge:
    def __init__(self, ctx, ws: WebSocket, provider, *, call_id: str | None = None, session=None,
                 prompt_audio: PromptAudio | None = None, prompt_text: PromptText | None = None):
        self.ctx, self.ws, self.provider = ctx, ws, provider
        self.call_id = call_id  # the calls row; None until the keypad caller is handed to the AI
        self.session, self.prompt_audio, self.prompt_text = session, prompt_audio, prompt_text
        self.keypad = session is not None
        self.vad = EndOfUtterance()
        self.lang = "hi"
        self.busy = False
        self.done = False
        self.closing = False
        self.call_ref: str | None = None
        self.stream_id: str | None = None
        self.play_until = 0.0  # loop time when the audio queued so far has finished playing (8000 bytes = 1 s)
        self.fresh_prompt = False  # a prompt was queued; the silence timer starts when it has played

    # ------------------------------------------------------------------ sending

    async def _send_ulaw(self, ulaw: bytes) -> None:
        now = asyncio.get_running_loop().time()
        self.play_until = max(self.play_until, now) + len(ulaw) / 8000
        self.fresh_prompt = True
        step = getattr(self.provider, "chunk", None) or len(ulaw) or 1
        for i in range(0, len(ulaw), step):
            await self.ws.send_text(self.provider.play_frame(ulaw[i:i + step], stream_id=self.stream_id))

    async def speak(self, lines: list[str]) -> None:
        for text in lines:
            try:
                wav = await asyncio.to_thread(self.ctx.sarvam.synthesize, text, language=self.lang, sample_rate=8000)
                pcm, rate = wav_unwrap(wav)
                pcm = resample(pcm, rate, 8000)
            except (SpeechUnavailable, ValueError) as exc:
                log.warning("tts failed on call %s: %s", self.call_id, exc)
                continue
            await self._send_ulaw(pcm16_to_ulaw(pcm))

    # ---------------------------------------------------------------- AI mode

    async def _ai_open(self, *, handed_off: bool) -> None:
        call = await asyncio.to_thread(agent_calls._load, self.ctx, self.call_id)
        self.lang = agent_calls._facts(self.ctx, call).lang
        if handed_off:  # the opening line was written when the call row was created
            lines = [t["text"] for t in call["transcript"] or [] if t["role"] == "agent"]
        else:
            reply = await asyncio.to_thread(agent_calls.answer, self.ctx, self.call_id)
            lines, self.done = reply.lines, reply.end is not None
        await self.speak(lines)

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

    # ------------------------------------------------------------- keypad mode

    async def _hangup(self) -> None:
        self.closing = True
        # shortcut: waits out the queued audio so the goodbye is heard; capped, and not used for text fallback
        await asyncio.sleep(min(max(self.play_until - asyncio.get_running_loop().time(), 0), MAX_GOODBYE_S))
        if self.call_ref:
            try:
                await asyncio.to_thread(self.provider.hangup, self.ctx, self.call_ref)
            except Exception as exc:  # the call is ending anyway
                log.warning("hangup request failed: %s", exc.__class__.__name__)

    async def _say(self, out: Say) -> None:
        lang = getattr(self.session, "lang", "hi")
        audio = await asyncio.to_thread(self.prompt_audio, out.key, out.vars, lang) if self.prompt_audio else None
        text = await asyncio.to_thread(self.prompt_text, out.key, out.vars, lang) if self.prompt_text else None
        caption = getattr(self.provider, "caption_frame", None)  # only the browser phone shows captions
        if caption:
            await self.ws.send_text(caption(out.key, text or "", bool(audio)))
        if audio:
            await self._send_ulaw(audio)
            return
        if caption:
            return  # the page speaks the caption itself
        try:
            if not text or not self.call_ref:
                raise RuntimeError("no text fallback")
            await asyncio.to_thread(self.provider.speak_text, self.ctx, self.call_ref, text, lang)
        except Exception as exc:
            log.warning("prompt %s could not be played (%s); hanging up", out.key, exc.__class__.__name__)
            await self._hangup()

    async def _run_outs(self, outs: list) -> None:
        for out in outs:
            if self.closing:
                return
            if isinstance(out, Say):
                await self._say(out)
            elif isinstance(out, Hangup):
                await self._hangup()
            elif isinstance(out, HandOff):
                self.keypad, self.call_id = False, out.call_id
                await self._ai_open(handed_off=True)

    async def _barge_in(self) -> None:
        """A key press cuts off the prompt still playing, so answers never talk over each other."""
        loop = asyncio.get_running_loop()
        if self.play_until > loop.time():
            frame = self.provider.clear_frame(stream_id=self.stream_id)
            if frame:
                await self.ws.send_text(frame)
        self.play_until, self.fresh_prompt = 0.0, False

    async def _tick(self) -> None:
        """About once a second: the silence timer only runs once the last prompt has finished playing."""
        if asyncio.get_running_loop().time() < self.play_until:
            return
        if self.fresh_prompt:
            self.fresh_prompt = False
            self.session.prompt_done()
            return
        await self._run_outs(await asyncio.to_thread(self.session.on_idle))

    # -------------------------------------------------------------------- loop

    async def _pump(self, queue: asyncio.Queue) -> None:
        try:
            while True:
                await queue.put(await self.ws.receive_text())
        except WebSocketDisconnect:
            await queue.put(None)

    async def _handle(self, raw: str) -> bool:
        """Returns False when the call is over."""
        ev = self.provider.parse_frame(raw)
        if ev is None:
            return True
        if ev.kind == "closed":
            return False
        if ev.kind == "start":
            self.call_ref, self.stream_id = ev.call_ref or self.call_ref, ev.stream_id
            if self.keypad:
                await self._run_outs(await asyncio.to_thread(self.session.on_start))
            else:
                await self._ai_open(handed_off=False)
        elif ev.kind == "media":
            if not self.keypad:  # keypad mode: dropped untouched
                await self.on_media(ev.audio_b64 or "")
        elif ev.kind == "dtmf" and self.keypad and ev.digit:
            await self._barge_in()
            await self._run_outs(await asyncio.to_thread(self.session.on_digit, ev.digit))
        return not self.closing

    async def run(self) -> None:
        queue: asyncio.Queue = asyncio.Queue()
        pump = asyncio.create_task(self._pump(queue))
        loop = asyncio.get_running_loop()
        started = loop.time()
        limit = getattr(getattr(self.ctx, "settings", None), "call_max_seconds", None)  # budget guard
        try:
            while True:
                if limit and loop.time() - started > limit:
                    log.warning("call hit the %s s limit; hanging up", limit)
                    await self._hangup()
                    break
                try:
                    raw = await asyncio.wait_for(queue.get(), timeout=IDLE_S)
                except TimeoutError:
                    if self.keypad:  # the machine decides whether a silence timeout has passed
                        await self._tick()
                        if self.closing:
                            break
                    continue
                if raw is None or not await self._handle(raw):
                    break
        finally:
            pump.cancel()
            if self.session is not None and self.keypad:
                await asyncio.to_thread(self.session.on_hangup)
            if self.call_id:
                await asyncio.to_thread(agent_calls.hang_up, self.ctx, self.call_id)
