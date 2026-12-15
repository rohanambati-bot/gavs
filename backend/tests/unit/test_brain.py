"""The Gemini call brain: output validation, the fallback chain, the daily request cap, the prompt file."""

from __future__ import annotations

import json
from datetime import date
from types import SimpleNamespace

import httpx
import pytest

from app.agent import calls as agent_calls
from app.agent.brain import BadOutput, BrainPolicy, build_context, master_prompt, render_system, validate
from app.agent.policy import Facts, LyzrPolicy, ScriptedPolicy
from app.agent.tools import ToolError
from app.context import build_context as build_app_context
from app.integrations.gemini import GeminiClient, LLMUnavailable, RequestMeter
from tests.conftest import make_settings

CORPUS = json.dumps({"job": {"job_no": 8, "weight": "62.4", "due": "2026-12-03"}, "dues_rupees": "5,053"})


@pytest.fixture(autouse=True)
def gemini_first(request):
    """These tests cover the CALL_BRAIN=gemini chain (Gemini, then Lyzr, then the script). The Lyzr-first default is
    covered in tests/unit/test_lyzr.py."""
    if "settings" in request.fixturenames:
        request.getfixturevalue("settings").call_brain = "gemini"


def out(say="Alright.", tool=None, args=None, end=None):
    return {"say": say, "tool": tool, "args": args or {}, "end_outcome": end}


# ------------------------------------------------------------- validation


def test_a_good_answer_passes_and_null_args_are_dropped():
    r = validate(out("Is 5 December right?", None, {"date": None, "job_no": None}), lang="en", corpus=CORPUS)
    assert r.say.startswith("Is 5") and r.args == {} and r.tool is None
    r = validate(out("", "propose_due_date", {"date": "2026-12-05", "reason": "two days", "job_no": None}), lang="en",
                 corpus=CORPUS)
    assert r.tool == "propose_due_date" and r.args == {"date": "2026-12-05", "reason": "two days"}


@pytest.mark.parametrize("raw,why", [
    ("just text", "object"), ({"say": 5}, "say"), (out(tool="delete_everything"), "tool"),
    (out(end="paid_in_full"), "outcome"), (out("", "get_dues", end="on_track"), "one reply"),
    (out("", "log_note", {"text": 7}), "argument"), (out("", "log_note", {"secret": "x"}), "argument"),
    (out("", "log_note", {"job_no": True}), "argument"), (out(""), "empty"), (out("x" * 500), "long"),
    (out("", "propose_due_date", {"job_no": 8}), "missing date and reason"),  # seen live: the model forgot the date
    (out("", "propose_due_date", {"date": "5 December", "reason": "x"}), "date not ISO"),
    (out("", "report_problem", {"text": "a stone"}), "missing kind"),
])
def test_malformed_answers_are_rejected(raw, why):
    with pytest.raises(BadOutput):
        validate(raw, lang="en", corpus=CORPUS)


@pytest.mark.parametrize("field,invalid", [
    ("tool", ["log_note"]), ("tool", {}), ("tool", False),
    ("end_outcome", {"status": "on_track"}), ("end_outcome", []), ("end_outcome", 0),
    ("args", ["job_no"]), ("args", []), ("args", "bad"), ("args", False),
])
def test_invalid_model_fields_retry_then_fall_back_without_executing_tools(field, invalid):
    raw = {**out("Alright."), field: invalid}
    p, g = policy(raw, raw)
    tools, st = Tools(), state()
    reply = p.respond(st, facts(), "hello", tools)
    assert len(g.requests) == 2 and len(st["brain_rejects"]) == 2
    assert reply.lines == ["fallback says hi"] and tools.calls == []


def test_the_language_and_script_must_match():
    validate(out("ठीक है, धन्यवाद।"), lang="hi", corpus=CORPUS)
    validate(out("సరే, ధన్యవాదాలు."), lang="te", corpus=CORPUS)
    validate(out("ಸರಿ, ಧನ್ಯವಾದಗಳು."), lang="kn", corpus=CORPUS)
    for text, lang in (("సరే, ధన్యవాదాలు.", "kn"), ("ठीक है", "te"), ("ಸರಿ", "hi"), ("ठीक है", "en")):
        with pytest.raises(BadOutput):
            validate(out(text), lang=lang, corpus=CORPUS)
    with pytest.raises(BadOutput):  # Telugu digits are not spoken: digits are 0-9
        validate(out("జాబ్ ౮"), lang="te", corpus=CORPUS)


def test_every_number_spoken_must_come_from_the_data_or_a_tool_result():
    validate(out("Job 8 weighs 62.4 grams, you are owed 5,053 rupees."), lang="en", corpus=CORPUS)
    for bad in ("It weighs 63.4 grams.", "You are owed 5,100 rupees.", "Pay on 2040."):
        with pytest.raises(BadOutput):
            validate(out(bad), lang="en", corpus=CORPUS)
    validate(out("Is 5 December right?"), lang="en", corpus=CORPUS)  # a day of the month inside a date is allowed


# ------------------------------------------------------------- the policy and its fallback chain


class Gemini:
    """Plays back scripted answers; an exception in the list is raised."""

    enabled = True

    def __init__(self, *answers):
        self.answers, self.requests = list(answers), []

    def generate_json(self, prompt, schema, *, system=None, model=None, images=None):
        self.requests.append((prompt, system))
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a


class Next:
    """The next policy in the chain: records what it was asked."""

    def __init__(self, reply="fallback says hi"):
        self.reply, self.asked = reply, []

    def respond(self, st, f, text, tools):
        self.asked.append((text, [h["who"] for h in st.get("history", [])]))
        from app.agent.policy import Reply

        return Reply([self.reply])


class Tools:
    call_id, karigar_id, ctx = "call_x", "kar_x", None

    def __init__(self):
        self.calls = []

    def call(self, name, args):
        self.calls.append((name, args))
        if name == "boom":
            raise ToolError("no")
        return {"saved": True}


def facts(lang="en"):
    return Facts(lang=lang, purpose="due_tomorrow", name="Ramesh", shop="Sharma", today=date(2026, 12, 2),
                 job={"job_no": 8, "item": "necklace", "weight": "62.4", "due": "2026-12-03"})


def state():
    return {"brain_context": {"shop": "Sharma", "language": "en", "job": {"job_no": 8, "weight": "62.4"}},
            "corpus": CORPUS, "purpose": "due_tomorrow", "history": [{"who": "agent", "text": "Will it be ready?"}]}


def policy(*answers, fallback=None):
    g = Gemini(*answers)
    return BrainPolicy(g, fallback=fallback or Next()), g


def test_a_valid_answer_is_used_and_recorded():
    p, g = policy(out("Wonderful, thank you.", end="on_track"))
    st = state()
    r = p.respond(st, facts(), "yes, ready", Tools())
    assert r.lines == ["Wonderful, thank you."] and r.end[0] == "on_track" and len(g.requests) == 1
    assert [h["who"] for h in st["history"]] == ["agent", "karigar", "agent"]


def test_a_tool_round_runs_the_tool_in_code_then_answers_in_words():
    p, g = policy(out("", "propose_due_date", {"date": "2026-12-05", "reason": "x"}),
                  out("I told the owner.", end="new_date_proposed"))
    tools = Tools()
    r = p.respond(state(), facts(), "yes", tools)
    assert tools.calls == [("propose_due_date", {"date": "2026-12-05", "reason": "x"})]
    assert r.end[0] == "new_date_proposed" and len(g.requests) == 2
    assert '"saved": true' in g.requests[1][0]  # the tool result went back to the model


def test_an_unusable_answer_gets_one_retry_then_the_next_policy_takes_the_turn():
    nxt = Next()
    p, g = policy(out("It weighs 99 grams."), out("It weighs 98 grams."), fallback=nxt)
    st = state()
    r = p.respond(st, facts(), "how much?", Tools())
    assert len(g.requests) == 2 and r.lines == ["fallback says hi"]
    assert "rejected" in g.requests[1][0]  # the retry said why
    assert nxt.asked == [("how much?", ["agent"])]  # the failed attempt left nothing behind; the next policy adds the turn
    assert st["brain_fallbacks"] == 1


def test_one_retry_is_enough_when_the_second_answer_is_good():
    p, g = policy("not json at all", out("Alright."))
    assert p.respond(state(), facts(), "hmm", Tools()).lines == ["Alright."] and len(g.requests) == 2


@pytest.mark.parametrize("failure", [LLMUnavailable("timed out"), LLMUnavailable("Gemini error 500"),
                                     LLMUnavailable("Gemini daily request cap reached")])
def test_a_timeout_an_error_or_the_cap_goes_straight_to_the_next_policy_without_a_retry(failure):
    nxt = Next()
    p, g = policy(failure, fallback=nxt)
    r = p.respond(state(), facts(), "hello", Tools())
    assert len(g.requests) == 1 and r.lines == ["fallback says hi"] and nxt.asked


def test_too_many_tool_rounds_fall_back():
    tool = out("", "get_dues")
    p, _ = policy(tool, tool, tool, tool, tool)
    assert p.respond(state(), facts(), "x", Tools()).lines == ["fallback says hi"]


def test_after_the_fallback_degrades_to_the_script_the_brain_stays_out():
    p, g = policy()
    st = {**state(), "degraded": "lyzr gave up"}
    p.respond(st, facts(), "x", Tools())
    assert g.requests == []


# ------------------------------------------- the chain on a real call: gemini -> lyzr -> script


class FakeLyzr:
    configured = True
    enabled = True

    def __init__(self, replies):
        self.replies, self.sent = list(replies), []

    def ready(self, task):
        return True

    def chat_json(self, task, message):
        self.sent.append(message)
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def gemini_down(ctx):
    ctx.settings.gemini_api_key = "k" * 12
    ctx.gemini = GeminiClient(ctx.settings, httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(500, text="down"))), meter=ctx.gemini.meter)


def keypad_call(ctx, demo_job, ramesh):
    from app.db import write_begin
    from app.services import directory

    with write_begin(ctx.engine) as conn:
        directory.set_call_consent(conn, ctx.clock, ramesh, True)
    cid = agent_calls.place_call(ctx, job_id=demo_job["id"], purpose="due_tomorrow", enforce_hours=False)["call_id"]
    agent_calls.open_verified(ctx, cid)
    return cid


def test_gemini_down_then_lyzr_answers_then_the_script_when_lyzr_fails_too(app_ctx, demo_job, ramesh):
    gemini_down(app_ctx)
    app_ctx.lyzr = FakeLyzr([{"say": "लिज़र यहाँ", "tool": None, "end": None}, LLMUnavailable("lyzr down")])
    cid = keypad_call(app_ctx, demo_job, ramesh)
    assert agent_calls._load(app_ctx, cid)["state"]["policy"] == "brain"
    assert agent_calls.say(app_ctx, cid, "haan ji").lines == ["लिज़र यहाँ"]  # gemini 500 -> lyzr
    reply = agent_calls.say(app_ctx, cid, "do din aur lagenge")  # lyzr down -> the script
    assert reply.lines and "lyzr" not in reply.lines[0] and agent_calls._load(app_ctx, cid)["state"]["degraded"]


def test_call_brain_selects_the_policy(app_ctx):
    s = app_ctx.settings
    s.gemini_api_key = "k" * 12
    app_ctx.lyzr = FakeLyzr([])
    for mode, want, cls in (("gemini", "brain", BrainPolicy), ("lyzr", "lyzr", LyzrPolicy),
                            ("script", "scripted", ScriptedPolicy)):
        s.call_brain = mode
        st: dict = {}
        assert isinstance(agent_calls._policy(app_ctx, st), cls) and st["policy"] == want
    s.call_brain = "gemini"
    s.gemini_api_key = None  # no key: the next in the chain
    st = {}
    assert isinstance(agent_calls._policy(app_ctx, st), LyzrPolicy)
    app_ctx.lyzr = SimpleNamespace(ready=lambda t: False)
    st = {}
    assert isinstance(agent_calls._policy(app_ctx, st), ScriptedPolicy)


def test_the_brain_is_given_the_context_and_the_master_prompt(app_ctx, demo_job, ramesh):
    from app.agent.tools import ToolBox

    f = Facts(lang="hi", purpose="due_tomorrow", name="रमेश सोनी", shop="शर्मा ज्वेलर्स", today=date(2026, 12, 2),
              job={"job_no": 8, "item": "हार", "weight": "62.4", "due": "2026-12-03"})
    ctx = build_context(app_ctx, ramesh, f)
    assert ctx["shop"] == "शर्मा ज्वेलर्स" and ctx["karigar"] == "रमेश सोनी" and ctx["language"] == "hi"
    assert "IST" in "today_ist" or (ctx["today_ist"][:4].isdigit() and "(" in ctx["today_ist"])
    assert {"jobs_finished", "dues_rupees", "dues_per_job"} <= set(ctx["karigar_history"])
    assert "on_time_percent" in ctx["karigar_history"] and "average_loss_percent" in ctx["karigar_history"]
    system = render_system(ctx, "due_tomorrow")
    assert "<<" not in system and "शर्मा ज्वेलर्स" in system and "propose_due_date" in system and "62.4" in system
    assert ToolBox  # imported for the type only


def test_the_master_prompt_is_versioned_and_has_examples_in_all_four_languages():
    version, text = master_prompt()
    assert version >= 1 and text.startswith("<!-- version:")
    for slot in ("<<TOOLS>>", "<<DATA>>", "<<GOAL>>"):
        assert slot in text
    for lang in ("en", "hi", "te", "kn"):
        block = text.split(f"### {lang}\n", 1)[1].split("###", 1)[0]
        assert block.count('"say"') >= 4 and "propose_due_date" in block  # at least two worked examples each
    for rule in ("automated", "one question", "Read back", "Never accuse", "payment", "cannot change"):
        assert rule.lower() in text.lower()


# ------------------------------------------------------------- the daily request cap


def test_the_daily_cap_is_counted_in_the_database_and_blocks_before_any_request(tmp_path):
    ctx = build_app_context(make_settings(tmp_path, gemini_api_key="k" * 12, gemini_daily_cap=3))
    sent = []

    def handler(request):
        sent.append(1)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "{\"say\": \"hi\"}"}]}}]})

    g = GeminiClient(ctx.settings, httpx.Client(transport=httpx.MockTransport(handler)), meter=ctx.gemini.meter)
    for _ in range(3):
        g.generate_json("p", {}, system="s")
    with pytest.raises(LLMUnavailable, match="cap"):
        g.generate_json("p", {}, system="s")
    assert len(sent) == 3 and ctx.gemini.meter.used() == 3  # nothing was sent for the fourth


def test_a_new_day_starts_a_new_count(tmp_path, monkeypatch):
    ctx = build_app_context(make_settings(tmp_path, gemini_daily_cap=1))
    meter = RequestMeter(ctx.engine, ctx.settings)
    meter.reserve()
    with pytest.raises(LLMUnavailable):
        meter.reserve()
    monkeypatch.setattr(meter, "_key", lambda: "gemini_requests:tomorrow")
    meter.reserve()  # allowed again


def test_a_second_key_after_a_429_counts_as_a_second_request(tmp_path):
    ctx = build_app_context(make_settings(tmp_path, gemini_api_key="a" * 12, gemini_api_key_secondary="b" * 12,
                                          gemini_daily_cap=10))
    calls = []

    def handler(request):
        calls.append(request.headers["x-goog-api-key"][:1])
        if len(calls) == 1:
            return httpx.Response(429)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "{}"}]}}]})

    GeminiClient(ctx.settings, httpx.Client(transport=httpx.MockTransport(handler)),
                 meter=ctx.gemini.meter).generate_json("p", {})
    assert calls == ["a", "b"] and ctx.gemini.meter.used() == 2


def test_when_the_cap_is_hit_the_call_carries_on_on_the_next_policy(app_ctx, demo_job, ramesh):
    app_ctx.settings.gemini_api_key = "k" * 12
    app_ctx.settings.gemini_daily_cap = 0  # the free allowance is spent
    app_ctx.lyzr = SimpleNamespace(ready=lambda t: False)
    cid = keypad_call(app_ctx, demo_job, ramesh)
    reply = agent_calls.say(app_ctx, cid, "haan ji")  # friendly: the scripted agent answers, nothing breaks
    assert reply.lines and "gemini" not in reply.lines[0].lower()  # the script answered; the caller notices nothing


def test_counting_a_gemini_request_inside_a_write_transaction_does_not_deadlock(tmp_path):
    """The loss note calls Gemini while a transaction holds SQLite's single write lock: the counter must not wait for it."""
    import time

    from app.db import write_begin

    ctx = build_app_context(make_settings(tmp_path, gemini_api_key="k" * 12, gemini_daily_cap=5))
    t0 = time.monotonic()
    with write_begin(ctx.engine):  # the outer transaction, as in log_return -> write_loss_note
        ctx.gemini.meter.reserve()
        ctx.gemini.meter.reserve()
    assert time.monotonic() - t0 < 5 and ctx.gemini.meter.used() == 2


@pytest.mark.parametrize("lang,greet_word,said", [("te", "హిసాబ్", "మీకు ఎటువంటి బకాయి లేదు."),
                                                  ("kn", "ಹಿಸಾಬ್", "ನಿಮಗೆ ಯಾವುದೇ ಬಾಕಿ ಇಲ್ಲ.")])
def test_key_9_runs_on_the_same_brain_and_opens_in_telugu_or_kannada_not_english(app_ctx, ramesh, lang, greet_word, said):
    import re

    from app.db import karigars, write_begin

    with write_begin(app_ctx.engine) as conn:
        conn.execute(karigars.update().where(karigars.c.id == ramesh).values(language=lang))
    app_ctx.settings.gemini_api_key = "k" * 12
    app_ctx.gemini = Gemini(out(said))
    app_ctx.sarvam = SimpleNamespace(transliterate=lambda text, language: {"te": "రమేష్", "kn": "ರಮೇಶ್"}[language],
                                     enabled=True, meter=None)
    started = agent_calls.start_inbound(app_ctx, from_phone="+999 00000 014", transport="browser")
    opening = started["lines"][0]
    assert greet_word in opening and not re.search("[A-Za-z]{4,}", opening.replace("WhatsApp", ""))  # not the English line
    assert agent_calls._load(app_ctx, started["call_id"])["state"]["policy"] == "brain"
    reply = agent_calls.say(app_ctx, started["call_id"], "నాకు ఎంత రావాలి" if lang == "te" else "ನನಗೆ ಎಷ್ಟು ಬರಬೇಕು")
    assert reply.lines == [said] and len(app_ctx.gemini.requests) == 1  # the brain answered, in his language
    assert "INBOUND" not in app_ctx.gemini.requests[0][1] and "called in" in app_ctx.gemini.requests[0][1]  # inbound goal


def test_past_the_first_turn_a_failed_model_hands_over_to_the_owner_not_to_a_script_that_lost_the_thread():
    """The script would read a bare "yes" (to a date read back) as "it will be ready on time" and close the call."""
    g = Gemini(out("Alright, so the new date is 5 December. Is that right?"), LLMUnavailable("Gemini unavailable (quota)"))
    p = BrainPolicy(g, fallback=ScriptedPolicy())
    st, tools = state(), Tools()
    tools.request_callback = lambda: tools.calls.append(("request_callback", {}))
    first = p.respond(st, facts(), "I need two more days", tools)
    assert first.end is None
    second = p.respond(st, facts(), "yes", tools)
    assert second.end[0] == "callback_requested" and ("request_callback", {}) in tools.calls
    assert st["brain_errors"] == ["Gemini unavailable (quota)"]


def test_on_the_first_turn_the_script_can_still_take_over_cleanly():
    p = BrainPolicy(Gemini(LLMUnavailable("timed out")), fallback=ScriptedPolicy())
    f = facts()
    f.job["due_words"] = "3 Dec"
    st = {**state(), "step": "ask"}
    r = p.respond(st, f, "haan ji", Tools())
    assert r.end and r.end[0] == "on_track"  # nothing was lost: it is the first thing he said


def test_a_tool_call_without_its_date_is_rejected_then_retried_once_with_the_reason():
    p, g = policy(out("", "propose_due_date", {"job_no": 8}),
                  out("", "propose_due_date", {"date": "2026-12-05", "reason": "two days"}),
                  out("I told the owner.", end="new_date_proposed"))
    tools = Tools()
    r = p.respond(state(), facts(), "yes", tools)
    assert tools.calls == [("propose_due_date", {"date": "2026-12-05", "reason": "two days"})]  # the bad call never ran
    assert "needs args.date, args.reason" in g.requests[1][0] and r.end[0] == "new_date_proposed"


# ------------------------------------------------------------- which model answered, for the call trace


def test_the_turn_records_gemini_and_how_long_it_took():
    p, _ = policy(out("Wonderful, thank you.", end="on_track"))
    st = state()
    p.respond(st, facts(), "yes", Tools())
    assert st["turn_info"]["via"] == "gemini" and st["turn_info"]["ms"] >= 0 and st["turn_info"]["errors"] == []


def test_a_turn_answered_by_the_backup_model_says_so():
    class Backup(Gemini):
        def __init__(self, *a):
            super().__init__(*a)
            self.p = []

        def reset_paths(self):
            self.p = []

        def paths(self):
            return ["fallback_model"]

    st = state()
    BrainPolicy(Backup(out("Wonderful, thank you.", end="on_track")), fallback=Next()).respond(st, facts(), "yes", Tools())
    assert st["turn_info"]["via"] == "fallback_model"


def test_when_gemini_fails_the_next_policy_is_named_with_the_reason_code():
    st = state()
    BrainPolicy(Gemini(LLMUnavailable("Gemini unavailable (overloaded_503)")), fallback=Next()).respond(
        st, facts(), "yes", Tools())
    assert st["turn_info"]["via"] == "script" and st["turn_info"]["errors"] == ["Gemini unavailable (overloaded_503)"]


def test_when_gemini_fails_and_lyzr_is_next_the_turn_is_traced_as_lyzr():
    from app.agent.policy import Reply

    class FakeLyzrPolicy(LyzrPolicy):
        def __init__(self):
            pass

        def respond(self, st, f, text, tools):
            return Reply(["lyzr says hi"])

    st = state()
    r = BrainPolicy(Gemini(LLMUnavailable("timed out")), fallback=FakeLyzrPolicy()).respond(st, facts(), "yes", Tools())
    assert r.lines == ["lyzr says hi"] and st["turn_info"]["via"] == "lyzr"


def test_the_handover_to_the_owner_is_traced_as_owner():
    g = Gemini(out("Alright, so the new date is 5 December. Is that right?"), LLMUnavailable("Gemini unavailable (quota_429)"))
    p = BrainPolicy(g, fallback=ScriptedPolicy())
    st, tools = state(), Tools()
    tools.request_callback = lambda: None
    p.respond(st, facts(), "I need two more days", tools)
    p.respond(st, facts(), "yes", tools)
    assert st["turn_info"]["via"] == "owner" and st["turn_info"]["errors"] == ["Gemini unavailable (quota_429)"]
