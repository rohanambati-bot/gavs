"""PLAN test 24 and the helpline job commands: event rules, karigar_mark_ready, lockout scope."""

from __future__ import annotations

import copy

import pytest
from sqlalchemy import select

from app.db import events, jobs, karigars, messages
from app.domain.job import ALLOWED_ACTORS, Actor, Event, EventType, TransitionError, apply_event
from app.services import jobs as cmd
from app.services import pin
from app.services.store import job_events, rebuild_job_state, record_karigar_event, unit_of_work

NEW = {
    EventType.HELPLINE_SIGNIN: {Actor.KARIGAR},
    EventType.HELPLINE_LOCKOUT: {Actor.SYSTEM},
    EventType.HELPLINE_PIN_SET: {Actor.KARIGAR},
    EventType.HELPLINE_PIN_RESET: {Actor.OWNER},
    EventType.KARIGAR_MARKED_READY: {Actor.KARIGAR},
}
KARIGAR_LEVEL_OK = {
    EventType.HELPLINE_SIGNIN: {"call_ref": "c", "first_time": True},
    EventType.HELPLINE_LOCKOUT: {"call_ref": "c", "until": "x"},
    EventType.HELPLINE_PIN_SET: {"call_ref": "c"},
    EventType.HELPLINE_PIN_RESET: {},
}


def _ev(etype, actor, payload, job_id=None, seq=1):
    return Event(seq=seq, type=etype.value, payload=payload, actor=actor.value, channel="keypad",
                 created_at="2026-12-02T10:00:00.000000Z", job_id=job_id, karigar_id="k")


def _new_job(ctx, shop_id, ramesh):
    return cmd.issue_job(ctx, shop_id=shop_id, karigar_id=ramesh, item="haar", karat=22, gross_mg=50_000,
                         wastage_bp=800, labour_paise=100_000, due_date=ctx.clock.today().replace(day=28)).job


@pytest.mark.parametrize("etype", list(NEW))
def test_allowed_actors_exact(etype):
    assert ALLOWED_ACTORS[etype] == frozenset(NEW[etype])
    for actor in set(Actor) - NEW[etype]:
        payload = KARIGAR_LEVEL_OK.get(etype, {})
        with pytest.raises(TransitionError) as exc:
            apply_event(None, _ev(etype, actor, payload))
        assert exc.value.code == "not_allowed"


@pytest.mark.parametrize("etype", list(KARIGAR_LEVEL_OK))
def test_karigar_level_rules(etype):
    actor = next(iter(NEW[etype]))
    assert apply_event(None, _ev(etype, actor, KARIGAR_LEVEL_OK[etype])) is None  # state untouched
    with pytest.raises(TransitionError) as exc:
        apply_event(None, _ev(etype, actor, {**KARIGAR_LEVEL_OK[etype], "pin": "1234"}))
    assert exc.value.code == "bad_payload"
    with pytest.raises(TransitionError) as exc:
        apply_event(None, _ev(etype, actor, KARIGAR_LEVEL_OK[etype], job_id="job_1"))
    assert exc.value.code == "not_karigar_level"


def test_record_karigar_event_validates(seeded, shop_id, ramesh):
    with unit_of_work(seeded.engine) as uow, pytest.raises(TransitionError):
        record_karigar_event(uow.conn, seeded.clock, shop_id=shop_id, karigar_id=ramesh,
                             type="helpline_signin", payload={"phone": "+911"}, actor="karigar", channel="keypad")


def test_marked_ready_changes_nothing_else(seeded, shop_id, ramesh):
    job = _new_job(seeded, shop_id, ramesh)
    cmd.karigar_confirm(seeded, job_id=job["job_id"], version_seq=None, channel="keypad", karigar_id=ramesh)
    with seeded.engine.connect() as c:
        before = copy.deepcopy(c.execute(select(jobs.c.state).where(jobs.c.id == job["job_id"])).scalar())
    out = cmd.karigar_mark_ready(seeded, job_id=job["job_id"], karigar_id=ramesh, call_ref="call-1")
    assert out.result == "marked" and out.event["channel"] == "keypad"
    assert out.event["payload"] == {"version_seq": before["version_seq"], "call_ref": "call-1"}
    after = out.job
    marks = after.pop("ready_marks")
    assert len(marks) == 1 and set(marks[0]) == {"seq", "at", "channel", "version_seq"}
    for k in ("last_seq", "last_at"):
        before.pop(k), after.pop(k)
    assert before == after  # issues, returns, loss, settlement, payments, status: identical
    assert rebuild_job_state(seeded.engine.connect(), job["job_id"])["ready_marks"] == marks


def test_marked_ready_once_per_version_and_needs_confirmed(seeded, shop_id, ramesh):
    job = _new_job(seeded, shop_id, ramesh)
    assert cmd.karigar_mark_ready(seeded, job_id=job["job_id"], karigar_id=ramesh).result == "not_confirmed"
    cmd.karigar_confirm(seeded, job_id=job["job_id"], version_seq=None, channel="keypad", karigar_id=ramesh)
    assert cmd.karigar_mark_ready(seeded, job_id=job["job_id"], karigar_id=ramesh).result == "marked"
    again = cmd.karigar_mark_ready(seeded, job_id=job["job_id"], karigar_id=ramesh)
    assert again.result == "already_marked" and again.event is None
    with pytest.raises(cmd.CommandError) as exc:
        cmd.karigar_mark_ready(seeded, job_id=job["job_id"], karigar_id="kar_salim00021")
    assert exc.value.status == 403


def test_marked_ready_queues_one_owner_line(seeded, shop_id, ramesh):
    job = _new_job(seeded, shop_id, ramesh)
    cmd.karigar_confirm(seeded, job_id=job["job_id"], version_seq=None, channel="keypad", karigar_id=ramesh)
    with seeded.engine.connect() as c:
        n0 = c.execute(select(messages.c.id).where(messages.c.kind == "owner_ready")).all()
    cmd.karigar_mark_ready(seeded, job_id=job["job_id"], karigar_id=ramesh)
    with seeded.engine.connect() as c:
        rows = c.execute(select(messages).where(messages.c.kind == "owner_ready")).mappings().all()
    assert len(rows) == len(n0) + 1 and "तैयार" in rows[-1]["body"]  # the demo shop speaks Hindi


def test_old_state_without_ready_marks_still_loads(seeded, shop_id, ramesh):
    job = _new_job(seeded, shop_id, ramesh)
    assert "ready_marks" not in job  # created lazily by setdefault
    state = apply_event(job, _ev(EventType.KARIGAR_CONFIRMED, Actor.KARIGAR, {"version_seq": job["version_seq"]},
                                 job_id=job["job_id"], seq=99))
    out = apply_event(state, _ev(EventType.KARIGAR_MARKED_READY, Actor.KARIGAR, {}, job_id=job["job_id"], seq=100))
    assert len(out["ready_marks"]) == 1


def test_keypad_confirm_and_rebuild(seeded, shop_id, ramesh):
    job = _new_job(seeded, shop_id, ramesh)
    out = cmd.karigar_confirm(seeded, job_id=job["job_id"], version_seq=None, channel="keypad", karigar_id=ramesh)
    assert out.result == "confirmed" and out.event["channel"] == "keypad"
    with seeded.engine.connect() as c:
        stored = c.execute(select(jobs.c.state).where(jobs.c.id == job["job_id"])).scalar()
        assert rebuild_job_state(c, job["job_id"])["confirmations"] == stored["confirmations"]
        assert all(e["job_id"] == job["job_id"] for e in job_events(c, job["job_id"]))


def test_lockout_blocks_only_the_helpline(owner, app_ctx, shop_id, ramesh):
    code, _ = pin.issue_setup_code(app_ctx, shop_id, ramesh)
    pin.redeem_setup_code(app_ctx, ramesh, code, call_ref="c")
    pin.set_pin(app_ctx, ramesh, "1234", call_ref="c")
    assert [pin.check_pin(app_ctx, ramesh, "0000", call_ref="c") for _ in range(3)][-1] == "locked"
    assert pin.pin_state(app_ctx, ramesh) == "locked"
    j1, j2 = (_new_job(app_ctx, shop_id, ramesh) for _ in range(2))
    wa = cmd.karigar_confirm(app_ctx, job_id=j1["job_id"], version_seq=None, channel="whatsapp", karigar_id=ramesh)
    assert wa.result == "confirmed"
    from app.services.links import parchi_token

    r = owner.post(f"/api/p/{parchi_token(app_ctx.settings, j2['job_id'])}/confirm",
                   json={"version_seq": j2["version_seq"]})
    assert r.status_code == 200, r.text
    with app_ctx.engine.connect() as c:
        assert c.execute(select(karigars.c.locked_until).where(karigars.c.id == ramesh)).scalar()
        assert c.execute(select(events.c.type).where(events.c.type == "karigar_confirmed",
                                                     events.c.job_id.in_([j1["job_id"], j2["job_id"]]))).all()
