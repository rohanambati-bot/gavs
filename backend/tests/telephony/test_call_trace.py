"""The per-call trace: ordered, timestamped steps stored on the call row and shown on the job's call detail.
It records which prompt played and from where, the phase, the PIN result and the brain per turn, and the outcome.
It never holds a digit, a PIN or a setup code."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.agent import calls as agent_calls
from app.agent import trace
from app.context import build_context
from app.helpline.prompts import Audio
from app.helpline.service import make_outbound_session
from app.main import create_app
from app.seed import DEMO_SHOP_ID, RAMESH, demo_job_defaults, seed_demo
from app.services import jobs as cmd
from app.services import pin
from app.telephony import bridge as bridge_mod
from app.telephony.bridge import Bridge
from tests.conftest import make_settings
from tests.telephony.conftest import fx
from tests.telephony.test_bridge import WS, Prov, dtmf

PIN, WRONG = "7391", "2468"


@pytest.fixture(autouse=True)
def fast_idle(monkeypatch):
    monkeypatch.setattr(bridge_mod, "IDLE_S", 0.02)


@pytest.fixture
def tctx(tmp_path):
    ctx = build_context(make_settings(tmp_path, pin_pepper="test-pepper-0123456789abcdef", call_brain="script"))
    seed_demo(ctx, demo_pins=False, second_shop=False)
    pin.set_pin(ctx, RAMESH, PIN, call_ref="setup")
    ctx.put_setting(f"lang_chosen:{RAMESH}", True)  # he chose a language before: no menu
    job = cmd.issue_job(ctx, shop_id=DEMO_SHOP_ID, **demo_job_defaults(ctx.clock.today()))
    ctx.call = agent_calls.place_call(ctx, job_id=job.job["job_id"], purpose="due_tomorrow", enforce_hours=False)
    ctx.job_id = job.job["job_id"]
    return ctx


def audio(key, vars_, lang):
    return Audio(b"\xff" * 160, "live_sarvam" if key == "lang_hint" else "cached")


async def call(ctx, keys):
    call_id = ctx.call["call_id"]
    session = make_outbound_session(ctx, call_id, now=ctx.clock.local_now)
    bridge = Bridge(ctx, WS([fx("start.json"), *[dtmf(k) for k in keys]], linger=0.3), Prov(), call_id=call_id,
                    session=session, prompt_audio=audio)
    await bridge.run()
    return agent_calls._load(ctx, call_id)


def kinds(row):
    return [s["kind"] for s in row["trace"]]


async def test_a_good_call_leaves_phases_prompts_with_sources_pin_result_brain_and_outcome(tctx):
    row = await call(tctx, ["1", *PIN, "#"])
    steps = row["trace"]
    phases = [s["phase"] for s in steps if s["kind"] == "phase"]
    assert {"identity", "pin", "agent"} <= set(phases)
    assert phases.index("identity") < phases.index("pin") < phases.index("agent")
    prompts = [(s["key"], s["source"]) for s in steps if s["kind"] == "prompt"]
    assert ("lang_hint", "live_sarvam") in prompts and ("enter_pin", "cached") in prompts
    assert [s for s in steps if s["kind"] == "pin"] == [
        {"t": s["t"], "kind": "pin", "what": "enter_pin", "result": "ok"} for s in steps if s["kind"] == "pin"]
    assert any(s["kind"] == "pin" and s["result"] == "ok" for s in steps)
    brain = [s for s in steps if s["kind"] == "brain"]
    assert brain and brain[0]["via"] == "opening" and isinstance(brain[0]["ms"], int)
    assert steps[0]["t"] <= steps[-1]["t"]  # in order
    assert "agent_line" in [p[0] for p in prompts]  # the agent's speech is traced by key, not by text


async def test_wrong_pins_are_traced_with_tries_left_and_the_lockout_ends_the_call(tctx):
    row = await call(tctx, ["1", *WRONG, "#", *WRONG, "#", *WRONG, "#"])
    pins = [(s["result"], s.get("tries_left")) for s in row["trace"] if s["kind"] == "pin"]
    assert pins == [("wrong", 2), ("wrong", 1), ("locked", None)]
    assert any(s["kind"] == "hangup" and s["reason"] == "locked" for s in row["trace"])
    assert "agent" not in [s.get("phase") for s in row["trace"]]
    assert any(s["kind"] == "outcome" for s in row["trace"])


async def test_no_digit_pin_or_setup_code_is_ever_stored_in_the_trace(tctx):
    row = await call(tctx, ["1", *WRONG, "#", *PIN, "#"])
    body = json.dumps([{k: v for k, v in s.items() if k != "t"} for s in row["trace"]])  # timestamps are digits too
    for secret in (PIN, WRONG, "7", "2468"):
        assert secret not in body.replace("agent_line", "")  # a single digit would show a pressed key
    assert not any(k in body for k in ("digit", "dtmf"))
    # and structurally: only the whitelisted kinds and keys can be written at all
    assert trace.make_step("t", "pin", what="enter_pin", result="ok", digits="7391", pin="7391") == {
        "t": "t", "kind": "pin", "what": "enter_pin", "result": "ok"}
    assert trace.make_step("t", "keys", digits="7391") is None
    assert trace.make_step("t", "pin", what="enter_pin", result="7391") is None  # a result is never free text


def test_the_owner_sees_the_trace_on_the_jobs_call_detail_and_on_the_call(tctx):
    call_id = tctx.call["call_id"]
    trace.add(tctx, call_id, "phase", phase="pin")
    trace.add(tctx, call_id, "pin", what="enter_pin", result="wrong", tries_left=2)
    with TestClient(create_app(tctx.settings, ctx=tctx)) as client:
        client.post("/api/auth/login", json={"shop_id": DEMO_SHOP_ID, "passcode": "2026"})
        detail = client.get(f"/api/jobs/{tctx.job_id}").json()
        one = client.get(f"/api/calls/{call_id}").json()
    mine = next(c for c in detail["calls"] if c["id"] == call_id)
    assert [s["kind"] for s in mine["trace"]] == ["phase", "pin"]
    assert [s["kind"] for s in one["trace"]] == ["phase", "pin"] and one["job"] is None  # before the PIN: trace only


async def test_a_turn_through_the_brain_records_which_model_answered_and_how_long(tctx):
    # the policy chain is exercised in tests/unit; here the call row proves the step lands with a latency
    call_id = tctx.call["call_id"]
    agent_calls.open_verified(tctx, call_id)
    agent_calls.say(tctx, call_id, "haan ji, kal tak ho jayega")
    brain = [s for s in agent_calls._load(tctx, call_id)["trace"] if s["kind"] == "brain"]
    assert [b["via"] for b in brain] == ["opening", "script"] and all(b["ms"] >= 0 for b in brain)
