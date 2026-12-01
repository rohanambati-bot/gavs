"""PLAN test 23: owner endpoints, summary flags, erasure, and the reset in the hash chain."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.db import events, karigars, pin_setup_codes, shops
from app.services import ledger, pin

SETUP = "/api/karigars/{}/pin-setup-code"
RESET = "/api/karigars/{}/pin-reset"


@pytest.mark.parametrize("path", [SETUP, RESET])
def test_need_login(anon, ramesh, path):
    assert anon.post(path.format(ramesh)).status_code == 401


@pytest.mark.parametrize("path", [SETUP, RESET])
def test_unknown_or_other_shop_karigar_404(owner, app_ctx, path):
    assert owner.post(path.format("kar_nope")).status_code == 404
    with app_ctx.engine.begin() as c:
        c.execute(shops.insert().values(id="shop_other", name="Other", language="en", passcode_hash="x",
                                        loss_tolerance_mg=20, created_at="2026-01-01"))
        c.execute(karigars.insert().values(id="kar_other", shop_id="shop_other", language="hi",
                                           created_at="2026-01-01"))
    assert owner.post(path.format("kar_other")).status_code == 404


def test_code_shown_once_and_stored_hashed(owner, app_ctx, ramesh):
    r = owner.post(SETUP.format(ramesh))
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"code", "expires_at"} and len(body["code"]) == 6
    with app_ctx.engine.connect() as c:
        hashes = c.execute(select(pin_setup_codes.c.code_hash)).scalars().all()
    assert body["code"] not in hashes
    assert pin.redeem_setup_code(app_ctx, ramesh, body["code"], call_ref="c") == "ok"
    d = owner.get(f"/api/karigars/{ramesh}").json()
    assert body["code"] not in str(d) and "pin_hash" not in d and "pin_salt" not in d


def test_reset_clears_pin_and_lock_and_is_in_chain(owner, app_ctx, shop_id, ramesh):
    code, _ = pin.issue_setup_code(app_ctx, shop_id, ramesh)
    pin.redeem_setup_code(app_ctx, ramesh, code, call_ref="c")
    pin.set_pin(app_ctx, ramesh, "1234", call_ref="c")
    s = owner.get(f"/api/karigars/{ramesh}").json()
    assert s["pin_set"] is True and s["pin_locked"] is False
    for _ in range(3):
        pin.check_pin(app_ctx, ramesh, "0000", call_ref="c")
    assert owner.get(f"/api/karigars/{ramesh}").json()["pin_locked"] is True

    r = owner.post(RESET.format(ramesh))
    assert r.status_code == 200 and set(r.json()) == {"code", "expires_at"}
    s = owner.get(f"/api/karigars/{ramesh}").json()
    assert s["pin_set"] is False and s["pin_locked"] is False
    assert pin.pin_state(app_ctx, ramesh) == "unset"
    assert pin.redeem_setup_code(app_ctx, ramesh, r.json()["code"], call_ref="c") == "ok"

    with app_ctx.engine.connect() as c:
        ev = c.execute(select(events).where(events.c.type == "helpline_pin_reset")).mappings().all()
    assert len(ev) == 1 and ev[0]["actor"] == "owner" and ev[0]["channel"] == "web"
    assert ev[0]["job_id"] is None and ev[0]["karigar_id"] == ramesh and ev[0]["payload"] == {}
    assert ledger.verify(app_ctx, shop_id)["ok"]


def test_erasure_clears_pin_fields_and_codes(owner, app_ctx, shop_id, ramesh):
    code, _ = pin.issue_setup_code(app_ctx, shop_id, ramesh)
    pin.redeem_setup_code(app_ctx, ramesh, code, call_ref="c")
    pin.set_pin(app_ctx, ramesh, "1234", call_ref="c")
    pin.issue_setup_code(app_ctx, shop_id, ramesh)
    r = owner.delete(f"/api/karigars/{ramesh}/personal-data")
    assert r.status_code == 200 and r.json()["chain"] is True
    with app_ctx.engine.connect() as c:
        k = c.execute(select(karigars).where(karigars.c.id == ramesh)).mappings().one()
        assert not any(k[f] for f in ("pin_hash", "pin_salt", "pin_set_at", "locked_until"))
        assert k["failed_pin_attempts"] == 0
        assert c.execute(select(pin_setup_codes).where(pin_setup_codes.c.karigar_id == ramesh)).first() is None
    assert owner.post(SETUP.format(ramesh)).status_code == 404  # erased karigar gets no new code
