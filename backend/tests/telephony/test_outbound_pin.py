"""A call WE place: language menu, "is this <name>?", then his keypad PIN, and only then any job detail.
The same PIN logic, attempt counter and lockout as the inbound helpline."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.agent import calls as agent_calls
from app.helpline.machine import HelplineSession
from app.helpline.ports import KarigarInfo
from app.helpline.prompts import render
from app.integrations.sarvam import Transcript
from app.telephony.bridge import Bridge
from tests.helpline.conftest import PIN, FakeBackend
from tests.telephony.conftest import fx
from tests.telephony.test_bridge import WS, Prov, dtmf, loud

PRE_PIN_PROMPTS = {"lang_greet", "lang_option", "lang_hint", "confirm_identity", "enter_pin", "wrong_pin", "locked",
                   "pin_not_set", "wrong_person", "goodbye"}  # none of these says anything about a job
JOB_WORDS = ("62.4", "హారం", "Necklace", "haar", "3 డిసెంబర్", "due tomorrow", "grams")


class Run:
    """One outbound call through the real session and the real bridge; records, in order, everything said."""

    def __init__(self, monkeypatch, *, backend=None, karigar=None, ws_msgs=(), linger=0.3, heard="x"):
        self.log: list[tuple] = []  # ("prompt", key, rendered text) | ("agent", text) | events
        self.hung: list[str] = []
        self.backend = backend or FakeBackend(karigar=karigar or KarigarInfo("k1", "hi", "Ramesh", language_chosen=True))
        clock = lambda: datetime.now(UTC)  # noqa: E731
        self.session = HelplineSession(self.backend, from_phone="", call_ref="call_1", now=clock, outbound=True,
                                       karigar=self.backend.karigar)
        run = self

        def open_verified(ctx, call_id):
            run.log.append(("verified",))
            return SimpleNamespace(lines=["Necklace, 62.4 grams, due tomorrow, 3 Dec."], end=None)

        monkeypatch.setattr(agent_calls, "mark_answered", lambda c, i: self.log.append(("answered",)))
        monkeypatch.setattr(agent_calls, "open_verified", open_verified)
        monkeypatch.setattr(agent_calls, "answer", lambda c, i: (_ for _ in ()).throw(AssertionError("answer ran")))
        monkeypatch.setattr(agent_calls, "_load", lambda c, i: {})
        monkeypatch.setattr(agent_calls, "_facts", lambda c, call: SimpleNamespace(lang=self.backend.saved_language
                            if hasattr(self.backend, "saved_language") else "hi"))
        monkeypatch.setattr(agent_calls, "hang_up", lambda c, i: None)
        from tests.telephony.test_bridge import ctx_with_speech

        self.ctx = ctx_with_speech(clock=SimpleNamespace(local_now=clock), settings=SimpleNamespace())
        self.ctx.sarvam.synthesize = lambda text, language, sample_rate: (
            self.log.append(("agent", text)), __import__("app.agent.audio", fromlist=["wav_wrap"]).wav_wrap(bytes(1600), 8000))[1]
        self.ctx.sarvam.transcribe = lambda a, c, language: Transcript(text=heard, language=None)

        class P(Prov):
            def hangup(s, c, ref):
                run.hung.append(ref)

        def audio(key, vars_, lang):
            self.log.append(("prompt", key, render(key, {**vars_}, lang) if key != "lang_greet" else ""))
            return b"\xff" * 160

        self.ws = WS([fx("start.json"), *ws_msgs], linger=linger)
        self.bridge = Bridge(self.ctx, self.ws, P(), call_id="call_1", session=self.session, prompt_audio=audio,
                             lang_backend=None)

    async def go(self):
        await self.bridge.run()
        return self

    def before_verified(self):
        i = next((n for n, e in enumerate(self.log) if e[0] == "verified"), len(self.log))
        return self.log[:i]


def pin_keys(pin=PIN):
    return [dtmf(d) for d in pin]


async def test_the_whole_order_menu_name_pin_then_details(monkeypatch):
    r = await Run(monkeypatch, karigar=KarigarInfo("k1", "hi", "Ramesh"),
                  ws_msgs=[dtmf("3"), dtmf("1"), *pin_keys()]).go()
    kinds = [e[0] for e in r.log]
    assert kinds[0] == "answered"  # he picked up; nothing yet about his jobs
    prompts = [e[1] for e in r.log if e[0] == "prompt"]
    assert prompts[:5] == ["lang_greet", "lang_option", "lang_option", "lang_option", "lang_option"]
    assert prompts.index("confirm_identity") < prompts.index("enter_pin")
    assert kinds.index("verified") > max(i for i, e in enumerate(r.log) if e[0] == "prompt")
    assert r.log[-1][0] == "agent" and "62.4" in r.log[-1][1]  # details come only after the verified step


async def test_no_job_detail_is_spoken_before_the_pin_is_right(monkeypatch):
    """The test that fails if anything about a job (item, weight, date, dues) is said before PIN success."""
    for keys in ([dtmf("1"), *pin_keys("1111"), *pin_keys("2222"), *pin_keys("3333")],  # wrong PIN three times
                 [dtmf("2")],  # "no, that is not me"
                 [dtmf("1")]):  # right person but never types a PIN
        r = await Run(monkeypatch, ws_msgs=keys, linger=0.2).go()
        said = " ".join(str(part) for e in r.log for part in e[1:])
        assert not any(w in said for w in JOB_WORDS), said
        assert ("verified",) not in r.log
        assert {e[1] for e in r.log if e[0] == "prompt"} <= PRE_PIN_PROMPTS


async def test_three_wrong_pins_lock_the_line_and_hang_up_without_speaking_of_jobs(monkeypatch):
    r = await Run(monkeypatch, ws_msgs=[dtmf("1"), *pin_keys("1111"), *pin_keys("2222"), *pin_keys("3333")]).go()
    prompts = [e[1] for e in r.log if e[0] == "prompt"]
    assert prompts.count("wrong_pin") == 2 and prompts[-1] == "locked"
    assert r.hung and ("verified",) not in r.log


async def test_a_karigar_with_no_pin_hears_the_shop_will_help_the_owner_is_asked_and_the_call_ends(monkeypatch):
    r = await Run(monkeypatch, backend=FakeBackend(state="unset"), ws_msgs=[dtmf("1")]).go()
    prompts = [e[1] for e in r.log if e[0] == "prompt"]
    assert prompts[-1] == "pin_not_set" and ("callback",) in r.backend.calls  # the owner is told
    assert r.hung and ("verified",) not in r.log
    assert not any(c[0] == "set_pin" for c in r.backend.calls)  # no setup flow on a call we placed


@pytest.mark.parametrize("lang,text", [
    ("en", "Your PIN is not set yet. The shop will help you. Thank you, goodbye."),
    ("hi", "आपका पिन अभी सेट नहीं है। दुकान वाले आपकी मदद करेंगे। धन्यवाद, नमस्ते।"),
    ("te", "మీ పిన్ ఇంకా సెట్ కాలేదు. దుకాణం వారు మీకు సహాయం చేస్తారు. ధన్యవాదాలు, నమస్కారం."),
    ("kn", "ನಿಮ್ಮ ಪಿನ್ ಇನ್ನೂ ಸೆಟ್ ಆಗಿಲ್ಲ. ಅಂಗಡಿಯವರು ನಿಮಗೆ ಸಹಾಯ ಮಾಡುತ್ತಾರೆ. ಧನ್ಯವಾದಗಳು, ನಮಸ್ಕಾರ."),
])
def test_the_no_pin_message_exists_in_every_language(lang, text):
    assert render("pin_not_set", None, lang) == text


async def test_the_pin_is_never_spoken_or_kept(monkeypatch):
    r = await Run(monkeypatch, ws_msgs=[dtmf("1"), *pin_keys()]).go()
    said = json.dumps(r.log, ensure_ascii=False)
    assert PIN not in said and r.session.state == "ai"
    assert "_buf" in vars(r.session) and r.session._buf == "" and r.session._pin1 == ""


async def test_language_by_speaking_works_on_a_call_we_placed(monkeypatch):
    r = await Run(monkeypatch, karigar=KarigarInfo("k1", "hi", "Ramesh"), heard="Kannada",
                  ws_msgs=[*loud(20), *loud(40, on=False)]).go()
    assert r.backend.saved_language == "kn"
    assert [e[1] for e in r.log if e[0] == "prompt"][-1] == "confirm_identity"  # then the name, not the details


# ---------------------------------------------- the structural guard, on the real database


def test_the_agent_refuses_to_speak_on_a_keypad_call_until_the_pin_step_has_passed(app_ctx, demo_job, ramesh):
    from app.db import write_begin
    from app.services import directory

    ctx = app_ctx
    with write_begin(ctx.engine) as conn:
        directory.set_call_consent(conn, ctx.clock, ramesh, True)
    ctx.settings.telephony_provider = "vobiz"
    cid = agent_calls.place_call(ctx, job_id=demo_job["id"], purpose="due_tomorrow", enforce_hours=False)["call_id"]
    with pytest.raises(agent_calls.CallRefused) as e:
        agent_calls.answer(ctx, cid)
    assert e.value.code == "pin_required"
    with pytest.raises(agent_calls.CallRefused):
        agent_calls.say(ctx, cid, "yes")
    agent_calls.mark_answered(ctx, cid)
    with pytest.raises(agent_calls.CallRefused):  # answered is not verified
        agent_calls.say(ctx, cid, "yes")
    reply = agent_calls.open_verified(ctx, cid)  # only this opens the door
    assert reply.lines and "62.4" in reply.lines[0] and "Am I speaking" not in reply.lines[0]
    assert agent_calls.say(ctx, cid, "yes").lines  # and the conversation goes on


def test_a_browser_demo_call_is_not_pin_gated(app_ctx, demo_job, ramesh):
    from app.db import write_begin
    from app.services import directory

    with write_begin(app_ctx.engine) as conn:
        directory.set_call_consent(conn, app_ctx.clock, ramesh, True)
    cid = agent_calls.place_call(app_ctx, job_id=demo_job["id"], purpose="due_tomorrow", enforce_hours=False)["call_id"]
    assert agent_calls.answer(app_ctx, cid).lines  # the HTTP demo phone has no keypad: unchanged


# ------------------------------------------- mid-call language switch and dead air, after the PIN


async def test_key_9_switches_language_during_the_agent_conversation(monkeypatch):
    from tests.telephony.test_bridge import LangBackend

    lb = LangBackend(language="hi", chosen=True)
    r = Run(monkeypatch, ws_msgs=[dtmf("1"), *pin_keys(), dtmf("9"), dtmf("4")], linger=0.4)
    r.bridge.lang_backend = lb
    await r.go()
    prompts = [e[1] for e in r.log if e[0] == "prompt"]
    assert prompts.count("lang_option") == 4 and lb.saved == ["kn"]  # the menu opened after the 9; he chose Kannada
    from app.agent.script import line

    assert ("agent", line("kn", "lang_changed")) in r.log  # and the open question is asked again in Kannada


async def test_dead_air_in_the_agent_conversation_gets_one_nudge_then_a_goodbye_and_a_hang_up(monkeypatch):
    from app.telephony import bridge as bridge_mod

    monkeypatch.setattr(bridge_mod, "AI_IDLE_S", 0.15)
    monkeypatch.setattr(bridge_mod, "IDLE_S", 0.02)
    r = Run(monkeypatch, ws_msgs=[dtmf("1"), *pin_keys()], linger=1.5)
    await r.go()
    prompts = [e[1] for e in r.log if e[0] == "prompt"]
    assert prompts[-2:] == ["still_there", "goodbye"] and r.hung  # asked once, then ended
    assert r.log.index(("verified",)) < len(r.log) - 2  # all after the agent had spoken


async def test_a_karigar_who_keeps_talking_is_never_nudged(monkeypatch):
    from app.telephony import bridge as bridge_mod

    monkeypatch.setattr(bridge_mod, "AI_IDLE_S", 0.4)
    monkeypatch.setattr(bridge_mod, "IDLE_S", 0.02)
    msgs = [dtmf("1"), *pin_keys(), *[dtmf("5") for _ in range(6)]]  # presses keep arriving
    r = Run(monkeypatch, ws_msgs=msgs, linger=0.2)
    r.bridge.lang_backend = None
    await r.go()
    assert "still_there" not in [e[1] for e in r.log if e[0] == "prompt"]
