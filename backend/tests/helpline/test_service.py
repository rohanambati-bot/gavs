"""service.py is thin glue; Track C's pin and mark-ready commands are stubbed here."""
from __future__ import annotations

import pytest

from app.context import build_context
from app.helpline import service
from app.helpline.ports import HelplineDisabled
from app.seed import BAPI, SALIM, seed_demo
from app.services import jobs as cmd
from app.services import pin
from tests.conftest import make_settings

SALIM_PHONE, BAPI_PHONE, OWNER_PHONE = "+91 98200 00021", "+91 98200 00033", "+91 90000 00001"


@pytest.fixture
def backend(tmp_path):
    ctx = build_context(make_settings(tmp_path, pin_pepper="x" * 32))
    seed_demo(ctx)
    return service.build_backend(ctx)


def test_disabled_without_pepper(tmp_path):
    ctx = build_context(make_settings(tmp_path, pin_pepper=None))
    with pytest.raises(HelplineDisabled) as e:
        service.build_backend(ctx)
    assert "PIN_PEPPER is not set" in str(e.value)


def test_find_karigar_only_karigars(backend):
    k = backend.find_karigar(SALIM_PHONE)
    assert k and k.id == SALIM and k.language == "hi"
    assert backend.find_karigar(OWNER_PHONE) is None
    assert backend.find_karigar("+91 11111 11111") is None


def test_pin_calls_pass_through(backend, monkeypatch):
    seen = []
    monkeypatch.setattr(pin, "pin_state", lambda ctx, k: "set")
    monkeypatch.setattr(pin, "check_pin", lambda ctx, k, p, *, call_ref: seen.append((k, call_ref)) or "ok")
    monkeypatch.setattr(pin, "redeem_setup_code", lambda ctx, k, c, *, call_ref: "wrong")
    monkeypatch.setattr(pin, "set_pin", lambda ctx, k, p, *, call_ref: seen.append("set"))
    monkeypatch.setattr(pin, "record_signin", lambda ctx, k, *, call_ref, first_time: seen.append(first_time))
    assert backend.pin_state(SALIM) == "set"
    assert backend.check_pin(SALIM, "1234", "c1") == "ok"
    assert backend.redeem_setup_code(SALIM, "123456", "c1") == "wrong"
    backend.set_pin(SALIM, "1234", "c1")
    backend.record_signin(SALIM, "c1", True)
    assert seen == [(SALIM, "c1"), "set", True]


def test_reads_are_scoped_to_the_karigar(backend):
    jobs = backend.open_jobs(SALIM)
    assert [j.job_no for j in jobs] == [6]
    assert jobs[0].weight == "28.5"
    assert backend.dues(BAPI).total_paise == 0
    assert [j.job_no for j in backend.pickable(SALIM, "ready")] == [6]
    assert backend.pickable(SALIM, "parchi") == []
    assert [j.job_no for j in backend.pickable(BAPI, "parchi")] == [7]
    assert backend.pickable(BAPI, "ready") == []


def test_ready_hidden_after_a_mark(backend):
    ready = backend.pickable(SALIM, "ready")[0]
    from sqlalchemy import select, update

    from app.db import jobs
    with backend.ctx.engine.begin() as conn:
        st = conn.execute(select(jobs.c.state).where(jobs.c.karigar_id == SALIM, jobs.c.status == "confirmed")).scalar()
        st["ready_marks"] = [{"seq": ready.version_seq + 1, "at": "x", "channel": "keypad"}]
        conn.execute(update(jobs).where(jobs.c.id == st["job_id"]).values(state=st))
    assert backend.pickable(SALIM, "ready") == []


def test_mark_ready_maps_outcomes(backend, monkeypatch):
    calls = []

    def fake(ctx, *, job_id, karigar_id, channel):
        calls.append((karigar_id, channel))
        return cmd.Outcome({}, {"seq": 1})

    monkeypatch.setattr(cmd, "karigar_mark_ready", fake, raising=False)
    assert backend.mark_ready(SALIM, 6, 1, "c") == "done" and calls == [(SALIM, "keypad")]
    assert backend.mark_ready(SALIM, 99, 1, "c") == "not_eligible"
    monkeypatch.setattr(cmd, "karigar_mark_ready", lambda *a, **k: (_ for _ in ()).throw(cmd.CommandError("x", "y")),
                        raising=False)
    assert backend.mark_ready(SALIM, 6, 1, "c") == "not_eligible"


def test_confirm_uses_version_read_out(backend):
    job = backend.pickable(BAPI, "parchi")[0]
    assert backend.confirm_parchi(BAPI, 7, job.version_seq + 5, "c") == "stale"
    assert backend.confirm_parchi(SALIM, 7, job.version_seq, "c") == "not_eligible"  # not his job
    assert backend.confirm_parchi(BAPI, 7, job.version_seq, "c") == "done"
    assert backend.confirm_parchi(BAPI, 7, job.version_seq, "c") == "already"


def test_start_ai_call_creates_call_row(backend):
    assert backend.start_ai_call(SALIM, SALIM_PHONE).startswith("call_")
