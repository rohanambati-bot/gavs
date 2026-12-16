"""The practice call: the model only classifies; every spoken line is a reviewed template (regression: 17 Dec, 01:19
IST Telugu call spoke model text). Earlier: 16 Dec 21:18 call ran the keypad script on every turn."""

import re

import pytest

from app.agent import calls
from app.agent.call_flow import LANGS, TEMPLATES, CallFlow, clean, line
from app.agent.policy import Reply
from app.agent.tools import ToolBox
from app.domain.units import format_mg, format_paise
from app.helpline.carrier_gate import CarrierGate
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


def intent(name, **slots):
    return {"intent": name, **slots}


def templated(text, lang):
    """The line is one of the reviewed templates of the call language, filled with values."""
    return any(re.fullmatch(re.sub(r"\\\{\w+\\\}", ".+", re.escape(t[LANGS.index(lang)])), text)
               for t in TEMPLATES.values())


def record_of(app_ctx, call):
    tools = ToolBox(app_ctx, karigar_id=calls._load(app_ctx, call)["karigar_id"], call_id=call, job_id=None)
    return tools.get_job()


# Sai's 01:19 IST Telugu test call, replayed: the model's free text was spoken then ("нужны", "22 కరేటు యొక్క గొన్న",
# a made-up afternoon promise), "Fine gold ఎంత" got 62.400 g and the call ended before the labour question.
SAI_TE = [("ఆర్డర్ మళ్ళీ చెప్పండి", intent("repeat")),
          ("Fine gold ఎంత", intent("read_fine_gold", say="22 కరేటు యొక్క గొన్న нужны 62.400")),
          ("ఎన్ని గ్రాములు", intent("read_weight")),
          ("నాకు ఇంకా రెండు రోజులు కావాలి", intent("need_more_time", days=2, say="ఈ మధ్యాన్నం ఏర్పాటు చేస్తారు")),
          ("సరే పంపండి", intent("confirm_yes")),
          ("సరే", intent("confirm_yes"))]
VARIANTS = {
    "kn": [("ಆರ್ಡರ್ ಮತ್ತೆ ಹೇಳಿ", intent("repeat")), ("ಫೈನ್ ಗೋಲ್ಡ್ ಎಷ್ಟು", intent("read_fine_gold")),
           ("ಇನ್ನೂ ಎರಡು ದಿನ ಬೇಕು", intent("need_more_time", days=2)), ("ಹೌದು ಕಳಿಸಿ", intent("confirm_yes")),
           ("ಸರಿ", intent("confirm_yes"))],
    "hi": [("शुद्ध सोना कितना है", intent("read_fine_gold")), ("दो दिन और चाहिए", intent("need_more_time", days=2)),
           ("हाँ भेज दो", intent("confirm_yes")), ("मज़दूरी गलत है", intent("labour_wrong"))],
    "en": [("how much fine gold", intent("read_fine_gold")), ("the order is good", intent("on_track")),
           ("what do I get paid", intent("read_money_owed")), ("yes that's right", intent("confirm_yes"))],
}


@pytest.mark.parametrize("lang", ["te", "kn", "hi", "en"])
def test_every_spoken_line_is_a_template_fine_gold_is_from_the_record_and_labour_is_always_asked(
        client, app_ctx, carrier, lang):  # noqa: F811
    gemini = app_ctx.gemini = Gemini()
    room, call = connected_call(client, app_ctx, carrier, language=lang)
    assert isinstance(calls._policy(app_ctx, calls._load(app_ctx, call)["state"]), CallFlow)
    record = record_of(app_ctx, call)
    assert format_mg(record["fine_mg"], unit=False) == "57.158" and record["issued"] == "62.400 g"
    turns = SAI_TE if lang == "te" else VARIANTS[lang]
    gemini.answers += [answer for _, answer in turns]
    replies = [calls.say(app_ctx, call, said) for said, _ in turns]
    spoken = [text for r in replies for text in r.lines]
    assert all(templated(text, lang) for text in spoken), [t for t in spoken if not templated(t, lang)]
    assert all(clean(text, lang) for text in spoken)
    assert not any(bad in " ".join(spoken) for bad in ("нужны", "గొన్న", "మధ్యాన్నం"))  # model text is never spoken
    fine = next(r for (said, a), r in zip(turns, replies, strict=True) if a["intent"] == "read_fine_gold")
    assert "57.158" in fine.lines[0] and "62.400" not in fine.lines[0]
    labour = line(lang, "ask_labour", amount=format_paise(record["labour_paise"]))
    asked = spoken.index(labour)
    assert replies[-1].end is not None and spoken[-1] == line(lang, "closing")  # ends only after the labour question
    assert asked < len(spoken) - 1
    trace = [s for s in calls._load(app_ctx, call)["trace"] if s.get("kind") == "brain"]
    assert {s["via"] for s in trace[1:]} <= {"gemini", "objection"}  # complaints are caught in code
    assert trace[2]["intent"] == turns[1][1]["intent"]
    job = client.get(f"/api/jobs/{room['job_id']}").json()
    if any(a["intent"] == "need_more_time" for _, a in turns):
        assert job["state"]["due_proposals"][-1]["status"] == "pending" and job["due_date"] == record["due_date"]
    system, schema = gemini.requests[0]
    assert "never write a reply" in system and "say" not in schema["properties"]


def test_the_call_does_not_end_before_the_labour_question(client, app_ctx, carrier):  # noqa: F811
    gemini = app_ctx.gemini = Gemini()
    _, call = connected_call(client, app_ctx, carrier, language="te")
    gemini.answers += [intent("on_track"), intent("read_due"), intent("confirm_no")]
    on_time = calls.say(app_ctx, call, "ఆర్డర్ బాగుంది")
    assert on_time.end is None and "కూలి" in on_time.lines[-1]
    assert calls.say(app_ctx, call, "తేదీ ఎప్పుడు").end is None
    last = calls.say(app_ctx, call, "కాదు")
    assert last.lines[-1] == line("te", "closing") and last.end
    assert "objects to the agreed labour" in calls._load(app_ctx, call)["state"]["actions"][-1]["text"]


def test_failed_models_fall_back_to_keywords_and_silence_needs_no_model(client, app_ctx, carrier):  # noqa: F811
    gemini = app_ctx.gemini = Gemini()
    _, call = connected_call(client, app_ctx, carrier)
    assert calls._run(app_ctx, call, "").lines[0] == line("en", "sorry") and not gemini.requests
    gemini.answers += [LLMUnavailable("fixture"), intent("not_an_intent")]
    reply = calls.say(app_ctx, call, "yes")
    assert "labour" in reply.lines[-1]
    assert calls._load(app_ctx, call)["trace"][-1]["via"] == "script"
    gemini.answers.append({"say": "free text"})  # not an intent: keywords decide, nothing is spoken from it
    assert calls.say(app_ctx, call, "hmm").lines[0] == line("en", "sorry")


def test_unclear_twice_offers_the_keypad_once(client, app_ctx, carrier):  # noqa: F811
    gemini = app_ctx.gemini = Gemini()
    _, call = connected_call(client, app_ctx, carrier, language="kn")
    gemini.answers += [intent("unclear")] * 3
    assert len(calls.say(app_ctx, call, "ಹ್ಮ್").lines) == 2  # sorry + the question again
    assert calls.say(app_ctx, call, "ಹ್ಮ್").lines[-1] == line("kn", "keypad")
    assert calls.say(app_ctx, call, "ಹ್ಮ್").lines[-1] != line("kn", "keypad")


def test_call_brain_orders_the_classifiers_and_a_failed_first_one_hands_the_turn_to_the_other(
        client, app_ctx, carrier):  # noqa: F811
    from app.agent.call_flow import call_policy

    class Lyzr:
        def __init__(self):
            self.messages = []

        @staticmethod
        def ready(task):
            return task == "call"

        @staticmethod
        def status():
            return {}

        def chat_json(self, task, message):
            self.messages.append(message)
            return intent("read_weight")

    gemini = app_ctx.gemini = Gemini()
    lyzr = app_ctx.lyzr = Lyzr()
    assert [n for n, _ in call_policy(app_ctx, "gemini").classify.brains] == ["gemini", "lyzr"]
    assert [n for n, _ in call_policy(app_ctx, "lyzr").classify.brains] == ["lyzr", "gemini"]
    app_ctx.settings.call_brain = "gemini"
    _, call = connected_call(client, app_ctx, carrier)
    gemini.answers.append(LLMUnavailable("overloaded_503"))
    reply = calls.say(app_ctx, call, "how many grams")
    assert reply.lines[0] == line("en", "read_weight", weight="62.400")
    assert calls._load(app_ctx, call)["trace"][-1]["via"] == "lyzr"
    assert "RULES:" in lyzr.messages[0] and "read_fine_gold" in lyzr.messages[0]


def test_safety_net_replaces_lines_outside_the_call_script(caplog):
    from app.agent.call_flow import guard

    reply = Reply(["మీకు нужны రోజులు", "సరే, 2 రోజులు.", "ok మీరు"], english=["a", "b", "c"])
    out = guard(reply, "te", "call_x")
    assert out.lines == [line("te", "sorry"), "సరే, 2 రోజులు.", line("te", "sorry")]
    assert "outside the te script" in caplog.text
    assert not clean("२ दिन", "hi") and clean("₹12,500. ठीक है?", "hi") and clean("ಹಿಸಾಬ್‌ನಿಂದ", "kn")


def test_every_template_is_in_the_review_document():
    from pathlib import Path

    doc = (Path(__file__).parents[3] / "docs" / "CALL_TEMPLATES.md").read_text()
    missing = [t for row in TEMPLATES.values() for t in row if t not in doc]
    assert not missing, missing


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
    gemini.answers.append(intent("on_track"))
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
        assert any("₹" in text for text in socket.receive_json()["lines"])  # the labour question, from a template
        socket.send_json({"event": "media", "media": {"payload": "/w=="}})
        socket.receive_json()  # "OK, from now on I will speak …"
        gemini.answers.append(intent("confirm_yes"))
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
    assert note["payload"]["text"] == "Karigar said the job is on track during the practice call."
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
    assert isinstance(calls._policy(app_ctx, calls._load(app_ctx, call)["state"]), CallFlow)


def test_dry_run_runs_the_call_brain_without_a_phone_call(client, anon, app_ctx, carrier):  # noqa: F811
    gemini = app_ctx.gemini = Gemini()
    practice(client)
    gemini.answers += [intent("read_weight"), intent("on_track")]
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


# Sai's 01:52 IST Kannada call, replayed with what Lyzr actually returned then: purity and carat came back as fine gold,
# "wasteage ಮತ್ತು labor" as labour only, "wasteage" as fine gold. Code corrects the reads from his words.
SAI_KN = [("ಹ್ಮ್ ಅದು purity ಎಷ್ಟು?", intent("read_fine_gold"), ["read_purity"]),
          ("ಅಲ್ಲ ಅಲ್ಲ purity ಎಷ್ಟ್ರಿ?", intent("read_fine_gold"), ["read_purity"]),
          ("ನಾನು ಕೇಳ್ತಿರೋದು ಅದರದ್ದು gold ಎಷ್ಟು carat-ದು?", intent("read_fine_gold"), ["read_purity"]),
          ("wasteage ಮತ್ತು labor cost ಎಷ್ಟು?", intent("read_labour"), ["read_wastage", "read_labour"]),
          ("wasteage wasteage ಎಷ್ಟು?", intent("read_fine_gold"), ["read_wastage"]),
          ("ಹ್ಞೂ ಮುಗಿಯುತ್ತೆ ಮುಗಿಯುತ್ತೆ", intent("on_track"), None),
          ("ಸರಿ. ಆ ಸರಿ, okay.", intent("confirm_yes"), None)]


def test_sai_kannada_call_purity_carat_wastage_and_two_questions_at_once(client, app_ctx, carrier):  # noqa: F811
    gemini = app_ctx.gemini = Gemini()
    _, call = connected_call(client, app_ctx, carrier, language="kn")
    gemini.answers += [answer for _, answer, _ in SAI_KN]
    opening = calls._load(app_ctx, call)["transcript"][-1]["text"]
    replies = [calls.say(app_ctx, call, said) for said, _, _ in SAI_KN]
    purity, wastage, labour = "ಶುದ್ಧತೆ: 22 ಕ್ಯಾರೆಟ್ (916).", "ವೇಸ್ಟೇಜ್: 8%, ಅಂದರೆ 4.992 ಗ್ರಾಂ.", "ಈ ಕೆಲಸಕ್ಕೆ ನಿಮ್ಮ ಕೂಲಿ"
    assert replies[0].lines[0] == replies[1].lines[0] == replies[2].lines[0] == purity
    assert replies[3].lines[0] == wastage and replies[3].lines[1].startswith(labour)  # both, in the order asked
    assert replies[4].lines[0] == wastage
    assert not any("57.158" in text for r in replies for text in r.lines)  # purity/carat never maps to fine gold
    trace = [s for s in calls._load(app_ctx, call)["trace"] if s.get("kind") == "brain"][1:]
    assert [s["intent"] for s in trace[:5]] == ["+".join(want) for _, _, want in SAI_KN[:5]]
    spoken = [opening] + [text for r in replies for text in r.lines]
    assert all(templated(text, "kn") for text in spoken)
    assert sum(text == line("kn", "anything_else") for text in spoken) == 1  # "ಇನ್ನೇನಾದರೂ ಬೇಕಾ?" once
    assert replies[0].lines[1:] == [line("kn", "anything_else"), opening]  # then the on-time question again
    questions = [r.lines[-1] for r in replies[:5]]
    for a, b, c in zip([opening, *questions], questions, questions[1:], strict=False):
        assert not a == b == c  # never the identical line three times in a row
    assert replies[-1].lines[-1] == line("kn", "closing")


@pytest.mark.parametrize("lang", ["en", "hi", "te", "kn"])
def test_purity_wastage_and_making_details_come_from_the_record(client, app_ctx, carrier, lang):  # noqa: F811
    gemini = app_ctx.gemini = Gemini()
    _, call = connected_call(client, app_ctx, carrier, language=lang)
    gemini.answers += [{"intents": ["read_making_details"]}, {"intents": ["read_purity", "read_wastage"]}]
    details = calls.say(app_ctx, call, "making details").lines[0]
    assert all(x in details for x in ("22", "62.400", "8%", "₹"))
    both = calls.say(app_ctx, call, "purity and wastage").lines
    assert both[0] == line(lang, "read_purity", karat="22", fineness="916")
    assert both[1] == line(lang, "read_wastage", pct="8", grams="4.992")


def test_reads_are_corrected_from_his_words():
    from app.agent.call_flow import correct_reads

    assert correct_reads(["read_fine_gold"], "what is the purity") == ["read_purity"]
    assert correct_reads(["read_fine_gold"], "fine gold ಎಷ್ಟು, purity ಅಲ್ಲ") == ["read_fine_gold", "read_purity"]
    assert correct_reads(["read_labour", "read_wastage"], "తరుగు, కూలి ఎంత") == ["read_wastage", "read_labour"]
    assert correct_reads(["unclear"], "घटत कितनी है") == ["read_wastage"]
    assert correct_reads(["confirm_yes"], "yes") == ["confirm_yes"]


@pytest.mark.parametrize(("said", "objects"), [
    ("కూలి చాలా ఎక్కువ", True), ("ಕೂಲಿ ತುಂಬಾ ಜಾಸ್ತಿ", True), ("मज़दूरी बहुत ज़्यादा है", True), ("Labour is too high", True),
    ("labour is wrong", True), ("what is the labour?", False), ("కూలి ఎంత", False), ("I need two more days", False),
])
def test_a_labour_complaint_is_caught_in_code(said, objects):
    from app.agent.demo_brain import labour_objection

    assert labour_objection(said) is objects
