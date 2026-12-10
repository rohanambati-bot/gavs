"""Lyzr as the primary AI, and the code checks that keep its answers from ever reaching the record wrong.

No network: Lyzr's HTTP API is replaced by httpx.MockTransport or a fake client.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from types import SimpleNamespace

import httpx
import pytest

from app.agent import calls
from app.agent.policy import LyzrPolicy
from app.agent.tools import read_back_and_agreed
from app.config import Settings
from app.domain.grounding import grounded
from app.domain.hinglish import ParsedJob
from app.integrations.ai import AI
from app.integrations.gemini import LLMUnavailable
from app.integrations.lyzr import LyzrClient, extract_json
from app.integrations.whatsapp import InboundMessage
from app.services import loss_note, voice
from app.services.inbound import handle_inbound
from tests.conftest import karigar_messages, make_settings
from tests.unit.test_agent import FakeTools, facts

RAMESH_PHONE = "+99900000014"

# ------------------------------------------------------------------ client


def lyzr_settings(tmp_path, **kw) -> Settings:
    return make_settings(tmp_path, lyzr_api_key="lk-test", lyzr_agent_extract="ag_extract", lyzr_agent_call="ag_call",
                         lyzr_agent_note="ag_note", lyzr_agent_chat="ag_chat", **kw)


def client_with(tmp_path, handler, **kw) -> tuple[LyzrClient, list[dict]]:
    seen: list[dict] = []

    def wrap(request: httpx.Request) -> httpx.Response:
        seen.append({"url": str(request.url), "headers": dict(request.headers), "body": json.loads(request.content)})
        return handler(request)

    s = lyzr_settings(tmp_path, **kw)
    return LyzrClient(s, http=httpx.Client(transport=httpx.MockTransport(wrap))), seen


def test_chat_sends_the_documented_request_and_reads_response(tmp_path):
    c, seen = client_with(tmp_path, lambda r: httpx.Response(200, json={"response": " नमस्ते "}))
    assert c.chat("call", "hello") == "नमस्ते"
    req = seen[0]
    assert req["url"] == "https://agent-prod.studio.lyzr.ai/v3/inference/chat/"
    assert req["headers"]["x-api-key"] == "lk-test"
    assert req["body"]["agent_id"] == "ag_call" and req["body"]["message"] == "hello"
    assert req["body"]["session_id"].startswith("ag_call-") and req["body"]["user_id"]
    assert c.runs_today == 1 and c.last_error is None


def test_each_request_is_a_fresh_session(tmp_path):
    c, seen = client_with(tmp_path, lambda r: httpx.Response(200, json={"response": "ok"}))
    c.chat("chat", "a")
    c.chat("chat", "b")
    assert seen[0]["body"]["session_id"] != seen[1]["body"]["session_id"]


@pytest.mark.parametrize(("status", "body", "reason"), [
    (402, "Payment required", "out of credits"),
    (400, '{"detail": "Insufficient credits"}', "out of credits"),
    (401, "nope", "key rejected"),
    (429, "slow down", "rate limited"),
    (500, "boom", "HTTP 500"),
])
def test_http_errors_become_llm_unavailable(tmp_path, status, body, reason):
    c, _ = client_with(tmp_path, lambda r: httpx.Response(status, text=body))
    with pytest.raises(LLMUnavailable, match=reason):
        c.chat("note", "x")
    assert c.last_error == reason


def test_timeouts_and_empty_replies_are_failures(tmp_path):
    def slow(_):
        raise httpx.ReadTimeout("slow")

    c, _ = client_with(tmp_path, slow)
    with pytest.raises(LLMUnavailable, match="timed out"):
        c.chat("note", "x")
    c2, _ = client_with(tmp_path, lambda r: httpx.Response(200, json={"response": ""}))
    with pytest.raises(LLMUnavailable):
        c2.chat("note", "x")
    c3, _ = client_with(tmp_path, lambda r: httpx.Response(200, json={"detail": "x"}))
    with pytest.raises(LLMUnavailable):
        c3.chat("note", "x")


def test_daily_cap_stops_spending(tmp_path):
    c, seen = client_with(tmp_path, lambda r: httpx.Response(200, json={"response": "ok"}), lyzr_daily_run_cap=2)
    c.chat("note", "1")
    c.chat("note", "2")
    with pytest.raises(LLMUnavailable, match="cap"):
        c.chat("note", "3")
    assert len(seen) == 2


def test_not_ready_without_key_or_agent(tmp_path):
    c = LyzrClient(make_settings(tmp_path))
    assert not c.configured and not c.ready("call")
    with pytest.raises(LLMUnavailable):
        c.chat("call", "x")
    c2 = LyzrClient(make_settings(tmp_path, lyzr_api_key="k"))
    assert not c2.ready("call")
    c2.set_saved_agents({"call": "ag_saved", "bogus": "x"})
    assert c2.ready("call") and c2.agent_id("call") == "ag_saved" and not c2.ready("bogus")


@pytest.mark.parametrize("text", [
    '{"a": 1}', '```json\n{"a": 1}\n```', 'Here you go: {"a": 1} hope it helps', '```\n{"a": 1}```',
])
def test_extract_json_tolerates_wrapping(text):
    assert extract_json(text) == {"a": 1}


@pytest.mark.parametrize("text", ["no json here", "[1, 2]", '{"a": ', ""])
def test_extract_json_rejects_garbage(text):
    with pytest.raises(LLMUnavailable):
        extract_json(text)


# ------------------------------------------------------------------ router


class FakeLyzr:
    def __init__(self, replies=None, ready=True):
        self.replies = list(replies or [])
        self._ready = ready
        self.sent: list[str] = []

    def ready(self, task):
        return self._ready

    def _next(self):
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    def chat(self, task, message, **_):
        self.sent.append(message)
        return self._next()

    def chat_json(self, task, message, **_):
        self.sent.append(message)
        r = self._next()
        return r if isinstance(r, dict) else extract_json(r)


class FakeGemini:
    def __init__(self, enabled=True, json_reply=None, text_reply="gemini note"):
        self.enabled = enabled
        self.json_reply = json_reply or {}
        self.text_reply = text_reply

    def generate_json(self, *a, **k):
        return self.json_reply

    def generate_text(self, *a, **k):
        return self.text_reply


def test_router_prefers_lyzr_then_falls_back_to_gemini():
    ai = AI(FakeLyzr([{"karat": 22}]), FakeGemini(json_reply={"karat": 18}))
    assert ai.generate_json("extract", "p", {"properties": {}}, system="s") == {"karat": 22}
    assert ai.last_provider == "lyzr"
    ai2 = AI(FakeLyzr([LLMUnavailable("out of credits")]), FakeGemini(json_reply={"karat": 18}))
    assert ai2.generate_json("extract", "p", {"properties": {}}, system="s") == {"karat": 18}
    assert ai2.last_provider == "gemini"
    ai3 = AI(FakeLyzr([LLMUnavailable("down")]), FakeGemini(enabled=False))
    with pytest.raises(LLMUnavailable, match="down"):
        ai3.generate_text("note", "p", system="s")
    assert not AI(FakeLyzr(ready=False), FakeGemini(enabled=False)).available("note")


def test_router_puts_rules_and_keys_in_the_lyzr_message():
    lz = FakeLyzr([{"x": None}])
    AI(lz, FakeGemini(enabled=False)).generate_json(
        "extract", "Said: hi", voice.JOB_SCHEMA, system="THE RULES")
    msg = lz.sent[0]
    assert "THE RULES" in msg and "Said: hi" in msg and '"weight_g"' in msg and '"karat": integer or null' in msg


# ------------------------------------------------------------------ voice extraction checks

KARIGARS = [{"id": "kar_r", "name": "Ramesh Soni", "name_local": "रमेश सोनी"},
            {"id": "kar_s", "name": "Salim Khan", "name_local": "सलीम खान"}]
TODAY = date(2026, 12, 1)


def rules(**kw) -> ParsedJob:
    return ParsedJob(**kw)


def test_merge_agreement_is_kept():
    r = rules(karigar_id="kar_r", karigar_name="Ramesh Soni", weight_g="62.4", karat=22, wastage_pct="8",
              due_date="2026-12-05", item="haar")
    out = voice._merge({"karigar_name": "Ramesh", "weight_g": "62.400", "karat": 22, "wastage_pct": "8.0",
                        "due_date": "2026-12-05", "item": "haar"}, r, KARIGARS, TODAY)
    assert out.weight_g == "62.4" and out.karat == 22 and out.karigar_id == "kar_r"
    assert out.conflicts == [] and out.check == [] and out.missing == []


def test_merge_disagreement_is_left_blank_for_the_owner():
    r = rules(karigar_id="kar_r", weight_g="62.4", karat=22, wastage_pct="8", due_date="2026-12-05")
    out = voice._merge({"karigar_name": "Salim", "weight_g": "64.2", "karat": 18, "wastage_pct": "8",
                        "due_date": "2026-12-09"}, r, KARIGARS, TODAY)
    assert out.weight_g is None and out.karat is None and out.due_date is None and out.karigar_id is None
    assert set(out.conflicts) == {"karigar", "weight", "karat", "due_date"}
    assert {"weight", "karat", "due_date", "karigar"} <= set(out.missing)
    assert out.wastage_pct == "8"


def test_merge_ai_only_values_are_marked_check_and_invalid_ones_dropped():
    out = voice._merge({"weight_g": "62.4", "karat": 19, "wastage_pct": "800", "due_date": "2020-01-01",
                        "item": "spaceship", "labour_rupees": "25000"}, rules(), KARIGARS, TODAY)
    assert out.weight_g == "62.4" and "weight" in out.check
    assert out.karat is None and out.wastage_pct is None and out.due_date is None and out.item is None
    assert out.labour_rupees == "25000" and "labour" in out.check


def test_parse_job_uses_lyzr_and_reports_the_source(ctx):
    ctx.ai = AI(FakeLyzr(['```json\n{"karigar_name": null, "weight_g": "62.4", "karat": 22, "wastage_pct": "8", '
                          '"due_date": null, "item": "haar", "labour_rupees": null}\n```']), FakeGemini(enabled=False))
    out = voice.parse_job(ctx, "62.4 gram 22 carat haar 8 percent", [], TODAY)
    assert out["source"] == "lyzr" and out["weight_g"] == "62.4" and out["karat"] == 22


def test_parse_job_survives_a_lyzr_outage(ctx):
    ctx.ai = AI(FakeLyzr([LLMUnavailable("timeout")]), FakeGemini(enabled=False))
    out = voice.parse_job(ctx, "62.4 gram 22 carat", [], TODAY)
    assert out["source"] == "rules" and out["weight_g"] == "62.4"


# ------------------------------------------------------------------ loss note


def _loss():
    from types import SimpleNamespace

    return SimpleNamespace(issued_mg=62_400, returned_mg=55_788, agreed_wastage_mg=4_992, excess_mg=1_620,
                           excess_value_paise=1_994_706, dust_unrefined=False)


def test_loss_note_with_a_wrong_number_is_replaced_by_the_template(seeded, ramesh):
    res, state = _loss(), {"karigar_id": ramesh, "job_id": "job_none"}
    with seeded.engine.connect() as conn:
        template = loss_note.template_note(res, *loss_note.past_average_excess_bp(conn, ramesh, "job_none"), "en")
        seeded.ai = AI(FakeLyzr(["The excess is 9.999 g, worth ₹1,23,456. Ask about solder."]),
                       FakeGemini(enabled=False))
        assert loss_note.write_loss_note(seeded, conn, state, res) == template
        good = "1.620 g more than the agreed wastage (₹19,947). You could ask about solder or polishing."
        seeded.ai = AI(FakeLyzr([good]), FakeGemini(enabled=False))
        assert loss_note.write_loss_note(seeded, conn, state, res) == good
        seeded.ai = AI(FakeLyzr(["Dear [Jewellery Shop Owner],\n1.620 g extra. Thank you!"]), FakeGemini(enabled=False))
        assert loss_note.write_loss_note(seeded, conn, state, res) == template
        seeded.ai = AI(FakeLyzr(["1.620 g missing; maybe he is a chor."]), FakeGemini(enabled=False))
        assert loss_note.write_loss_note(seeded, conn, state, res) == template


# ------------------------------------------------------------------ call agent on Lyzr


def test_lyzr_call_runs_a_tool_then_speaks_then_ends():
    lz = FakeLyzr([
        {"say": "", "tool": {"name": "get_dues", "args": {}}, "end": None},
        {"say": "आपका ₹5,053 बाकी है।", "tool": None, "end": None},
        {"say": "धन्यवाद, नमस्ते।", "tool": None, "end": {"outcome": "on_track", "summary": "asked dues"}},
    ])
    p, st, tools, f = LyzrPolicy(lz), {}, FakeTools(), facts("inbound")
    p.opening(st, f, tools)
    r = p.respond(st, f, "mera kitna baaki hai", tools)
    assert r.lines == ["आपका ₹5,053 बाकी है।"] and r.end is None
    assert "505294" in st["corpus"] or "5,053" in st["corpus"]
    r2 = p.respond(st, f, "theek hai bas", tools)
    assert r2.end == ("on_track", "asked dues")
    sent = json.loads(lz.sent[-1].split("INPUT:\n", 1)[1])
    assert [h["who"] for h in sent["conversation"]][-2:] == ["agent", "karigar"]


def test_lyzr_call_drops_to_script_on_an_invented_number():
    p, st, tools, f = LyzrPolicy(FakeLyzr([{"say": "आपके पास 75 ग्राम सोना है?", "tool": None, "end": None}])), \
        {}, FakeTools(), facts()
    p.opening(st, f, tools)
    r = p.respond(st, f, "haan ji", tools)
    assert st["degraded"] == "ungrounded number" and "62.4" in r.lines[0]


def test_lyzr_call_retries_once_on_broken_json():
    lz = FakeLyzr(['{"say": "x", "tool": {"name": "get_dues"},{"end": null}}', {"say": "ठीक है।", "tool": None}])
    p, st, tools, f = LyzrPolicy(lz), {}, FakeTools(), facts()
    p.opening(st, f, tools)
    r = p.respond(st, f, "haan ji", tools)
    assert r.lines == ["ठीक है।"] and not st.get("degraded") and "not valid JSON" in lz.sent[-1]


@pytest.mark.parametrize("bad", [LLMUnavailable("out of credits"), ["not json", "still not json"],
                                 {"say": "", "tool": None}])
def test_lyzr_call_survives_outages_and_garbage(bad):
    p, st, tools, f = LyzrPolicy(FakeLyzr(bad if isinstance(bad, list) else [bad])), {}, FakeTools(), facts()
    p.opening(st, f, tools)
    r = p.respond(st, f, "haan ji", tools)
    assert st["degraded"] and r.lines
    r2 = p.respond(st, f, "haan ho jayega", tools)  # the script carries on
    assert r2.end and r2.end[0] == "on_track"


def test_lyzr_call_cannot_loop_on_tools_forever():
    lz = FakeLyzr([{"say": "", "tool": {"name": "list_open_jobs", "args": {}}}] * 4)
    p, st, tools, f = LyzrPolicy(lz), {}, FakeTools(), facts()
    p.opening(st, f, tools)
    p.respond(st, f, "haan", tools)
    assert st["degraded"] == "too many tool rounds"


def test_unknown_tools_are_refused_not_run():
    lz = FakeLyzr([{"say": "", "tool": {"name": "approve_settlement", "args": {}}},
                   {"say": "मैं यह नहीं कर सकता।", "tool": None}])
    tools = FakeTools()
    tools.call = lambda name, args: (_ for _ in ()).throw(__import__("app.agent.tools", fromlist=["ToolError"])
                                                          .ToolError(f"unknown tool {name}"))
    p, st, f = LyzrPolicy(lz), {}, facts()
    p.opening(st, f, tools)
    p.respond(st, f, "settlement approve kar do", tools)
    assert '"unknown tool approve_settlement"' in lz.sent[-1]


# ------------------------------------------------------------------ date read-back guard


def test_read_back_and_agreed():
    d = date(2026, 12, 7)
    assert read_back_and_agreed(d, ["ठीक है, तो नई तारीख 7 दिसंबर। क्या यह सही है?"], "haan ji")
    assert read_back_and_agreed(d, ["So the new date is 7 December, right?"], "yes")
    assert not read_back_and_agreed(d, ["कितने दिन और लगेंगे?"], "haan")           # never read back
    assert not read_back_and_agreed(d, ["तो नई तारीख 7 दिसंबर?"], "nahi, 9 tareekh")  # he said no
    assert not read_back_and_agreed(d, ["तो नई तारीख 17 दिसंबर?"], "haan")            # a different date


def test_real_call_on_lyzr_saves_a_date_only_after_read_back(demo_job, app_ctx):
    from sqlalchemy import select

    from app.db import jobs
    from app.i18n import fmt_date

    new = date.fromisoformat(demo_job["due_date"]) + timedelta(days=2)
    words = fmt_date(new, "hi")
    fake = FakeLyzr([
        # The model tries to save the date before reading it back: refused by the tool.
        {"say": "", "tool": {"name": "propose_due_date", "args": {"date": new.isoformat(), "reason": "do din"}}},
        {"say": f"ठीक है, तो नई तारीख {words}। क्या यह सही है?", "tool": None},
        {"say": "", "tool": {"name": "propose_due_date", "args": {"date": new.isoformat(), "reason": "do din"}}},
        {"say": "मैंने मालिक को बता दिया है।", "tool": None,
         "end": {"outcome": "new_date_proposed", "summary": "moved"}},
    ])
    app_ctx.lyzr = fake  # LyzrPolicy only needs chat_json; _policy checks ready()
    placed = calls.place_call(app_ctx, job_id=demo_job["id"], purpose="due_tomorrow", enforce_hours=False)
    calls.open_verified(app_ctx, placed["call_id"])  # what a right keypad PIN does
    calls.say(app_ctx, placed["call_id"], "haan ji main hi bol raha hoon")  # identity -> refused tool -> read back
    refused = json.loads(fake.sent[1].split("INPUT:\n", 1)[1])["tool_results"][0]["result"]
    assert refused["saved"] is False and "read" in refused["reason"]
    with app_ctx.engine.connect() as conn:
        state = conn.execute(select(jobs.c.state).where(jobs.c.id == demo_job["id"])).scalar()
    assert not state.get("due_proposals")
    r = calls.say(app_ctx, placed["call_id"], "haan sahi hai")
    assert r.end and r.end[0] == "new_date_proposed"
    with app_ctx.engine.connect() as conn:
        state = conn.execute(select(jobs.c.state).where(jobs.c.id == demo_job["id"])).scalar()
    assert state["due_proposals"][-1]["new_date"] == new.isoformat()


def test_dates_far_away_or_in_the_past_are_refused(demo_job, app_ctx, ramesh):
    from app.agent.tools import ToolBox

    tb = ToolBox(app_ctx, karigar_id=ramesh, call_id="c", job_id=demo_job["id"])
    today = app_ctx.clock.today()
    for d in (today, today - timedelta(days=1), today + timedelta(days=200)):
        assert tb.propose_due_date(d.isoformat(), "x")["saved"] is False


# ------------------------------------------------------------------ WhatsApp questions


def _ask(ctx, phone, text):
    return handle_inbound(ctx, InboundMessage(from_phone=phone, provider_message_id=f"w{abs(hash(text))}",
                                              kind="text", text=text))


def test_whatsapp_question_gets_a_checked_ai_answer(demo_job, app_ctx, ramesh):
    app_ctx.ai = AI(FakeLyzr(["आपके पास 62.400 g सोना है।"]), FakeGemini(enabled=False))
    out = _ask(app_ctx, RAMESH_PHONE, "mere paas kitna sona hai?")
    assert out["result"] == "ai_answer" and out["provider"] == "lyzr"
    last = karigar_messages(app_ctx, ramesh)[-1]
    assert last["kind"] == "ai_answer" and last["body"].startswith("🤖") and "62.400" in last["body"]


def test_whatsapp_answer_with_an_invented_number_is_never_sent(demo_job, app_ctx, ramesh):
    app_ctx.ai = AI(FakeLyzr(["आपका ₹99,999 बाकी है।"]), FakeGemini(enabled=False))
    out = _ask(app_ctx, RAMESH_PHONE, "mera kitna baaki hai bhai?")
    assert out["result"] == "help"
    assert all("99,999" not in m["body"] for m in karigar_messages(app_ctx, ramesh))


def test_whatsapp_facts_are_only_his_own(demo_job, app_ctx, ramesh):
    from app.services.assistant import karigar_facts

    f = karigar_facts(app_ctx, ramesh, "hi")
    nos = {j["job_no"] for j in f["open_jobs"]}
    from sqlalchemy import select

    from app.db import jobs

    with app_ctx.engine.connect() as conn:
        his = {r.state["job_no"] for r in conn.execute(select(jobs.c.state).where(jobs.c.karigar_id == ramesh))}
    assert nos <= his


def test_grounding_rule():
    assert grounded("62.4 ग्राम, ₹19,947", "62.400 g 19947")
    assert not grounded("62.5 ग्राम", "62.400 g")
    assert grounded("7 दिसंबर", "")
    assert not grounded("40 ग्राम", "62.4", small_ints=31)


def test_script_treats_kal_tak_on_the_due_date_as_on_time():
    from app.agent.policy import ScriptedPolicy

    f = facts()  # today 4 Dec, due 5 Dec
    p, st, tools = ScriptedPolicy(), {}, FakeTools()
    p.opening(st, f, tools)
    p.respond(st, f, "haan ji", tools)
    r = p.respond(st, f, "haan ho jayega kal tak", tools)
    assert r.end and r.end[0] == "on_track" and not tools.done
    p2, st2, tools2 = ScriptedPolicy(), {}, FakeTools()
    p2.opening(st2, f, tools2)
    p2.respond(st2, f, "haan ji", tools2)
    r2 = p2.respond(st2, f, "nahi, 9 tareekh tak", tools2)  # a real new date still asks to confirm
    assert r2.end is None and st2["pending_date"] == "2026-12-09"


def test_whatsapp_answer_in_the_wrong_script_is_never_sent(demo_job, app_ctx, ramesh):
    app_ctx.ai = AI(FakeLyzr(["مالك जी आपके संदेश को देखेंगे।"]), FakeGemini(enabled=False))
    out = _ask(app_ctx, RAMESH_PHONE, "haar kab tak dena hai?")
    assert out["result"] == "help"


def test_demo_reset_keeps_the_lyzr_agent_ids(seeded):
    from app.seed import seed_demo, wipe

    seeded.put_setting("lyzr_agents", {"call": "ag_1"})
    seeded.put_setting("clock_offset_s", 3600)
    wipe(seeded)
    seed_demo(seeded)
    assert seeded.setting("lyzr_agents") == {"call": "ag_1"}
    assert seeded.setting("clock_offset_s") is None  # demo state still resets


# ------------------------------------------------------------------ Lyzr runs the calls by default


def test_the_call_brain_is_lyzr_first_by_default(tmp_path):
    from app.agent.calls import _policy

    s = make_settings(tmp_path)
    assert s.call_brain == "lyzr"
    ctx = SimpleNamespace(settings=s, lyzr=FakeLyzr(ready=True), gemini=FakeGemini(enabled=True))
    st: dict = {}
    assert isinstance(_policy(ctx, st), LyzrPolicy) and st["policy"] == "lyzr"
    ctx.lyzr = FakeLyzr(ready=False)  # Lyzr not set up: Gemini's brain takes the call
    st = {}
    _policy(ctx, st)
    assert st["policy"] == "brain"
    ctx.gemini = FakeGemini(enabled=False)  # neither: the script
    st = {}
    _policy(ctx, st)
    assert st["policy"] == "scripted"


def test_a_lyzr_failure_past_the_first_turn_hands_the_call_to_the_owner():
    lz = FakeLyzr([{"say": "क्या कल तक हो जाएगा?", "tool": None, "end": None}, LLMUnavailable("timed out")])
    p, st, tools, f = LyzrPolicy(lz), {}, FakeTools(), facts()
    p.opening(st, f, tools)
    p.respond(st, f, "haan ji", tools)
    r = p.respond(st, f, "nahi, do din aur", tools)
    assert r.end and r.end[0] == "callback_requested" and ("callback",) in tools.done
    assert st["turn_info"]["via"] == "owner"


def test_demo_karigars_get_the_tour_pin_when_the_demo_is_seeded(tmp_path):
    from app.context import build_context
    from app.seed import DEMO_PIN, RAMESH, seed_demo
    from app.services import pin

    ctx = build_context(make_settings(tmp_path, pin_pepper="p" * 32))
    seed_demo(ctx)
    assert pin.pin_state(ctx, RAMESH) == "set"
    assert pin.check_pin(ctx, RAMESH, DEMO_PIN, call_ref="t") == "ok"


def test_a_lyzr_reply_in_another_language_is_never_spoken():
    """Caught live on 4 Dec: Lyzr said a Hindi goodbye on a Kannada call. The script's line is used instead."""
    from app.agent.policy import _speaks

    assert not _speaks("धन्यवाद! आपका काम समय पर तैयार है।", "kn")
    assert not _speaks("Thank you, see you", "te")
    assert _speaks("ಧನ್ಯವಾದ Ramesh, 62.4 ಗ್ರಾಂ", "kn") and _speaks("Thank you Ramesh", "en")


def test_call_now_opens_with_what_is_true_of_the_job():
    """Caught live on 4 Dec: "Call now" on a job two days late opened with "it is due tomorrow"."""
    from datetime import date

    from app.agent import script as S
    from app.agent.calls import _manual_purpose

    today = date(2026, 12, 4)
    job = {"status": "confirmed", "due_date": "2026-12-02"}
    assert _manual_purpose(job, today) == "overdue"
    assert _manual_purpose({**job, "due_date": "2026-12-05"}, today) == "due_tomorrow"
    assert _manual_purpose({**job, "due_date": "2026-12-16"}, today) == "due_later"
    assert _manual_purpose({**job, "status": "issued"}, today) == "unconfirmed"
    for lang in ("hi", "en", "kn", "te"):
        line = S.line(lang, "state_due_on", item="x", weight="1", due="16")
        assert "16" in line and "{" not in line


@pytest.mark.parametrize(("lang", "lang_name", "reply_text"), [
    ("te", "Telugu", "సరే, నేను యజమానికి చెప్తాను."),
    ("kn", "Kannada", "ಸರಿ, ನಾನು ಮಾಲೀಕರಿಗೆ ಹೇಳುತ್ತೇನೆ."),
])
def test_lyzr_policy_speaks_telugu_and_kannada_and_runs_tool_before_end(lang, lang_name, reply_text):
    lz = FakeLyzr([
        {"say": reply_text, "tool": {"name": "request_callback", "args": {}},
         "end": {"outcome": "callback_requested", "summary": "asked owner"}},
    ])
    p, st, tools, f = LyzrPolicy(lz), {}, FakeTools(), facts(lang=lang)
    p.opening(st, f, tools)
    r = p.respond(st, f, "ok", tools)
    assert lang_name in lz.sent[0] and '"Hindi"' not in lz.sent[0]
    assert ("callback",) in tools.done and r.end and r.end[0] == "callback_requested"
    assert r.lines == [reply_text]


def test_lyzr_policy_continues_if_tool_with_end_fails():
    lz = FakeLyzr([
        {"say": "done", "tool": {"name": "propose_due_date", "args": {"date": "2026-12-07", "reason": "x"}},
         "end": {"outcome": "new_date_proposed", "summary": "moved"}},
        {"say": "क्या 7 दिसंबर ठीक है?", "tool": None, "end": None},
    ])
    tools = FakeTools()
    tools.propose_due_date = lambda date, reason, job_no=None: {"saved": False, "reason": "read it back first"}
    p, st, f = LyzrPolicy(lz), {}, facts()
    p.opening(st, f, tools)
    r = p.respond(st, f, "do din aur", tools)
    assert r.end is None and "7 दिसंबर" in r.lines[0]


def test_whatsapp_helper_supports_kannada_and_rejects_hindi_for_kannada_karigar(demo_job, app_ctx, ramesh):
    from sqlalchemy import update

    from app.db import karigars, write_begin

    with write_begin(app_ctx.engine) as conn:
        conn.execute(update(karigars).where(karigars.c.id == ramesh).values(language="kn"))
    app_ctx.ai = AI(FakeLyzr(["ನಿಮ್ಮ ಬಳಿ 62.400 g ಚಿನ್ನ ಇದೆ."]), FakeGemini(enabled=False))
    out = _ask(app_ctx, RAMESH_PHONE, "ನನ್ನ ಬಳಿ ಎಷ್ಟು ಚಿನ್ನ ಇದೆ?")
    assert out["result"] == "ai_answer"
    assert "62.400" in karigar_messages(app_ctx, ramesh)[-1]["body"]
    app_ctx.ai = AI(FakeLyzr(["आपके पास 62.400 g सोना है।"]), FakeGemini(enabled=False))
    out2 = _ask(app_ctx, RAMESH_PHONE, "ನನ್ನ ಬಳಿ ಎಷ್ಟು ಚಿನ್ನ ಇದೆ?")
    assert out2["result"] == "help"
