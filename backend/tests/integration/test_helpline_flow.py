"""A whole helpline call on the real code (no fakes except the clock offset): unknown number, setup,
three wrong PINs, lockout, sign-in, every menu key, hand-off. Then the record must still verify and
no secret may appear anywhere it should not (PLAN tests 26 and 27)."""

from __future__ import annotations

import json
import logging
import re

import httpx
import pytest
from sqlalchemy import select

from app.config import Settings
from app.context import build_context
from app.db import calls, events, jobs, messages
from app.helpline.machine import ENTRY_LENGTH
from app.helpline.ports import HandOff, Hangup, Say
from app.helpline.service import make_session
from app.seed import DEMO_SHOP_ID, RAMESH, seed_demo
from app.services import jobs as cmd
from app.services import ledger, pin
from app.services.store import rebuild_job_state
from tests.conftest import make_settings, next_fifth

PIN, WRONG, CODE = "7391", "2468", "483920"


def keys(outs):
    return [o.key for o in outs if isinstance(o, Say)]


def press(session, digits: str):
    """Digits typed on the keypad; a PIN or setup code is ended with # (what the prompt asks for)."""
    out = []
    for d in digits + ("#" if session.state in ENTRY_LENGTH and digits.isdigit() else ""):
        out += session.on_digit(d)
    return out


@pytest.fixture
def hctx(tmp_path):
    ctx = build_context(make_settings(tmp_path, pin_pepper="test-pepper-0123456789abcdef"))
    seed_demo(ctx, demo_pins=False, second_shop=False)
    return ctx


@pytest.fixture
def two_jobs(hctx):
    due = next_fifth(hctx.clock.today())

    def new():
        return cmd.issue_job(hctx, shop_id=DEMO_SHOP_ID, karigar_id=RAMESH, item="haar", karat=22, gross_mg=62400,
                             wastage_bp=800, labour_paise=2500000, due_date=due).job

    ready_job, parchi_job = new(), new()
    cmd.karigar_confirm(hctx, job_id=ready_job["job_id"], version_seq=None, channel="whatsapp", karigar_id=RAMESH)
    return ready_job, parchi_job


def test_full_call_walk_keeps_the_record_valid_and_secret_free(hctx, two_jobs, caplog, monkeypatch):
    ready_job, parchi_job = two_jobs
    sent = []
    real_send = httpx.Client.send

    def spy(self, request, **kw):
        sent.append(request.content.decode(errors="ignore"))
        raise httpx.ConnectError("no network in tests")

    monkeypatch.setattr(httpx.Client, "send", spy)
    caplog.set_level(logging.DEBUG)
    now = hctx.clock.local_now

    # unknown number: polite message, hang up
    s = make_session(hctx, from_phone="+919999999999", call_ref="call-unknown", now=now)
    outs = s.on_start()
    assert keys(outs) == ["unknown_caller"] and isinstance(outs[-1], Hangup)

    # first time: setup code, new PIN, repeat
    code, _ = pin.issue_setup_code(hctx, DEMO_SHOP_ID, RAMESH)
    s = make_session(hctx, from_phone="+999 00000 014", call_ref="call-setup", now=now)
    first = s.on_start()
    assert keys(first)[:2] == ["lang_greet", "lang_option"] and keys(first).count("lang_option") == 4  # the menu
    press(s, "2")  # Hindi
    assert s.k and s.lang == "hi" and s.state == "identity"
    press(s, "1")  # yes, that is me
    outs = press(s, code) + press(s, PIN) + press(s, PIN)
    assert "pin_saved" in keys(outs) and keys(outs)[-1] == "menu"
    assert pin.pin_state(hctx, RAMESH) == "set"

    # wrong PIN three times: lockout, hang up
    s = make_session(hctx, from_phone="+999 00000 014", call_ref="call-wrong", now=now)
    again = s.on_start()
    assert "lang_option" not in keys(again) and "lang_hint" in keys(again)  # he chose before: no menu, a hint
    press(s, "1")
    outs = press(s, WRONG) + press(s, WRONG) + press(s, WRONG)
    assert isinstance(outs[-1], Hangup) and "locked" in keys(outs)
    assert pin.pin_state(hctx, RAMESH) == "locked"
    s = make_session(hctx, from_phone="+999 00000 014", call_ref="call-locked", now=now)
    outs = s.on_start()
    assert keys(outs) == ["locked"] and isinstance(outs[-1], Hangup)  # no PIN prompt while locked

    # the lock only blocks the helpline: the same karigar can still confirm elsewhere
    hctx.clock.set_offset(16 * 60)
    assert pin.pin_state(hctx, RAMESH) == "set"

    # correct PIN, then every menu key
    s = make_session(hctx, from_phone="+999 00000 014", call_ref="call-main", now=now)
    s.on_start()
    press(s, "1")
    assert keys(press(s, PIN))[-1] == "menu"
    assert "job_line" in keys(press(s, "1"))
    assert any(k.startswith("dues") for k in keys(press(s, "2")))
    outs = press(s, f"3{ready_job['job_no']}#")
    assert keys(outs)[-1] == "readback_ready"
    outs = press(s, "1")
    assert keys(outs)[0] == "done_ready"
    outs = press(s, f"4{parchi_job['job_no']}#")
    assert keys(outs)[-1] == "readback_parchi"
    press(s, "1")
    outs = press(s, "9")
    assert isinstance(outs[-1], HandOff) and s.mode == "ai"
    assert press(s, "1") == []  # digits are ignored after the hand-off

    # --- what is now in the record
    with hctx.engine.connect() as conn:
        rows = [dict(r) for r in conn.execute(select(events).order_by(events.c.seq)).mappings()]
        keypad = [r for r in rows if r["channel"] == "keypad"]
        types = [r["type"] for r in keypad]
        for t in ("helpline_pin_set", "helpline_signin", "helpline_lockout", "karigar_marked_ready",
                  "karigar_confirmed"):
            assert t in types, t
        assert {r["type"]: r["actor"] for r in keypad}["helpline_lockout"] == "system"
        assert [r["job_id"] for r in keypad if r["type"].startswith("helpline_")] == [None] * 4
        states = {r.id: r.state for r in conn.execute(select(jobs.c.id, jobs.c.state)).all()}
        for job_id, stored in states.items():
            fresh = rebuild_job_state(conn, job_id)
            assert fresh == stored
        # nothing about gold or money changed: only the confirm and the ready mark
        ready_state = states[ready_job["job_id"]]
        assert ready_state["status"] == "confirmed" and len(ready_state["ready_marks"]) == 1
        assert states[parchi_job["job_id"]]["status"] == "confirmed"
        call_rows = [dict(r) for r in conn.execute(select(calls)).mappings()]
        msg_rows = [dict(r) for r in conn.execute(select(messages)).mappings()]
    assert ledger.verify(hctx, DEMO_SHOP_ID)["ok"] is True
    assert any(c["direction"] == "inbound" and c["state"] is not None for c in call_rows)

    # --- secrets: PIN, wrong PIN and setup code are nowhere they should not be
    def has(secret: str, text: str) -> bool:
        return re.search(rf"(?<![0-9a-f]){secret}(?![0-9a-f])", text) is not None

    surfaces = {
        "log": "\n".join(r.getMessage() for r in caplog.records),
        "events": json.dumps([r["payload"] for r in rows], default=str),
        "calls": json.dumps([[c["transcript"], c["state"], c["outcome"], c["summary"]] for c in call_rows],
                            default=str),
        "messages": json.dumps([m["body"] for m in msg_rows]),
        "requests": "\n".join(sent),
    }
    for secret in (PIN, WRONG, code, CODE):
        for name, text in surfaces.items():
            assert not has(secret, text), f"{secret[:1]}*** leaked into {name}"
    assert sent == []  # a keypad call makes no outside request at all
    assert real_send is not None


def test_helpline_refuses_to_start_without_a_pepper(tmp_path):
    from app.helpline.ports import HelplineDisabled

    ctx = build_context(Settings(_env_file=None, **{**make_settings(tmp_path).model_dump(), "pin_pepper": None}))
    with pytest.raises(HelplineDisabled):
        make_session(ctx, from_phone="+999 00000 014", call_ref="c", now=ctx.clock.local_now)
