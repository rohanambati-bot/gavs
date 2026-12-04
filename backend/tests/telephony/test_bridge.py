import base64
import json
from types import SimpleNamespace

import pytest
from fastapi import WebSocketDisconnect

from app.agent import calls as agent_calls
from app.agent.audio import pcm16_to_ulaw, wav_wrap
from app.helpline.ports import HandOff, Hangup, Say
from app.integrations.sarvam import Transcript
from app.telephony import bridge as bridge_mod
from app.telephony.base import NotSupported
from app.telephony.bridge import Bridge
from app.telephony.browser import BrowserProvider
from tests.telephony.conftest import fx

pytestmark = pytest.mark.usefixtures("fast_idle")


@pytest.fixture
def fast_idle(monkeypatch):
    monkeypatch.setattr(bridge_mod, "IDLE_S", 0.02)


class WS:
    def __init__(self, msgs, linger=0.0):
        self.msgs, self.sent, self.linger = [m if isinstance(m, str) else json.dumps(m) for m in msgs], [], linger

    async def receive_text(self):
        import asyncio

        if self.msgs:
            return self.msgs.pop(0)
        await asyncio.sleep(self.linger)
        raise WebSocketDisconnect()

    async def send_text(self, t):
        self.sent.append(json.loads(t))


class Prov(BrowserProvider):
    """A phone-network provider: media-stream frames, REST hangup and speak recorded instead of sent, no captions,
    and the agent talks on the line itself (no hand-over to the browser's call screen)."""

    name = "phone"
    chunk = 480
    http_handoff = False
    caption_frame = None

    def __init__(self, speak_fails=False):
        self.hung, self.spoken, self.speak_fails = [], [], speak_fails

    def hangup(self, ctx, ref):
        self.hung.append(ref)

    def speak_text(self, ctx, ref, text, lang):
        if self.speak_fails:
            raise NotSupported("x")
        self.spoken.append((ref, text, lang))


class Session:
    mode = "keypad"
    lang = "hi"

    def __init__(self, on_start=(), digits=None, idle=()):
        self.start, self.digits, self.idle, self.got, self.hung_up = list(on_start), digits or {}, list(idle), [], False

    def on_start(self):
        return self.start

    def on_digit(self, d):
        self.got.append(d)
        return self.digits.get(d, [])

    def on_idle(self):
        out, self.idle = self.idle, []
        return out

    def on_hangup(self):
        self.hung_up = True

    def prompt_done(self):
        import time

        self.done_at = [*getattr(self, "done_at", []), time.monotonic()]


def dtmf(d):
    return {"event": "dtmf", "dtmf": {"digit": d}}


def ctx_with_speech(**kw):
    wav = wav_wrap(bytes(1600), 8000)
    return SimpleNamespace(sarvam=SimpleNamespace(
        synthesize=lambda text, language, sample_rate: wav,
        transcribe=lambda a, c, language: Transcript(text="namaste", language="hi")), **kw)


def loud(n, on=True):
    pcm = (b"\x40\x1f\xc0\xe0" * 80) if on else bytes(320)
    p = base64.b64encode(pcm16_to_ulaw(pcm)).decode()
    return [{"event": "media", "streamId": "s", "media": {"payload": p}}] * n


async def test_ai_mode_over_a_phone_line_includes_stream_id(monkeypatch):
    log = []
    monkeypatch.setattr(agent_calls, "_load", lambda c, i: {})
    monkeypatch.setattr(agent_calls, "_facts", lambda c, call: SimpleNamespace(lang="hi"))
    monkeypatch.setattr(agent_calls, "answer", lambda c, i: SimpleNamespace(lines=["hello"], end=None))
    monkeypatch.setattr(agent_calls, "say", lambda c, i, t: (log.append(t), SimpleNamespace(lines=["ok"], end=None))[1])
    monkeypatch.setattr(agent_calls, "hang_up", lambda c, i: log.append(("hang_up", i)))
    ws = WS([fx("start.json"), *loud(20), *loud(40, on=False), dtmf("5")])
    await Bridge(ctx_with_speech(), ws, Prov(), call_id="call_1").run()  # the closing socket ends the call
    assert log == ["namaste", ("hang_up", "call_1")]
    plays = [f for f in ws.sent if f["event"] == "playAudio"]
    assert len(plays) == 4 and all(f["streamId"] == "stream-abc-123" for f in plays)
    assert [f["event"] for f in ws.sent].count("clearAudio") == 1  # he spoke while the greeting was still playing


async def test_keypad_mode_never_touches_media(monkeypatch):
    def forbidden(*a, **k):
        raise AssertionError("audio was touched in keypad mode")

    monkeypatch.setattr(bridge_mod, "ulaw_to_pcm16", forbidden)
    monkeypatch.setattr(bridge_mod.EndOfUtterance, "feed", forbidden)
    monkeypatch.setattr(bridge_mod.base64, "b64decode", forbidden)
    ctx = SimpleNamespace(sarvam=SimpleNamespace(transcribe=forbidden, synthesize=forbidden))
    s = Session(on_start=[])
    ws = WS([fx("start.json"), *loud(30), dtmf("1"), *loud(30, on=False), dtmf("#")])
    await Bridge(ctx, ws, Prov(), session=s).run()
    assert s.got == ["1", "#"] and s.hung_up and ws.sent == []


async def test_say_plays_prompt_audio_and_falls_back_to_text():
    seen = []

    def audio(key, vars_, lang):
        seen.append((key, vars_, lang))
        return b"\xff" * 1000 if key == "menu" else None

    prov = Prov()
    s = Session(on_start=[Say("menu", {"n": 1}), Say("only_text", {})])
    ws = WS([fx("start.json")])
    await Bridge(SimpleNamespace(), ws, prov, session=s, prompt_audio=audio,
                 prompt_text=lambda k, v, lang: f"text:{k}").run()
    assert seen[0] == ("menu", {"n": 1}, "hi")
    assert [len(base64.b64decode(f["media"]["payload"])) for f in ws.sent] == [480, 480, 40]  # 60 ms frames
    assert prov.spoken == [(  "7a1c0e9e-1111-4222-8333-444455556666", "text:only_text", "hi")]
    assert prov.hung == []


async def test_say_with_no_audio_and_no_text_fallback_hangs_up_politely():
    for prov in (Prov(speak_fails=True), Prov()):
        s = Session(on_start=[Say("menu"), Say("never_reached")])
        text = (lambda k, v, lang: "t") if prov.speak_fails else (lambda k, v, lang: None)
        await Bridge(SimpleNamespace(), WS([fx("start.json")], linger=0.1), prov, session=s,
                     prompt_audio=lambda k, v, lang: None, prompt_text=text).run()
        assert prov.hung == ["7a1c0e9e-1111-4222-8333-444455556666"] and s.hung_up


async def test_hangup_out_ends_call_and_idle_is_polled():
    prov = Prov()
    s = Session(on_start=[], idle=[Hangup("timeout")])
    ws = WS([fx("start.json")], linger=2)
    await Bridge(SimpleNamespace(), ws, prov, session=s).run()  # returns without the socket closing
    assert prov.hung == ["7a1c0e9e-1111-4222-8333-444455556666"] and s.hung_up


async def test_handoff_switches_to_ai_on_that_call(monkeypatch):
    log = []
    row = {"transcript": [{"role": "agent", "text": "Namaste"}, {"role": "karigar", "text": "x"}]}
    monkeypatch.setattr(agent_calls, "_load", lambda c, i: row)
    monkeypatch.setattr(agent_calls, "_facts", lambda c, call: SimpleNamespace(lang="hi"))
    monkeypatch.setattr(agent_calls, "say", lambda c, i, t: (log.append((i, t)), SimpleNamespace(lines=["ok"], end=None))[1])
    monkeypatch.setattr(agent_calls, "hang_up", lambda c, i: log.append(("hang_up", i)))
    s = Session(digits={"9": [HandOff("call_77")]})
    ws = WS([fx("start.json"), dtmf("9"), dtmf("4"), *loud(20), *loud(40, on=False)])
    await Bridge(ctx_with_speech(), ws, Prov(), session=s).run()
    assert s.got == ["9"]  # digits are ignored after hand-off
    assert log == [("call_77", "namaste"), ("hang_up", "call_77")]
    assert len([f for f in ws.sent if f["event"] == "playAudio"]) == 4 and not s.hung_up  # opening + reply


async def test_silence_timer_starts_only_after_the_prompt_has_played():
    import time

    t0 = time.monotonic()
    s = Session(on_start=[Say("menu")])
    idles = []
    orig = s.on_idle
    s.on_idle = lambda: (idles.append(time.monotonic()), orig())[1]
    ws = WS([fx("start.json")], linger=1.0)
    await Bridge(SimpleNamespace(), ws, Prov(), session=s, prompt_audio=lambda k, v, lang: b"\xff" * 4800).run()
    assert s.done_at and s.done_at[0] - t0 >= 0.55  # a 0.6 s prompt: the timer starts when it ends
    assert idles and min(idles) >= s.done_at[0]  # and no idle nudge ever arrives while it plays


async def test_goodbye_is_heard_before_the_call_is_hung_up():
    import time

    hung = []

    class P(Prov):
        def hangup(self, ctx, ref):
            hung.append(time.monotonic())

    t0 = time.monotonic()
    s = Session(on_start=[Say("goodbye"), Hangup("idle")])
    await Bridge(SimpleNamespace(), WS([fx("start.json")]), P(), session=s,
                 prompt_audio=lambda k, v, lang: b"\xff" * 4000).run()  # 0.5 s of audio
    assert hung and hung[0] - t0 >= 0.45


async def test_a_key_press_cuts_off_the_prompt_still_playing():
    s = Session(on_start=[Say("menu")])
    ws = WS([fx("start.json"), dtmf("1")])
    await Bridge(SimpleNamespace(), ws, Prov(), session=s, prompt_audio=lambda k, v, lang: b"\xff" * 80000).run()
    assert s.got == ["1"]
    assert {"event": "clearAudio", "streamId": "stream-abc-123"} in ws.sent


async def test_a_call_is_hung_up_when_it_hits_the_time_limit():
    hung = []

    class P(Prov):
        def hangup(self, ctx, ref):
            hung.append(ref)

    ctx = SimpleNamespace(settings=SimpleNamespace(call_max_seconds=0.15))
    s = Session()
    await Bridge(ctx, WS([fx("start.json")], linger=3.0), P(), session=s).run()  # the caller would stay for 3 s
    assert hung == [json.loads(fx("start.json"))["start"]["callId"]] and s.hung_up


# ---------------------------------------------------------- the language menu of an outbound agent call


class LangBackend:
    def __init__(self, language="hi", chosen=False):
        self.language, self.chosen, self.saved = language, chosen, []

    def karigar_of_call(self, call_id):
        from app.helpline.ports import KarigarInfo

        return KarigarInfo("kid", self.language, "Ramesh", shop_language="en", language_chosen=self.chosen)

    def names(self, kid, lang):
        return "Ramesh", f"Shop-{lang}"

    def set_language(self, kid, lang):
        self.saved.append(lang)


def outbound(monkeypatch, lb, heard="namaste", end=None):
    """An outbound call on a phone line with the language menu wired in; returns the lists it records."""
    from datetime import UTC, datetime

    played, spoken, hung = [], [], []
    monkeypatch.setattr(agent_calls, "_load", lambda c, i: {})
    monkeypatch.setattr(agent_calls, "_facts",
                        lambda c, call: SimpleNamespace(lang=lb.saved[-1] if lb.saved else lb.language))
    monkeypatch.setattr(agent_calls, "answer", lambda c, i: SimpleNamespace(lines=["agent opening"], end=end))
    monkeypatch.setattr(agent_calls, "say", lambda c, i, t: SimpleNamespace(lines=["agent reply"], end=None))
    monkeypatch.setattr(agent_calls, "hang_up", lambda c, i: None)
    ctx = ctx_with_speech(clock=SimpleNamespace(local_now=lambda: datetime.now(UTC)), settings=SimpleNamespace())
    seen = []
    ctx.sarvam.synthesize = lambda text, language, sample_rate: (spoken.append((language, text)), wav_wrap(bytes(1600), 8000))[1]
    ctx.sarvam.transcribe = lambda a, c, language: (seen.append(language), Transcript(text=heard, language=None))[1]

    class P(Prov):
        def hangup(self, c, ref):
            hung.append(ref)

    def audio(key, vars_, lang):
        played.append((key, lang, vars_.get("shop")))
        return b"\xff" * 160

    return ctx, P(), audio, played, spoken, hung, seen


async def test_the_agent_hangs_up_once_its_goodbye_has_played(monkeypatch):
    import time

    lb = LangBackend(chosen=True)
    ctx, prov, audio, _, _, hung, _ = outbound(monkeypatch, lb, end=("on_track", "ok"))
    t0 = time.monotonic()
    await Bridge(ctx, WS([fx("start.json")], linger=2.0), prov, call_id="call_1", prompt_audio=audio,
                 lang_backend=lb).run()
    assert hung == [json.loads(fx("start.json"))["start"]["callId"]] and time.monotonic() - t0 < 1.5  # not left open


async def test_plivo_calls_are_left_open_after_the_outcome_as_before(monkeypatch):
    from app.telephony.plivo import PlivoProvider

    lb = LangBackend(chosen=True)
    ctx, _, _, _, _, hung, _ = outbound(monkeypatch, lb, end=("on_track", "ok"))
    ws = WS([json.dumps({"event": "start"})], linger=0.2)
    bridge = Bridge(ctx, ws, PlivoProvider(), call_id="call_1")
    await bridge.run()
    assert hung == []  # the provider is Plivo: no auto hang-up


async def test_keypad_call_listens_only_while_the_language_menu_is_open(monkeypatch):
    heard = []

    class S(Session):
        wants_speech = True

        def on_speech(self, text):
            heard.append(text)
            S.wants_speech = False  # he picked: from now on nothing is listened to
            return []

    ctx = ctx_with_speech()
    ctx.sarvam.transcribe = lambda a, c, language: (heard.append(("lang", language)), Transcript(text="Telugu", language=None))[1]
    s = S()
    await Bridge(ctx, WS([fx("start.json"), *loud(20), *loud(40, on=False), *loud(20), *loud(40, on=False)]), Prov(),
                 session=s).run()
    assert heard == [("lang", None), "Telugu"]  # one utterance listened to, language not fixed; the second was dropped


class SlowWS(WS):
    """A provider that sends a media frame every few milliseconds, so the line is never quiet for a whole second."""

    async def receive_text(self):
        import asyncio

        await asyncio.sleep(0.004)
        return await super().receive_text()


async def test_the_silence_and_pause_timers_run_even_when_media_frames_never_stop():
    """Found while building the PIN rules: waiting for a quiet second meant the timers never ran on a live call."""
    s = Session()
    s.ticks = 0
    s.on_idle = lambda: setattr(s, "ticks", s.ticks + 1) or []
    ws = SlowWS([fx("start.json"), *loud(60, on=False)], linger=0.0)
    await Bridge(ctx_with_speech(), ws, Prov(), session=s, prompt_audio=lambda k, v, lang: b"\xff" * 160).run()
    assert s.ticks >= 3  # 60 frames x 4 ms = 0.25 s of continuous media, ticks every 0.02 s
