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
from app.agent.script import line as script_line
from app.agent.trace import append as append_trace
from app.agent.trace import make_step
from app.db import write_begin
from app.helpline.language import LanguagePicker
from app.helpline.ports import HandOff, Hangup, Say, Verified
from app.integrations.sarvam import SpeechUnavailable

log = logging.getLogger(__name__)

FILLER_AFTER_S = 1.2
FILLER = {"en": "One moment.", "hi": "एक सेकंड।", "te": "ఒక్క నిమిషం.", "kn": "ಒಂದು ನಿಮಿಷ."}
IDLE_S = 1.0  # how often a keypad call is nudged with on_idle
AI_IDLE_S = 10.0  # the karigar says nothing for this long during the agent conversation: ask, then end
MAX_GOODBYE_S = 20.0  # longest we wait for a last prompt to finish before hanging up

# (key, vars, lang) -> mu-law 8 kHz bytes, or None when the audio is unavailable
PromptAudio = Callable[[str, dict, str], bytes | None]
# (key, vars, lang) -> the sentence as text, for the provider's own text-to-speech fallback
PromptText = Callable[[str, dict, str], str | None]

# the call trace names phases, not the session's internal states
PHASE_OF = {"lang": "language", "identity": "identity", "setup_code": "pin", "new_pin": "pin", "repeat_pin": "pin",
            "enter_pin": "pin", "menu": "menu", "pick": "menu", "readback": "menu", "ai": "agent"}


class Bridge:
    def __init__(self, ctx, ws: WebSocket, provider, *, call_id: str | None = None, session=None,
                 prompt_audio: PromptAudio | None = None, prompt_text: PromptText | None = None, lang_backend=None,
                 expected_call_ref: str | None = None):
        self.ctx, self.ws, self.provider = ctx, ws, provider
        self.expected_call_ref = expected_call_ref
        self.started_frame = False
        self.last_digit_sequence = -1
        # lang_backend (outbound agent calls only): who is called, saving his language, names in his script
        self.lang_backend = lang_backend
        self.picker: LanguagePicker | None = None  # the language menu of an outbound call, while it is open
        self.ai_last: float | None = None  # when the agent last finished speaking and he has not answered yet
        self.ai_idle_n = 0
        self.switching = False  # the menu was opened mid-call (key 9), so the open question is asked again
        self.call_id = call_id  # the calls row; None until the keypad caller is handed to the AI
        self.session, self.prompt_audio, self.prompt_text = session, prompt_audio, prompt_text
        self.keypad = session is not None
        self.vad = EndOfUtterance()
        self.vad_used = False
        self.lang = "hi"
        self.busy = False
        self.done = False
        self.closing = False
        self.call_ref: str | None = None
        self.stream_id: str | None = None
        self.play_until = 0.0  # loop time when the audio queued so far has finished playing (8000 bytes = 1 s)
        self.fresh_prompt = False  # a prompt was queued; the silence timer starts when it has played
        self._steps: list[dict] = []  # the call trace, written to the call row once there is one
        self._phase: str | None = None
        self.handed_to_http = False  # the browser's call screen continues this call: do not hang it up here

    # ------------------------------------------------------------------ call trace (never a digit)

    def _t(self, kind: str, **data) -> None:
        stamp = getattr(getattr(self.ctx, "clock", None), "now_iso", None)  # test doubles have no clock
        step = make_step(stamp() if stamp else "", kind, **data)
        if step:
            self._steps.append(step)

    def _phase_now(self, phase: str | None) -> None:
        if phase and phase != self._phase:
            self._phase = phase
            self._t("phase", phase=phase)

    def _sync_session(self) -> None:
        """Move what the keypad session noted (PIN results only) into the trace, then note a new phase."""
        sess = self.session
        if sess is None:
            return
        for kind, data in getattr(sess, "notes", []):
            self._t(kind, **data)
        if getattr(sess, "notes", None):
            sess.notes.clear()
        self._phase_now(PHASE_OF.get(getattr(sess, "state", "")))

    def _flush(self) -> None:
        """Store the pending steps on the call row (inbound keypad calls have none until key 9 hands over)."""
        if not (self._steps and self.call_id and hasattr(self.ctx, "engine")):
            return
        steps, self._steps = self._steps, []

        def write() -> None:
            with write_begin(self.ctx.engine) as conn:
                append_trace(conn, self.call_id, steps)

        try:
            write()
        except Exception as exc:  # a trace that cannot be saved must never end the call
            log.warning("call trace not saved: %s", exc.__class__.__name__)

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
                self._t("prompt", key="agent_line", lang=self.lang, source="unavailable")
                continue
            self._t("prompt", key="agent_line", lang=self.lang, source="live_sarvam")
            await self._send_ulaw(pcm16_to_ulaw(pcm))

    # ---------------------------------------------------------------- AI mode

    async def _ai_open(self, *, handed_off: bool, verified: bool = False) -> None:
        call = await asyncio.to_thread(agent_calls._load, self.ctx, self.call_id)
        self._phase_now("agent")
        self.lang = agent_calls._facts(self.ctx, call).lang
        if handed_off:  # the opening line was written when the call row was created
            lines = [t["text"] for t in call["transcript"] or [] if t["role"] == "agent"]
            self.done = call.get("status") == "completed"
        else:  # verified: the PIN was right, so the agent may now speak the job details
            fn = agent_calls.open_verified if verified else agent_calls.answer
            reply = await asyncio.to_thread(fn, self.ctx, self.call_id)
            lines, self.done = reply.lines, reply.end is not None
        await self.speak(lines)
        await self._end_if_done()

    async def _end_if_done(self) -> None:
        """After the final outcome the agent has said its goodbye: hang up once it has played (no open line,
        no billing for silence). Plivo calls are left as they were."""
        if self.done and getattr(self.provider, "name", "") != "plivo":
            await self._hangup()

    async def on_media(self, payload_b64: str) -> None:
        if self.busy or self.done:
            return
        utterance = self.vad.feed(ulaw_to_pcm16(base64.b64decode(payload_b64)))
        if utterance is None:
            return
        self.busy = True
        try:
            wav = wav_wrap(utterance, 8000)
            try:  # while the language menu is open the language is not known yet: let Sarvam detect it
                heard = await asyncio.to_thread(self.ctx.sarvam.transcribe, wav, "audio/wav",
                                                language=None if self.picker else self.lang)
            except SpeechUnavailable:
                heard = None
            if not heard or not heard.text:
                if self.call_id and self.expected_call_ref and not self.picker:
                    reply = await asyncio.to_thread(agent_calls.demo_unclear_audio, self.ctx, self.call_id)
                    if reply:
                        await self.speak(reply.lines)
                return
            if self.picker:
                await self._ai_picked(self.picker.on_speech(heard.text))
                return
            await self._barge_in()  # he spoke: whatever was still playing is cut off
            self.ai_last, self.ai_idle_n = None, 0
            turn = asyncio.ensure_future(asyncio.to_thread(agent_calls.say, self.ctx, self.call_id, heard.text))
            done, _ = await asyncio.wait({turn}, timeout=FILLER_AFTER_S)
            if not done and self.expected_call_ref:  # carrier calls: no dead air while the brain thinks
                await self.speak([FILLER.get(self.lang, FILLER["en"])])
            reply = await turn
            # he asked for another language: speak and listen in it from this reply on
            self.lang = getattr(reply, "lang", None) or self.lang
            await self.speak(reply.lines)
            self.done = reply.end is not None
            await self._end_if_done()
        finally:
            self.busy = False
            self.vad.reset()

    # ------------------------------------------------------- language menu (outbound agent calls)

    async def _ai_start(self) -> None:
        """A call with no keypad session (Plivo, or the old HTTP path): the agent opens straight away."""
        await self._ai_open(handed_off=False)

    async def _ai_picked(self, done: bool) -> None:
        if not done or self.picker is None or self.picker.chosen is None:
            return
        lang, timed_out, switching = self.picker.chosen, self.picker.timed_out, self.switching
        self.picker, self.switching, self.fresh_prompt = None, False, False
        if self.lang_backend:
            who = await asyncio.to_thread(self.lang_backend.karigar_of_call, self.call_id)
            if not timed_out and who:
                await asyncio.to_thread(self.lang_backend.set_language, who.id, lang)
        elif self.call_id:  # practice call: only this call changes language, the worker's profile does not
            await asyncio.to_thread(agent_calls.set_call_language, self.ctx, self.call_id, lang)
        self.lang = lang
        if switching:  # the open question is asked again in the new language
            await self.speak([script_line(lang, "lang_changed")])
        else:
            await self._ai_open(handed_off=False)

    async def _ai_digit(self, digit: str) -> None:
        self.ai_last, self.ai_idle_n = None, 0
        if self.picker:
            await self._barge_in()
            await self._ai_picked(self.picker.on_digit(digit))
        elif self.expected_call_ref and self.call_id and digit in ("1", "2") and not self.done:
            reply = await asyncio.to_thread(agent_calls.demo_keypad_reply, self.ctx, self.call_id, digit)
            if reply:
                await self._barge_in()
                await self.speak(reply.lines)
                self.done = reply.end is not None
                await self._end_if_done()
        elif digit == "9" and (self.lang_backend or self.expected_call_ref) and self.call_id and not self.done:
            await self._barge_in()
            self.picker, self.switching = LanguagePicker(self.ctx.clock.local_now, default=self.lang), True
            await self._run_outs(self.picker.reopen())

    async def _listen_for_language(self, payload_b64: str) -> None:
        """Keypad call, language menu open: listen for a spoken language name. Once he moves on to the
        identity question and the PIN, media is dropped again (the `else` branch above)."""
        if self.busy:
            return
        self.vad_used = True
        utterance = self.vad.feed(ulaw_to_pcm16(base64.b64decode(payload_b64)))
        if utterance is None:
            return
        self.busy = True
        try:
            try:
                heard = await asyncio.to_thread(self.ctx.sarvam.transcribe, wav_wrap(utterance, 8000), "audio/wav",
                                                language=None)
            except SpeechUnavailable:
                return
            if heard.text:
                await self._barge_in()
                await self._run_outs(await asyncio.to_thread(self.session.on_speech, heard.text))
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
        lang = out.lang or getattr(self.session, "lang", None) or self.lang
        audio = await asyncio.to_thread(self.prompt_audio, out.key, out.vars, lang) if self.prompt_audio else None
        text = await asyncio.to_thread(self.prompt_text, out.key, out.vars, lang) if self.prompt_text else None
        caption = getattr(self.provider, "caption_frame", None)  # only the browser phone shows captions
        if caption:
            await self.ws.send_text(caption(out.key, text or "", bool(audio)))
        if audio:
            self._t("prompt", key=out.key, lang=lang, source=getattr(audio, "source", "provided"))
            await self._send_ulaw(audio)
            return
        if caption:
            self._t("prompt", key=out.key, lang=lang, source="browser_tts")
            return  # the page speaks the caption itself
        try:
            if not text or not self.call_ref:
                raise RuntimeError("no text fallback")
            await asyncio.to_thread(self.provider.speak_text, self.ctx, self.call_ref, text, lang)
            self._t("prompt", key=out.key, lang=lang, source="fallback_text")
        except Exception as exc:
            self._t("prompt", key=out.key, lang=lang, source="unavailable")
            log.warning("prompt %s could not be played (%s); hanging up", out.key, exc.__class__.__name__)
            await self._hangup()

    async def _run_outs(self, outs: list) -> None:
        self._sync_session()
        for out in outs:
            if self.closing:
                return
            if isinstance(out, Say):
                await self._say(out)
            elif isinstance(out, Hangup):
                self._phase_now("goodbye")
                self._t("hangup", reason=out.reason)
                await self._hangup()
            elif isinstance(out, HandOff):
                self.keypad, self.call_id = False, out.call_id
                if getattr(self.provider, "http_handoff", False):
                    await self._to_call_screen(handed_off=True)
                    return
                await self._ai_open(handed_off=True)
            elif isinstance(out, Verified):
                self.keypad = False
                if getattr(self.provider, "http_handoff", False):
                    await self._to_call_screen(handed_off=False)
                    return
                await self._ai_open(handed_off=False, verified=True)

    async def _to_call_screen(self, *, handed_off: bool) -> None:
        """Browser phone: the keypad part is done, so the page's call screen continues this call over HTTP with the
        browser's own speech recognition (no audio stream or Sarvam key needed). The call stays open."""
        from app.agent.calls import call_token

        self._phase_now("agent")
        if handed_off:  # key 9 on the helpline: the opening line was written when the call row was created
            call = await asyncio.to_thread(agent_calls._load, self.ctx, self.call_id)
            lines, ended, outcome = [t["text"] for t in call["transcript"] or [] if t["role"] == "agent"], False, None
        else:  # the PIN was right: from here the agent may speak the job details
            reply = await asyncio.to_thread(agent_calls.open_verified, self.ctx, self.call_id)
            call = await asyncio.to_thread(agent_calls._load, self.ctx, self.call_id)
            lines, ended, outcome = reply.lines, reply.end is not None, (reply.end or (None, None))[0]
        lang = agent_calls._facts(self.ctx, call).lang
        speech = bool(getattr(getattr(self.ctx, "sarvam", None), "enabled", False))
        await self.ws.send_text(self.provider.ai_frame(
            call_id=self.call_id, token=call_token(self.ctx, self.call_id), lines=lines, lang=lang, ended=ended,
            outcome=outcome, purpose=call["purpose"], speech=speech))
        self.handed_to_http, self.closing = True, True

    async def _barge_in(self) -> None:
        """A key press cuts off the prompt still playing, so answers never talk over each other."""
        loop = asyncio.get_running_loop()
        if self.play_until > loop.time():
            frame = self.provider.clear_frame(stream_id=self.stream_id)
            if frame:
                await self.ws.send_text(frame)
        self.play_until, self.fresh_prompt = 0.0, False

    async def _ai_idle(self) -> None:
        """Dead air during the agent conversation: after 10 s ask "are you still there?", after 10 more say goodbye
        and hang up, so a silent line is not billed until the time limit. Reset as soon as he speaks or presses."""
        loop = asyncio.get_running_loop()
        if self.fresh_prompt:  # the agent just spoke: the silence is measured from when its speech has ended
            self.fresh_prompt, self.ai_last = False, loop.time()
            return
        if self.done or self.ai_last is None or loop.time() - self.ai_last < AI_IDLE_S:
            return
        self.ai_last, self.ai_idle_n = loop.time(), self.ai_idle_n + 1
        if self.ai_idle_n == 1:
            await self._say(Say("still_there", lang=self.lang))
            return
        await self._say(Say("goodbye", lang=self.lang))
        self.done = True
        await self._hangup()

    async def _tick(self) -> None:
        """About once a second: the silence timer only runs once the last prompt has finished playing."""
        if asyncio.get_running_loop().time() < self.play_until:
            return
        if not self.keypad and not self.picker:
            await self._ai_idle()
            return
        if self.picker:  # the outbound language menu: 8 s, repeat once, then his saved language
            if self.fresh_prompt:
                self.fresh_prompt = False
                self.picker.prompt_done()
                return
            outs = self.picker.on_idle()
            if outs:
                await self._run_outs(outs)
            else:
                await self._ai_picked(self.picker.chosen is not None)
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
                raw = await self.ws.receive_text()
                if self.expected_call_ref:
                    event = self.provider.parse_frame(raw)
                    if event and event.kind == "media" and (self.keypad or not self.started_frame or queue.full()):
                        continue
                await queue.put(raw)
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
            if self.expected_call_ref and ev.call_ref != self.expected_call_ref:
                return False
            if self.started_frame and self.expected_call_ref:
                return True
            self.started_frame = True
            self.call_ref, self.stream_id = ev.call_ref or self.call_ref, ev.stream_id
            if self.keypad:
                if self.call_id:  # our own outbound call: he answered, the PIN check starts
                    await asyncio.to_thread(agent_calls.mark_answered, self.ctx, self.call_id)
                await self._run_outs(await asyncio.to_thread(self.session.on_start))
            else:
                await self._ai_start()
        elif self.expected_call_ref and not self.started_frame:
            return True
        elif ev.kind == "media":
            if not self.keypad:
                await self.on_media(ev.audio_b64 or "")
            elif getattr(self.session, "wants_speech", False):  # only the language menu listens before sign-in
                await self._listen_for_language(ev.audio_b64 or "")
            else:  # keypad mode: dropped untouched
                if self.vad_used:  # drop what the language menu had buffered
                    self.vad.reset()
                    self.vad_used = False
        elif ev.kind == "dtmf" and ev.digit:
            if self.expected_call_ref:
                if ev.stream_id and ev.stream_id != self.stream_id:
                    return True
                if ev.sequence is not None:
                    if ev.sequence <= self.last_digit_sequence:
                        return True
                    self.last_digit_sequence = ev.sequence
            if self.keypad and not getattr(self.session, "accepts_digit", True):
                return True
            if self.keypad:
                await self._barge_in()
                await self._run_outs(await asyncio.to_thread(self.session.on_digit, ev.digit))
            else:
                await self._ai_digit(ev.digit)
        await asyncio.to_thread(self._flush)
        return not self.closing

    def _watch_dead_air(self) -> bool:
        """The agent conversation of a call on a keypad provider (Plivo is left as it was)."""
        return not self.keypad and self.prompt_audio is not None and getattr(self.provider, "name", "") != "plivo"

    async def run(self) -> None:
        queue: asyncio.Queue = asyncio.Queue(maxsize=128 if self.expected_call_ref else 0)
        pump = asyncio.create_task(self._pump(queue))
        loop = asyncio.get_running_loop()
        started = last_tick = loop.time()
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
                    raw = ""  # a quiet second
                if raw is None or (raw and not await self._handle(raw)):
                    break
                # the timers (silence, the 3 s pause that submits a PIN) run on the clock: the provider may send a
                # media frame every 20 ms, so waiting for a quiet second would mean they never run
                if self.expected_call_ref and not self.started_frame and loop.time() - started > 8:
                    break
                if loop.time() - last_tick >= IDLE_S and (self.keypad or self.picker or self._watch_dead_air()):
                    last_tick = loop.time()
                    await self._tick()
                    await asyncio.to_thread(self._flush)
                    if self.closing:
                        break
        finally:
            pump.cancel()
            if self.session is not None and self.keypad:
                await asyncio.to_thread(self.session.on_hangup)
            await asyncio.to_thread(self._flush)
            if self.call_id and not self.handed_to_http:
                await asyncio.to_thread(agent_calls.hang_up, self.ctx, self.call_id)
