"""The agent's clock-driven rounds: calls, guardrails, reminders and the owner nudge."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select

from app.agent import calls as agent_calls
from app.db import calls, messages
from app.seed import SALIM, clock_at
from app.services import scheduler
from tests.integration.test_lifecycle import issue_demo_job


def _calls(ctx, job_id):
    with ctx.engine.connect() as conn:
        return [dict(r) for r in conn.execute(select(calls).where(calls.c.job_id == job_id)).mappings()]


def _at(ctx, day, hour):
    return clock_at(ctx, datetime.combine(day, datetime.min.time()).replace(hour=hour, minute=30))


def test_due_tomorrow_rings_once_and_respects_hours(seeded, shop_id, ramesh):
    ctx = seeded
    out = issue_demo_job(ctx, shop_id, ramesh)
    job_id = out.job["job_id"]
    due = datetime.fromisoformat(out.job["due_date"]).date()
    with _at(ctx, due - timedelta(days=1), 7):  # 7:30 am: too early to call
        scheduler.tick(ctx, only_job=job_id)
        assert _calls(ctx, job_id) == []
    with _at(ctx, due - timedelta(days=1), 10):
        scheduler.tick(ctx, only_job=job_id)
        cs = _calls(ctx, job_id)
        assert len(cs) == 1 and cs[0]["purpose"] == "due_tomorrow" and cs[0]["status"] == "ringing"
        scheduler.tick(ctx, only_job=job_id)
        assert len(_calls(ctx, job_id)) == 1  # no second ring while the first is open


def test_two_missed_calls_become_a_whatsapp_message(seeded, shop_id, ramesh):
    ctx = seeded
    out = issue_demo_job(ctx, shop_id, ramesh)
    job_id = out.job["job_id"]
    due = datetime.fromisoformat(out.job["due_date"]).date()
    day = due - timedelta(days=1)
    for minute in (0, 5):
        with clock_at(ctx, datetime.combine(day, datetime.min.time()).replace(hour=11, minute=minute)):
            scheduler.tick(ctx, only_job=job_id)
        with clock_at(ctx, datetime.combine(day, datetime.min.time()).replace(hour=11, minute=minute + 2)):
            agent_calls.expire_unanswered(ctx)
    assert [c["status"] for c in _calls(ctx, job_id)] == ["no_answer", "no_answer"]
    with clock_at(ctx, datetime.combine(day, datetime.min.time()).replace(hour=11, minute=30)):
        scheduler.tick(ctx, only_job=job_id)
    assert len(_calls(ctx, job_id)) == 2
    with ctx.engine.connect() as conn:
        kinds = [r.kind for r in conn.execute(select(messages.c.kind).where(messages.c.job_id == job_id))]
    assert "reminder_due_tomorrow" in kinds


def test_unconfirmed_parchi_gets_a_reminder_then_a_call(seeded, shop_id, ramesh):
    ctx = seeded
    today = ctx.clock.today()
    with _at(ctx, today, 10):  # issued at 10:30 on a fixed clock, so the test does not depend on the time of day
        out = issue_demo_job(ctx, shop_id, ramesh)
    job_id = out.job["job_id"]
    with _at(ctx, today, 13):  # three hours later: the WhatsApp reminder
        scheduler.tick(ctx, only_job=job_id)
    with ctx.engine.connect() as conn:
        kinds = [r.kind for r in conn.execute(select(messages.c.kind).where(messages.c.job_id == job_id))]
    assert "reminder_unconfirmed" in kinds
    with _at(ctx, today, 18):  # end of the day: the call
        scheduler.tick(ctx, only_job=job_id)
    assert any(c["purpose"] == "unconfirmed" for c in _calls(ctx, job_id))


def test_unpaid_settlement_nudges_the_owner_once_a_day(seeded):
    ctx = seeded
    s1 = scheduler.tick(ctx)
    s2 = scheduler.tick(ctx)
    assert s1["nudges"] == 1 and s2["nudges"] == 0
    with ctx.engine.connect() as conn:
        nudge = conn.execute(select(messages).where(messages.c.kind == "owner_nudge_unpaid")).mappings().one()
    assert nudge["to_role"] == "owner" and nudge["buttons"][0]["id"].startswith("mp:")
    # One tap on "Mark paid" records the payment.
    from app.integrations.whatsapp import InboundMessage
    from app.services.inbound import handle_inbound

    r = handle_inbound(ctx, InboundMessage("+919000000001", "w1", "button", button_id=nudge["buttons"][0]["id"]))
    assert r["result"] == "paid"
    from app.services.views import karigar_dues

    with ctx.engine.connect() as conn:
        assert karigar_dues(conn, SALIM)["total_paise"] == 0
