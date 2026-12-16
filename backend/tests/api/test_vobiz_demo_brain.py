"""The live practice call is a Gemini conversation, not the keypad script (regression: 16 Dec, 21:18 IST call)."""

from datetime import date, timedelta

from app.agent import calls
from app.agent.demo_brain import DemoBrainPolicy
from app.agent.tools import ToolBox
from app.domain.units import format_mg, format_paise
from app.helpline.carrier_gate import CarrierGate
from app.i18n import fmt_date
from app.integrations.gemini import LLMUnavailable
from app.telephony import vobiz_state as store
from tests.api.test_vobiz_line import CALLER, LINE, call_id, carrier, practice, submission, webhook  # noqa: F401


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
    gate.prompt_done()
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

    gemini.answers += [tool("change_language", lang="te"),
                       say("సరే, తెలుగులో మాట్లాడతాను. నెక్లెస్ సమయానికి సిద్ధమవుతుందా?",
                           english="Sure, I will speak Telugu. Will the necklace be ready on time?",
                           heard="Asked to speak Telugu")]
    reply = calls.say(app_ctx, call, "Can you speak in Telugu?")
    assert reply.lang == "te" and "తెలుగులో" in reply.lines[0]
    assert calls._load(app_ctx, call)["state"]["voice_language"] == "te"

    gemini.answers.append(say(f"నెక్లెస్ బరువు {record['issued']}.", english=f"The necklace weighs {record['issued']}.",
                              heard="How many grams"))
    assert record["issued"] in calls.say(app_ctx, call, "how many grams").lines[0]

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
