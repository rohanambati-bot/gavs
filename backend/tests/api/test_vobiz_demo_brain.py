"""The live practice call is a Gemini conversation, not the keypad script (regression: 16 Dec, 21:18 IST call)."""

from datetime import date, timedelta

import pytest

from app.agent import calls
from app.agent.demo_brain import DemoBrainPolicy
from app.agent.tools import ToolBox
from app.domain.units import format_mg, format_paise
from app.helpline.carrier_gate import CarrierGate
from app.i18n import fmt_date
from app.integrations.gemini import LLMUnavailable
from app.telephony import vobiz_state as store
from tests.api.test_vobiz_line import (  # noqa: F401
    CALLER,
    KEYS,
    LINE,
    call_id,
    carrier,
    pick,
    practice,
    submission,
    webhook,
)


class Gemini:
    """Plays back model answers in order; an exception in the list is raised."""

    enabled = True

    def __init__(self):
        self.answers, self.requests = [], []

    def generate_json(self, prompt, schema, *, system=None, model=None, images=None):
        self.requests.append((system, schema))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def say(text, **extra):
    return {"say": text, "tool": None, "args": {}, "end_outcome": None, **extra}


def tool(name, **args):
    return {"say": "", "tool": name, "args": args, "end_outcome": None}


def connected_call(client, app_ctx, mock, language="en"):
    room = practice(client)
    assert submission(client, language=language).status_code == 200
    ident = call_id(mock)
    assert webhook(client, app_ctx, "answer", caller=LINE, callee=CALLER, callback=ident).status_code == 200
    gate = CarrierGate(app_ctx, ident, store.take_stream(app_ctx, ident))
    pick(gate, language)
    for digit in store.workspace_pin(app_ctx, room["shop_id"]):
        gate.on_digit(digit)
    handoff, = gate.on_digit("#")
    return room, handoff.call_id


def test_practice_call_is_a_gemini_conversation_with_language_switch_and_tools(client, app_ctx, carrier):  # noqa: F811 (fixture)
    gemini = app_ctx.gemini = Gemini()
    room, call = connected_call(client, app_ctx, carrier)
    assert isinstance(calls._policy(app_ctx, calls._load(app_ctx, call)["state"]), DemoBrainPolicy)
    job = ToolBox(app_ctx, karigar_id="", call_id=call, job_id=None)
    job.karigar_id = calls._load(app_ctx, call)["karigar_id"]
    record = job.get_job()
    new = (max(date.fromisoformat(record["due_date"]), app_ctx.clock.today()) + timedelta(days=2))
    labour = format_paise(record["labour_paise"])

    reply = calls.say(app_ctx, call, "Can you speak in Telugu?")  # handled by code: no model request
    assert reply.lang == "te" and "తెలుగులో" in reply.lines[0]
    assert "speak Telugu" in reply.english[0]  # the owner's caption names the new language
    assert calls._load(app_ctx, call)["state"]["voice_language"] == "te"

    gemini.answers.append(say(f"నెక్లెస్ బరువు {record['issued']}.", english=f"The necklace weighs {record['issued']}.",
                              heard="How many grams"))
    assert record["issued"].removesuffix(" g") + " గ్రాములు" in calls.say(app_ctx, call, "how many grams").lines[0]

    gemini.answers += [say("మళ్ళీ చెప్పండి?", unclear=True), say("మళ్ళీ చెప్పండి?", unclear=True),
                       say("మళ్ళీ చెప్పండి?", unclear=True)]
    assert len(calls.say(app_ctx, call, "hmm").lines) == 1
    keypad = calls.say(app_ctx, call, "hmm").lines
    assert len(keypad) == 2 and "1" in keypad[1]  # "or press 1 for yes, 2 for no", said once
    assert len(calls.say(app_ctx, call, "hmm").lines) == 1

    readback = f"కొత్త తేదీ {fmt_date(new, 'te')}. సరైనదేనా?"
    gemini.answers += [say(readback, heard="Needs two more days"),
                       tool("propose_due_date", date=new.isoformat(), reason="ఇంకా రెండు రోజులు"),
                       say(f"యజమానికి పంపాను. కూలి {labour} సరైనదేనా?")]
    calls.say(app_ctx, call, "ఇంకా రెండు రోజులు కావాలి")
    calls.say(app_ctx, call, "అవును")
    gemini.answers += [tool("report_problem", kind="other", text="కూలి ఎక్కువ"),
                       {**say(f"మీ వద్ద {format_mg(record['gold_held_mg'])} బంగారం ఉంది. నమస్కారం."),
                        "end_outcome": "problem_reported"}]
    assert calls.say(app_ctx, call, "కూలి ఎక్కువ").end[0] == "problem_reported"

    state = client.get(f"/api/jobs/{room['job_id']}").json()
    assert state["due_date"] == record["due_date"]  # only a proposal: the owner approves
    assert state["state"]["due_proposals"][-1]["new_date"] == new.isoformat()
    assert state["state"]["problems"][-1]["text"] == "కూలి ఎక్కువ"
    panel = client.get(f"/api/calls/{call}").json()
    assert panel["status"] == "completed" and panel["lang"] == "te"
    assert [e["tool"] for e in panel["live_feed"] if e["kind"] == "action"] == ["propose_due_date", "report_problem"]
    assert {"kind": "understood", "text": "Needs two more days"} in panel["live_feed"]
    system, schema = gemini.requests[-1]
    assert "change_language" in system and "unclear" in schema["properties"]


def test_failed_model_turn_uses_the_script_and_silence_needs_no_model(client, app_ctx, carrier):  # noqa: F811 (fixture)
    gemini = app_ctx.gemini = Gemini()
    _, call = connected_call(client, app_ctx, carrier)
    assert "didn't hear" in calls._run(app_ctx, call, "").lines[0] and not gemini.requests
    gemini.answers.append(LLMUnavailable("fixture"))
    reply = calls.say(app_ctx, call, "yes")
    assert "labour" in reply.lines[-1]  # the scripted demo carried the turn
    assert calls._load(app_ctx, call)["trace"][-1]["via"] == "script"


def test_failed_model_turn_after_a_read_back_never_guesses_a_yes(client, app_ctx, carrier):  # noqa: F811 (fixture)
    gemini = app_ctx.gemini = Gemini()
    room, call = connected_call(client, app_ctx, carrier)
    gemini.answers += [say("Alright, so the new date is 21 December. Is that right?"), LLMUnavailable("503")]
    calls.say(app_ctx, call, "No, I need two more days")
    assert "didn't hear" in calls.say(app_ctx, call, "yes").lines[0]
    state = client.get(f"/api/jobs/{room['job_id']}").json()["state"]
    assert not state["due_proposals"] and not state["notes"]


def test_amounts_in_words_are_retried_and_a_missing_date_comes_from_the_read_back(client, app_ctx, carrier):  # noqa: F811
    gemini = app_ctx.gemini = Gemini()
    room, call = connected_call(client, app_ctx, carrier)
    due = date.fromisoformat(client.get(f"/api/jobs/{room['job_id']}").json()["due_date"])
    new = max(due, app_ctx.clock.today()) + timedelta(days=2)
    gemini.answers += [say("The labour is ten thousand rupees."), say(f"So the new date is {fmt_date(new, 'en')}. Right?"),
                       {**tool("propose_due_date"), "say": "I have told the owner."}]
    assert "thousand" not in calls.say(app_ctx, call, "No, I need two more days").lines[0]
    assert calls.say(app_ctx, call, "yes").lines == ["I have told the owner."]  # one request: say with the tool
    proposal = client.get(f"/api/jobs/{room['job_id']}").json()["state"]["due_proposals"][-1]
    assert proposal["new_date"] == new.isoformat() and len(gemini.requests) == 3


def test_call_brain_orders_the_chain_and_a_failed_first_brain_hands_the_turn_to_the_other(client, app_ctx, carrier):  # noqa: F811
    from app.agent.demo_brain import DemoBrainPolicy, demo_policy

    class Lyzr:
        def __init__(self):
            self.messages = []

        @staticmethod
        def ready(task):
            return task == "call"

        def chat_json(self, task, message):
            self.messages.append(message)
            return say("The necklace is due soon. Will it be ready?", heard="Asked about the order")

    gemini = app_ctx.gemini = Gemini()
    lyzr = app_ctx.lyzr = Lyzr()
    app_ctx.settings.call_brain = "gemini"
    chain = demo_policy(app_ctx, "gemini")
    assert (chain.name, chain.fallback.name) == ("gemini", "lyzr") and isinstance(chain.fallback, DemoBrainPolicy)
    assert demo_policy(app_ctx, "lyzr").name == "lyzr"
    _, call = connected_call(client, app_ctx, carrier)
    gemini.answers.append(LLMUnavailable("overloaded_503"))
    reply = calls.say(app_ctx, call, "repeat the order")
    assert reply.lines == ["The necklace is due soon. Will it be ready?"]
    assert calls._load(app_ctx, call)["trace"][-1]["via"] == "lyzr"
    assert "RULES:" in lyzr.messages[0] and "change_language" in lyzr.messages[0]  # same master prompt and tools


@pytest.mark.parametrize(("said", "current", "wanted"), [
    ("Can you speak with me in English?", "te", "en"), ("English please", "hi", "en"),
    ("Hindi mein bolo", "en", "hi"), ("Telugu lo matladu", "en", "te"), ("ಕನ್ನಡದಲ್ಲಿ ಮಾತನಾಡಿ", "en", "kn"),
    ("I don't understand English, speak Telugu", "en", "te"), ("हिंदी में बात करो", "te", "hi"),
    ("ನೀವು ನನ್ನ ಹತ್ರ ತೆಲುಗಲ್ಲಿ ಮಾತಾಡ್ಬೋದಾ?", "kn", "te"), ("can you speak Telugu with me", "kn", "te"),
    ("ఇంగ్లీషులో మాట్లాడండి", "te", "en"), ("ಹಿಂದಿಯಲ್ಲಿ ಮಾತಾಡಿ", "kn", "hi"), ("Kannada matadi", "te", "kn"),
    ("English please", "en", "en"), ("yes", "en", None), ("the necklace is English style", "hi", None),
])
def test_spoken_language_requests(said, current, wanted):
    from app.agent.demo_brain import language_request

    assert language_request(said, current) == wanted


def test_a_spoken_language_switch_works_even_on_the_script(client, app_ctx, carrier):  # noqa: F811
    app_ctx.gemini.s.gemini_api_key = None  # no brain at all: the script
    _, call = connected_call(client, app_ctx, carrier, language="te")
    reply = calls.say(app_ctx, call, "Can you speak with me in English?")
    assert reply.lang == "en" and "English" in reply.lines[0]
    assert calls._load(app_ctx, call)["state"]["voice_language"] == "en"
    assert "labour" in calls.say(app_ctx, call, "yes").lines[-1]  # the script now speaks English
    panel = client.get(f"/api/calls/{call}").json()
    assert [line["role"] for line in panel["transcript"]].count("karigar") == 2  # caller lines are on the record


GOOD = {"en": "Yes, the order is good", "hi": "हाँ, काम समय पर हो जाएगा", "te": "అవును, ఆర్డర్ బాగుంది",
        "kn": "ಹೌದು, ಕೆಲಸ ಸಮಯಕ್ಕೆ ಆಗುತ್ತದೆ"}
SWITCH = {"en": ("Hindi mein bolo", "hi"), "hi": ("English please", "en"), "te": ("English please", "en"),
          "kn": ("Telugu lo matladu", "te")}


@pytest.mark.parametrize(("lang", "slow"), [("en", False), ("hi", False), ("te", False), ("kn", False), ("kn", True)])
def test_caller_audio_reaches_the_brain_and_changes_the_job_live(
        client, app_ctx, carrier, monkeypatch, lang, slow):  # noqa: F811
    """Phone audio → STT (in the call's current language) → brain → tool → owner event → the job record."""
    import time
    from types import SimpleNamespace

    from app.core.realtime import shop_topic
    from app.telephony.bridge import Bridge, EndOfUtterance
    from tests.api.test_vobiz_line import heard, send_start, stream_path

    gemini = app_ctx.gemini = Gemini()
    room = practice(client)
    pin = client.get("/api/demo/phone-line").json()["pin"]
    assert submission(client, language=lang).status_code == 200
    ident = call_id(carrier)
    response = webhook(client, app_ctx, "answer", caller=LINE, callee=CALLER, callback=ident)
    sent, stt = [], []
    monkeypatch.setattr(app_ctx.hub, "publish", lambda topic, msg: sent.append((topic, msg)))
    monkeypatch.setattr(EndOfUtterance, "feed", lambda *_: b"\x00\x00" * 80)
    switch, after = SWITCH[lang]
    spoken = iter((GOOD[lang], switch, "ok"))
    monkeypatch.setattr(app_ctx.sarvam, "transcribe",
                        lambda *a, language: (stt.append(language), SimpleNamespace(text=next(spoken)))[1])

    async def speak(bridge, lines):
        await bridge.ws.send_json({"event": "mockSpeech", "lines": lines})

    monkeypatch.setattr(Bridge, "speak", speak)
    gemini.answers.append({**tool("log_note", text="On track, said on the call"), "say": "OK. Labour?"})
    if slow:  # the brain takes longer than the filler delay: he hears "one moment" first, then the answer
        import app.telephony.bridge as bridge_module

        monkeypatch.setattr(bridge_module, "FILLER_AFTER_S", 0.01)
        answer = gemini.generate_json
        monkeypatch.setattr(gemini, "generate_json", lambda *a, **k: (time.sleep(0.3), answer(*a, **k))[1])
    with client.websocket_connect(stream_path(response)) as socket:
        send_start(socket)
        assert [heard(socket) for _ in range(5)] == ["menu_greet"] + ["menu_option"] * 4
        time.sleep(1.2)
        socket.send_json({"event": "dtmf", "dtmf": {"digit": KEYS[lang]}})
        assert heard(socket) == "lang_chosen" and heard(socket) == "enter_pin"
        time.sleep(1.2)
        for digit in pin + "#":
            socket.send_json({"event": "dtmf", "dtmf": {"digit": digit}})
        socket.receive_json()  # the opening
        socket.send_json({"event": "media", "media": {"payload": "/w=="}})
        if slow:
            assert socket.receive_json()["lines"] == ["ಒಂದು ನಿಮಿಷ."]
        assert "OK. Labour?" in socket.receive_json()["lines"]
        socket.send_json({"event": "media", "media": {"payload": "/w=="}})
        socket.receive_json()  # "OK, from now on I will speak …"
        gemini.answers.append(say("Labour?"))
        socket.send_json({"event": "media", "media": {"payload": "/w=="}})
        if slow:
            assert socket.receive_json()["lines"] == ["ఒక్క నిమిషం."]  # the filler is in the new language
        socket.receive_json()
        agent_call = client.get("/api/demo/phone-line").json()["call_id"]
    assert stt == [lang, lang, after]  # the next turn is heard in the new language
    state = calls._load(app_ctx, agent_call)["state"]
    assert state["voice_language"] == after and len(gemini.requests) == 2  # the switch needs no model
    panel = client.get(f"/api/calls/{agent_call}").json()
    assert [line["text"] for line in panel["transcript"] if line["role"] == "karigar"] == [GOOD[lang], switch, "ok"]
    job = client.get(f"/api/jobs/{room['job_id']}").json()
    note = next(e for e in job["timeline"] if e["payload"].get("call_id") == agent_call)
    assert note["payload"]["text"] == "On track, said on the call"
    assert any(topic == shop_topic(room["shop_id"]) and msg.get("kind") == "call" for topic, msg in sent)


@pytest.mark.parametrize(("said", "yes", "no"), [
    ("ಇಲ್ಲ. Hello.", False, True), ("Yes, it's fine", True, False), ("ok sari", True, False), ("haan ji bilkul", True, False),
    ("లేదు అండి", False, True), ("नहीं भाई", False, True), ("yes no", False, False), ("hello", False, False),
])
def test_script_fallback_hears_yes_and_no_inside_longer_answers(said, yes, no):
    from app.agent.outbound_demo import yes_no

    assert yes_no(" ".join(said.casefold().strip(" .?!,।").split())) == (yes, no)


def test_practice_call_uses_the_brain_even_when_call_brain_is_script(client, app_ctx, carrier):  # noqa: F811
    app_ctx.settings.call_brain = "script"
    app_ctx.gemini = Gemini()
    _, call = connected_call(client, app_ctx, carrier)
    assert isinstance(calls._policy(app_ctx, calls._load(app_ctx, call)["state"]), DemoBrainPolicy)


def test_dry_run_runs_the_call_brain_without_a_phone_call(client, anon, app_ctx, carrier):  # noqa: F811
    gemini = app_ctx.gemini = Gemini()
    practice(client)
    gemini.answers += [say("The necklace weighs it all.", english="The necklace weighs it all."),
                       {**tool("log_note", text="on track"), "say": "Good. Labour?"}]
    body = {"language": "kn", "utterances": ["how many grams", "the order is good", "Telugu please"]}
    assert client.post("/api/demo/phone-line/dry-run", json=body).status_code == 404  # off without DRY_RUN_TOKEN
    app_ctx.settings.dry_run_token = "t" * 32
    assert client.post("/api/demo/phone-line/dry-run", json=body,
                       headers={"x-dry-run-token": "wrong"}).status_code == 403  # a demo visitor without the token
    out = client.post("/api/demo/phone-line/dry-run", json=body, headers={"x-dry-run-token": "t" * 32})
    assert out.status_code == 200, out.text
    turns = out.json()["turns"]
    assert [t["via"] for t in turns] == ["gemini", "gemini", "language"]
    assert turns[1]["tools"] == ["log_note"] and turns[2]["lang"] == "te"
    assert not carrier["outbound"]  # no phone call was placed
    assert client.get("/api/demo/phone-line").json()["status"] == "idle"
    assert anon.post("/api/demo/phone-line/dry-run", json={"language": "kn", "utterances": ["x"]}).status_code in (401, 403)


@pytest.mark.parametrize(("lang", "said"), [("en", "The grams are wrong"), ("hi", "ग्राम गलत है"),
                                            ("te", "గ్రాములు తప్పు"), ("kn", "ಗ್ರಾಂ ತಪ್ಪು")])
def test_grams_are_wrong_records_an_objection_without_asking_back(client, app_ctx, carrier, lang, said):  # noqa: F811
    gemini = app_ctx.gemini = Gemini()
    room, call = connected_call(client, app_ctx, carrier, language=lang)
    reply = calls.say(app_ctx, call, said)
    assert not gemini.requests and reply.question and len(reply.lines) == 2  # noted + the open question again
    problem = client.get(f"/api/jobs/{room['job_id']}").json()["state"]["problems"][-1]
    assert said in problem["text"]
    panel = client.get(f"/api/calls/{call}").json()
    assert [e["tool"] for e in panel["live_feed"] if e["kind"] == "action"] == ["report_problem"]


@pytest.mark.parametrize(("line", "lang", "out"), [
    ("ಹಾರ ತೂಕ 62.400 grams.", "kn", "ಹಾರ ತೂಕ 62.400 ಗ್ರಾಂ."), ("ಹಾರ 10.000 ಗ್ರಾಮ್ ಇದೆ", "kn", "ಹಾರ 10.000 ಗ್ರಾಂ ಇದೆ"),
    ("హారం 10.000 grams", "te", "హారం 10.000 గ్రాములు"), ("The necklace is 10.000 grams.", "en", "The necklace is 10.000 grams."),
])
def test_grams_are_spoken_in_the_callers_language(line, lang, out):
    from app.agent.demo_brain import spoken_units

    assert spoken_units(line, lang) == out


def menu_gate(client, app_ctx, mock):
    room = practice(client)
    assert submission(client, language="en").status_code == 200
    ident = call_id(mock)
    assert webhook(client, app_ctx, "answer", caller=LINE, callee=CALLER, callback=ident).status_code == 200
    gate = CarrierGate(app_ctx, ident, store.take_stream(app_ctx, ident))
    start = gate.on_start()
    assert [(s.key, s.lang) for s in start] == [("menu_greet", "en"), ("menu_option", "en"), ("menu_option", "hi"),
                                               ("menu_option", "te"), ("menu_option", "kn")]
    gate.prompt_done()
    return room, ident, gate


@pytest.mark.parametrize(("key", "lang"), [("1", "en"), ("2", "hi"), ("3", "te"), ("4", "kn")])
def test_language_menu_key_confirms_then_asks_the_pin_in_that_language(client, app_ctx, carrier, key, lang):  # noqa: F811
    _, ident, gate = menu_gate(client, app_ctx, carrier)
    assert gate.on_digit("7") == []  # not an option: the menu waits
    outs = gate.on_digit(key)
    assert [(s.key, s.lang) for s in outs] == [("lang_chosen", lang), ("enter_pin", lang)]
    row = store.read(app_ctx)["calls"][ident]
    assert row["phase"] == "pin" and row["call_language"] == lang
    assert client.get("/api/demo/phone-line").json()["call_language"] == lang


@pytest.mark.parametrize(("said", "lang"), [("Telugu", "te"), ("ಕನ್ನಡ", "kn"), ("हिंदी में", "hi"), ("ఇంగ్లీష్", "en")])
def test_language_menu_hears_the_spoken_name(client, app_ctx, carrier, said, lang):  # noqa: F811
    _, _, gate = menu_gate(client, app_ctx, carrier)
    assert gate.wants_speech
    assert [s.key for s in gate.on_speech(said)] == ["lang_chosen", "enter_pin"] and gate.lang == lang
    assert not gate.wants_speech and gate.on_speech("Hindi") == []  # chosen: the PIN step does not listen


def test_language_menu_repeats_once_then_defaults_to_english(client, app_ctx, carrier):  # noqa: F811
    from datetime import timedelta

    from app.helpline.language import LanguagePicker

    _, _, gate = menu_gate(client, app_ctx, carrier)
    t = [app_ctx.clock.now()]
    gate.picker = LanguagePicker(lambda: t[0], default="en")
    gate.picker.start()
    t[0] += timedelta(seconds=5)
    assert gate.on_idle() == []
    t[0] += timedelta(seconds=4)
    assert [s.key for s in gate.on_idle()] == ["menu_option"] * 4  # 8 s without an answer: the menu once more
    t[0] += timedelta(seconds=9)
    assert [(s.key, s.lang) for s in gate.on_idle()] == [("lang_chosen", "en"), ("enter_pin", "en")]


def test_menu_choice_then_a_spoken_switch_mid_call(client, app_ctx, carrier):  # noqa: F811
    app_ctx.gemini = Gemini()
    room, _, gate = menu_gate(client, app_ctx, carrier)
    gate.on_speech("ಕನ್ನಡ")
    gate.prompt_done()
    for digit in store.workspace_pin(app_ctx, room["shop_id"]):
        gate.on_digit(digit)
    handoff, = gate.on_digit("#")
    state = calls._load(app_ctx, handoff.call_id)["state"]
    assert state["voice_language"] == "kn"  # the call continues in the language chosen on the menu
    reply = calls.say(app_ctx, handoff.call_id, "Telugu lo matladu")
    assert reply.lang == "te" and calls._load(app_ctx, handoff.call_id)["state"]["voice_language"] == "te"
