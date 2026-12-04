"""PLAN tests 20-22: hashing, setup codes, lockout, and that no secret reaches the record."""

from __future__ import annotations

import json
from datetime import datetime

import pytest
from sqlalchemy import select

from app.db import events, karigars, pin_setup_codes
from app.services import ledger, pin
from tests.conftest import make_settings

PIN = "4821"
CALL = "call-abc"


def _row(ctx, kid):
    with ctx.engine.connect() as c:
        return dict(c.execute(select(karigars).where(karigars.c.id == kid)).mappings().one())


def _events(ctx, type_):
    with ctx.engine.connect() as c:
        return [dict(r) for r in c.execute(select(events).where(events.c.type == type_).order_by(events.c.seq)).mappings()]


def _with_pin(ctx, shop_id, kid, p=PIN):
    code, _ = pin.issue_setup_code(ctx, shop_id, kid)
    assert pin.redeem_setup_code(ctx, kid, code, call_ref=CALL) == "ok"
    pin.set_pin(ctx, kid, p, call_ref=CALL)


def test_pin_hash_verifies_and_salt_differs(seeded, shop_id, ramesh):
    with seeded.engine.connect() as c:
        other = c.execute(select(karigars.c.id).where(karigars.c.id != ramesh)).scalars().first()
    _with_pin(seeded, shop_id, ramesh)
    _with_pin(seeded, shop_id, other)
    a, b = _row(seeded, ramesh), _row(seeded, other)
    assert a["pin_salt"] != b["pin_salt"] and a["pin_hash"] != b["pin_hash"]  # same PIN, different salt
    assert len(a["pin_hash"]) == 64 and PIN not in a["pin_hash"]
    assert pin.pin_state(seeded, ramesh) == "set"
    assert pin.check_pin(seeded, ramesh, PIN, call_ref=CALL) == "ok"
    assert pin.check_pin(seeded, ramesh, "0000", call_ref=CALL) == "wrong"


def test_pin_must_be_four_digits(seeded, shop_id, ramesh):
    for bad in ("123", "12345", "abcd", "12 4", "١٢٣٤"):
        with pytest.raises(ValueError):
            pin.set_pin(seeded, ramesh, bad, call_ref=CALL)
    seeded.clock.set_offset(0)
    assert pin.check_pin(seeded, ramesh, "12345", call_ref=CALL) == "wrong"  # bad format counts as a wrong try


def test_pepper_missing_blocks_hashing(tmp_path, ramesh):
    from app.context import build_context
    from app.seed import seed_demo

    ctx = build_context(make_settings(tmp_path))  # no pepper
    seed_demo(ctx, demo_pins=False, second_shop=False)
    with pytest.raises(pin.PepperMissing) as exc:
        pin.set_pin(ctx, ramesh, PIN, call_ref=CALL)
    assert "test-pepper" not in str(exc.value)
    with pytest.raises(pin.PepperMissing):
        pin.check_pin(ctx, ramesh, PIN, call_ref=CALL)


def test_setup_code_single_use_and_hashed(seeded, shop_id, ramesh):
    code, expires = pin.issue_setup_code(seeded, shop_id, ramesh)
    assert len(code) == 6 and code.isdigit()
    with seeded.engine.connect() as c:
        rows = c.execute(select(pin_setup_codes)).mappings().all()
    assert len(rows) == 1 and rows[0]["code_hash"] != code and code not in json.dumps([dict(r) for r in rows])
    assert pin.redeem_setup_code(seeded, ramesh, code, call_ref=CALL) == "ok"
    pin.set_pin(seeded, ramesh, PIN, call_ref=CALL)
    assert pin.redeem_setup_code(seeded, ramesh, code, call_ref=CALL) == "wrong"  # used up once the PIN is saved
    assert _events(seeded, "helpline_lockout") == [] and expires


def test_setup_code_survives_a_call_that_drops_before_the_pin_is_saved(seeded, shop_id, ramesh):
    code, _ = pin.issue_setup_code(seeded, shop_id, ramesh)
    assert pin.redeem_setup_code(seeded, ramesh, code, call_ref="call-1") == "ok"  # ...then the line drops
    assert pin.redeem_setup_code(seeded, ramesh, code, call_ref="call-2") == "ok"  # the same code still works
    assert pin.pin_state(seeded, ramesh) == "unset"
    seeded.clock.set_offset(25 * 3600)  # but only until it expires
    assert pin.redeem_setup_code(seeded, ramesh, code, call_ref="call-3") == "wrong"


def test_new_code_voids_old_and_expiry(seeded, shop_id, ramesh):
    old, _ = pin.issue_setup_code(seeded, shop_id, ramesh)
    new, _ = pin.issue_setup_code(seeded, shop_id, ramesh)
    if old != new:
        assert pin.redeem_setup_code(seeded, ramesh, old, call_ref=CALL) == "wrong"
    seeded.clock.set_offset(25 * 3600)
    assert pin.redeem_setup_code(seeded, ramesh, new, call_ref=CALL) == "wrong"  # expired


def test_issue_writes_no_event(seeded, shop_id, ramesh):
    with seeded.engine.connect() as c:
        before = c.execute(select(events.c.seq)).all()
    pin.issue_setup_code(seeded, shop_id, ramesh)
    with seeded.engine.connect() as c:
        assert c.execute(select(events.c.seq)).all() == before


def test_lockout_after_three_wrong_and_unlock(seeded, shop_id, ramesh):
    _with_pin(seeded, shop_id, ramesh)
    assert [pin.check_pin(seeded, ramesh, "0000", call_ref=CALL) for _ in range(3)] == ["wrong", "wrong", "locked"]
    assert len(_events(seeded, "helpline_lockout")) == 1
    ev = _events(seeded, "helpline_lockout")[0]
    assert ev["actor"] == "system" and ev["channel"] == "keypad" and set(ev["payload"]) == {"call_ref", "until"}
    assert pin.pin_state(seeded, ramesh) == "locked"
    assert isinstance(pin.locked_until(seeded, ramesh), datetime)
    assert pin.check_pin(seeded, ramesh, PIN, call_ref=CALL) == "locked"  # right PIN still refused
    assert len(_events(seeded, "helpline_lockout")) == 1  # no second event while locked
    seeded.clock.set_offset(14 * 60)
    assert pin.pin_state(seeded, ramesh) == "locked"
    seeded.clock.set_offset(16 * 60)
    assert pin.pin_state(seeded, ramesh) == "set" and pin.locked_until(seeded, ramesh) is None
    assert pin.check_pin(seeded, ramesh, PIN, call_ref=CALL) == "ok"
    assert _row(seeded, ramesh)["failed_pin_attempts"] == 0


def test_success_resets_counter(seeded, shop_id, ramesh):
    _with_pin(seeded, shop_id, ramesh)
    pin.check_pin(seeded, ramesh, "0000", call_ref=CALL)
    pin.check_pin(seeded, ramesh, "0000", call_ref=CALL)
    assert pin.check_pin(seeded, ramesh, PIN, call_ref=CALL) == "ok"
    assert [pin.check_pin(seeded, ramesh, "0000", call_ref=CALL) for _ in range(2)] == ["wrong", "wrong"]


def test_wrong_setup_codes_share_counter(seeded, shop_id, ramesh):
    pin.issue_setup_code(seeded, shop_id, ramesh)
    res = [pin.redeem_setup_code(seeded, ramesh, "000000", call_ref=CALL) for _ in range(3)]
    assert res[-1] == "locked" and len(_events(seeded, "helpline_lockout")) == 1
    assert pin.redeem_setup_code(seeded, ramesh, "000000", call_ref=CALL) == "locked"


def test_no_secret_in_any_event_and_chain_ok(seeded, shop_id, ramesh):
    code, _ = pin.issue_setup_code(seeded, shop_id, ramesh)
    assert pin.redeem_setup_code(seeded, ramesh, code, call_ref=CALL) == "ok"
    pin.set_pin(seeded, ramesh, PIN, call_ref=CALL)
    pin.record_signin(seeded, ramesh, call_ref=CALL, first_time=True)
    for _ in range(3):
        pin.check_pin(seeded, ramesh, "9999", call_ref=CALL)
    code2, _ = pin.reset_pin(seeded, shop_id, ramesh)
    k = _row(seeded, ramesh)
    with seeded.engine.connect() as c:
        dump = json.dumps([dict(r) for r in c.execute(select(events)).mappings()], default=str)
    for secret in (PIN, code, code2, "9999", k["pin_salt"] or "-", k["pin_hash"] or "-"):
        assert f'"{secret}"' not in dump
    assert ledger.verify(seeded, shop_id)["ok"]
    types = [e["type"] for e in _events(seeded, "helpline_signin") + _events(seeded, "helpline_pin_set")]
    assert sorted(types) == ["helpline_pin_set", "helpline_signin"]


def test_unknown_karigar_raises(seeded):
    from app.services.directory import DirectoryError

    with pytest.raises(DirectoryError):
        pin.check_pin(seeded, "nope", PIN, call_ref=CALL)
