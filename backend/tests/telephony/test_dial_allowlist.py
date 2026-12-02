"""Vobiz may only ring numbers on VOBIZ_DIAL_ALLOWLIST. Found when the scheduler rang a seeded demo number that
looked like a real Indian mobile. Demo numbers are now in an unassigned country code, and the scheduler is off by default."""

from __future__ import annotations

import logging

import pytest
from sqlalchemy import select

from app.agent import calls as agent_calls
from app.config import Settings
from app.db import calls as calls_table
from app.db import karigars
from app.seed import BAPI, RAMESH, SALIM
from app.telephony.vobiz import DialRefused, VobizProvider, dial_allowed, refuse_dial


class S:
    def __init__(self, allow):
        self.vobiz_dial_allowlist = allow


@pytest.mark.parametrize("phone,ok", [
    ("+918792526242", True), ("918792526242", True), ("+91 87925 26242", True), ("08792526242", False),
    ("+918792526243", False), ("+919820000033", False), ("", False), (None, False)])
def test_only_listed_numbers_pass_whatever_their_formatting(phone, ok):
    assert dial_allowed(S("+918792526242, +999 00000 014"), phone) is ok


def test_an_empty_or_missing_list_rings_nobody():
    for allow in ("", " , ", None):
        assert not dial_allowed(S(allow), "+918792526242")


def test_a_refusal_is_logged_with_the_last_four_digits_only(caplog):
    caplog.set_level(logging.INFO)
    with pytest.raises(DialRefused):
        refuse_dial(S("+918792526242"), "+919820000033")
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "0033" in text and "9820000033" not in text and "refused" in text


def test_the_provider_refuses_before_anything_is_counted_or_sent(vz_ctx, monkeypatch):
    vz_ctx.settings.vobiz_call_cap = 5
    sent = []
    monkeypatch.setattr(VobizProvider, "_call", lambda *a, **k: sent.append(a) or {"request_uuid": "x"})
    with pytest.raises(DialRefused):
        VobizProvider().place_call(vz_ctx, call_id="call_x", to_phone="+919820000033")
    assert sent == [] and vz_ctx.setting("vobiz_calls", []) == []  # nothing sent, no cap used


def test_an_agent_call_to_an_unlisted_number_is_refused_and_leaves_no_call_row(vz_ctx, demo_job):
    from app.db import write_begin

    with write_begin(vz_ctx.engine) as conn:  # the karigar's number is not on the list
        conn.execute(karigars.update().where(karigars.c.id == RAMESH).values(phone="+919820000033"))
    before = vz_ctx.setting("vobiz_calls", [])
    with pytest.raises(agent_calls.CallRefused) as e:
        agent_calls.place_call(vz_ctx, job_id=demo_job["id"], purpose="due_tomorrow", enforce_hours=False)
    assert e.value.code == "not_allowed"
    with vz_ctx.engine.connect() as conn:
        assert conn.execute(select(calls_table.c.id).where(calls_table.c.job_id == demo_job["id"])).first() is None
    assert vz_ctx.setting("vobiz_calls", []) == before


def test_seeded_numbers_cannot_be_dialled_anywhere(app_ctx):
    with app_ctx.engine.connect() as conn:
        phones = [r.phone for r in conn.execute(select(karigars.c.phone))]
        owner = conn.execute(__import__("sqlalchemy").text("select owner_phone from shops")).scalars().all()
    assert {RAMESH, SALIM, BAPI} and phones and all(p.startswith("+999") for p in [*phones, *owner] if p)
    # +999 is not an assigned country code, so no carrier can route it; an Indian mobile starts +91 6-9
    assert not any(p.startswith("+91") for p in [*phones, *owner] if p)


def test_the_scheduler_is_off_unless_someone_turns_it_on():
    assert Settings.model_fields["scheduler_enabled"].default is False
    assert Settings.model_fields["vobiz_dial_allowlist"].default == ""
