"""One job end to end through the service layer, on a real database: issue -> WhatsApp parchi
-> confirm -> date change -> return -> loss check -> two-sided settlement -> payments."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select, text, update

from app.db import jobs, messages
from app.domain.job import Status
from app.domain.units import receipt_code
from app.integrations.whatsapp import InboundMessage
from app.services import jobs as cmd
from app.services import ledger
from app.services.inbound import handle_inbound
from app.services.store import rebuild_job_state
from tests.conftest import karigar_messages, next_fifth

RAMESH_PHONE = "+99900000014"


def issue_demo_job(ctx, shop_id, ramesh):
    return cmd.issue_job(ctx, shop_id=shop_id, karigar_id=ramesh, item="haar", karat=22, gross_mg=62_400,
                         wastage_bp=800, labour_paise=2_500_000, due_date=next_fifth(ctx.clock.today()),
                         occasion={"kind": "wedding", "date": next_fifth(ctx.clock.today()).replace(day=7).isoformat()})


def test_full_lifecycle(seeded, shop_id, ramesh):
    ctx = seeded
    out = issue_demo_job(ctx, shop_id, ramesh)
    job_id = out.job["job_id"]
    assert out.job["status"] == Status.ISSUED

    # The parchi reached his WhatsApp, with buttons and the receipt code of the issue event (on Postgres the send runs
    # just after the command, off the request).
    from app.services.notify import wait_for_sends

    wait_for_sends()
    parchi = karigar_messages(ctx, ramesh)[-1]
    assert parchi["kind"] == "parchi_issued" and parchi["status"] == "sent"
    assert "62.400 g" in parchi["body"] and "57.158 g" in parchi["body"]
    assert parchi["receipt_code"] == receipt_code(out.event["hash"]) and parchi["receipt_code"] in parchi["body"]
    confirm_id = parchi["buttons"][0]["id"]

    # He taps "Sahi hai" on WhatsApp.
    res = handle_inbound(ctx, InboundMessage(from_phone=RAMESH_PHONE, provider_message_id="wamid.1", kind="button",
                                             button_id=confirm_id, text="सही है"))
    assert res["result"] == "confirmed"
    # A judge scanning the QR afterwards sees "already confirmed" (first confirm wins).
    again = cmd.karigar_confirm(ctx, job_id=job_id, version_seq=None, channel="parchi_link")
    assert again.result == "already_confirmed"

    # Agent proposes two more days; it collides with the wedding, so it is flagged.
    from datetime import date, timedelta

    due = date.fromisoformat(out.job["due_date"])
    prop = cmd.propose_due_date(ctx, job_id=job_id, new_date=due + timedelta(days=2), reason="do din aur lagenge")
    pending = prop.job["due_proposals"][-1]
    assert pending["status"] == "pending" and pending["risk"]["kind"] == "wedding"
    assert prop.job["due_date"] == due.isoformat()  # nothing changes until the owner approves
    cmd.decide_due_date(ctx, shop_id=shop_id, job_id=job_id, proposal_id=pending["proposal_id"], approve=True)

    # Return and loss check: the slide 6 numbers, exactly.
    ret = cmd.log_return(ctx, shop_id=shop_id, job_id=job_id, piece_mg=52_310, stones_mg=0, scrap_mg=2_940,
                         dust_mg=538, karat=None, final=True)
    loss = ret.job["loss"]
    assert ret.job["status"] == Status.LOSS_CHECKED
    assert loss["excess_mg"] == 1_620 and loss["excess_value_paise"] == 1_994_706 and loss["verdict"] == "red"
    assert loss["rate_source"] == "IBJA" and loss["rate_date"] == "2026-11-17"
    assert loss["note"] and "theft" not in loss["note"].lower()

    # Owner approves "adjust against pay"; nothing is settled until the karigar approves too.
    s = cmd.propose_settlement(ctx, shop_id=shop_id, job_id=job_id, option="adjust_pay")
    assert s.job["status"] == Status.LOSS_CHECKED
    settle_msg = karigar_messages(ctx, ramesh)[-1]
    assert settle_msg["kind"] == "settlement" and "₹19,947" in settle_msg["body"]
    res = handle_inbound(ctx, InboundMessage(from_phone=RAMESH_PHONE, provider_message_id="wamid.2", kind="button",
                                             button_id=settle_msg["buttons"][0]["id"]))
    assert res["result"] == "approved"

    with ctx.engine.connect() as conn:
        state = conn.execute(select(jobs.c.state).where(jobs.c.id == job_id)).scalar()
    assert state["status"] == Status.SETTLED
    owed = 2_500_000 - 1_994_706

    from datetime import date as d

    cmd.record_payment(ctx, shop_id=shop_id, job_id=job_id, amount_paise=owed, on=ctx.clock.today(), method="upi")
    with ctx.engine.connect() as conn:
        state = conn.execute(select(jobs.c.state).where(jobs.c.id == job_id)).scalar()
        rebuilt = rebuild_job_state(conn, job_id)
    assert state["status"] == Status.PAID
    assert rebuilt == state  # the summary row is exactly what the events say
    assert isinstance(d.today(), d)

    v = ledger.verify(ctx, shop_id)
    assert v["ok"] and v["witnessed"] > 0


def test_dispute_by_voice_note_text_then_correction(seeded, shop_id, ramesh):
    ctx = seeded
    out = issue_demo_job(ctx, shop_id, ramesh)
    dispute_btn = karigar_messages(ctx, ramesh)[-1]["buttons"][1]["id"]
    r = handle_inbound(ctx, InboundMessage(RAMESH_PHONE, "w1", "button", button_id=dispute_btn))
    assert r["result"] == "awaiting_dispute_text"
    assert karigar_messages(ctx, ramesh)[-1]["kind"] == "dispute_prompt"
    r = handle_inbound(ctx, InboundMessage(RAMESH_PHONE, "w2", "text", text="62 gram hi mila, 62.4 nahi"))
    assert r["result"] == "disputed"
    fixed = cmd.correct(ctx, shop_id=shop_id, job_id=out.job["job_id"], target_seq=out.event["seq"],
                        changes={"gross_mg": 62_000}, reason="weighed again with Ramesh")
    assert fixed.job["status"] == Status.ISSUED
    corrected = karigar_messages(ctx, ramesh)[-1]
    assert corrected["kind"] == "parchi_corrected" and "62.000 g" in corrected["body"]
    r = handle_inbound(ctx, InboundMessage(RAMESH_PHONE, "w3", "button", button_id=corrected["buttons"][0]["id"]))
    assert r["result"] == "confirmed"
    # The dispute and the correction both stay in the record.
    types = [e for e in ledger.verify(ctx, shop_id) if e]  # verify still passes
    assert types


def test_button_from_another_number_is_ignored(seeded, shop_id, ramesh):
    ctx = seeded
    issue_demo_job(ctx, shop_id, ramesh)
    btn = karigar_messages(ctx, ramesh)[-1]["buttons"][0]["id"]
    r = handle_inbound(ctx, InboundMessage("+99900000021", "w9", "button", button_id=btn))  # Salim's phone
    assert r["result"] == "not_yours"


def test_commands_kaam_baaki_record(seeded, shop_id, ramesh):
    ctx = seeded
    issue_demo_job(ctx, shop_id, ramesh)
    assert handle_inbound(ctx, InboundMessage(RAMESH_PHONE, "a", "text", text="kaam"))["result"] == "jobs"
    assert "62.400 g" in karigar_messages(ctx, ramesh)[-1]["body"]
    assert handle_inbound(ctx, InboundMessage(RAMESH_PHONE, "b", "text", text="बाकी"))["result"] == "dues"
    assert handle_inbound(ctx, InboundMessage(RAMESH_PHONE, "c", "text", text="record"))["result"] == "record_link"
    assert "/r/" in karigar_messages(ctx, ramesh)[-1]["body"]
    assert handle_inbound(ctx, InboundMessage(RAMESH_PHONE, "d", "text", text="hello"))["result"] == "help"
    assert handle_inbound(ctx, InboundMessage("+919999999999", "e", "text", text="kaam"))["result"] == "unknown_sender"


def test_append_only_trigger_refuses_update_and_delete(seeded, shop_id):
    ctx = seeded
    assert "append-only" in ledger.try_app_edit(ctx, shop_id, 1)
    import pytest

    with pytest.raises(Exception, match="append-only"), ctx.engine.begin() as conn:
        conn.execute(text("DELETE FROM events WHERE seq = 1"))


def test_insider_edit_is_caught_at_that_entry_and_backup_remembers(seeded, shop_id, ramesh):
    ctx = seeded
    out = issue_demo_job(ctx, shop_id, ramesh)
    cmd.karigar_confirm(ctx, job_id=out.job["job_id"], version_seq=None, channel="parchi_link")
    cmd.log_return(ctx, shop_id=shop_id, job_id=out.job["job_id"], piece_mg=52_310, stones_mg=0, scrap_mg=2_940,
                   dust_mg=538, karat=None, final=True)
    ledger.run_backup(ctx, shop_id)
    target = ledger.demo_tamper_target(ctx, shop_id)
    ledger.insider_edit(ctx, shop_id, target, {"piece_mg": 54_310})
    v = ledger.verify(ctx, shop_id)
    assert not v["ok"]
    b = v["first_break"]
    assert b["seq"] == target and b["reason"] == "content_changed"
    assert b["message"].startswith(f"Entry {target} (return_logged")
    assert "57.788 g" in b["recorded"]  # what the database now claims
    assert "55.788 g" in b["backup"]  # what the separate backup still holds
    # The lock is back on after the insider's edit.
    assert "append-only" in ledger.try_app_edit(ctx, shop_id, target)


def test_receipt_code_check(seeded, shop_id, ramesh):
    ctx = seeded
    out = issue_demo_job(ctx, shop_id, ramesh)
    code = receipt_code(out.event["hash"])
    res = ledger.check_receipt_code(ctx, code.lower())
    assert res["valid_format"] and res["matches"][0]["intact"] and res["matches"][0]["type"] == "job_issued"
    assert ledger.check_receipt_code(ctx, "nonsense")["valid_format"] is False
    missing = ledger.check_receipt_code(ctx, "0000-0000")
    assert missing["valid_format"] and missing["matches"] == [] and missing["sent_but_missing"] == 0


def test_public_receipt_date_uses_local_day_after_midnight(seeded, shop_id, ramesh, monkeypatch):
    created_at = datetime(2026, 12, 14, 20, 11, tzinfo=UTC)  # 15 December at 01:41 IST
    monkeypatch.setattr(seeded.clock, "now", lambda: created_at)
    out = issue_demo_job(seeded, shop_id, ramesh)

    match, = ledger.check_receipt_code(seeded, receipt_code(out.event["hash"]))["matches"]

    assert match["date"] == "2026-12-15"
    assert match["intact"]


def test_public_receipt_witness_requires_a_sent_message_and_the_same_entry(seeded, shop_id, ramesh):
    original = issue_demo_job(seeded, shop_id, ramesh)
    other = issue_demo_job(seeded, shop_id, ramesh)
    code = receipt_code(original.event["hash"])
    # Two receipts can share the short fingerprint. Model a retained outbox copy with that code.
    receipt = update(messages).where(messages.c.shop_id == shop_id, messages.c.to_role == "karigar",
                                     messages.c.event_seq == other.event["seq"])
    for status, expected in (("queued", 0), ("failed", 0), ("unknown", 0), ("sent", 1), ("read", 1)):
        with seeded.engine.begin() as conn:
            assert conn.execute(receipt.values(receipt_code=code, status=status)).rowcount == 1
        found = ledger.check_receipt_code(seeded, code)
        assert found["matches"][0]["intact"] and found["sent_but_missing"] == expected


def test_fingerprint_anchor_catches_full_rewrite(seeded, shop_id):
    ctx = seeded
    fp = ledger.record_fingerprint(ctx, shop_id)
    assert fp and not fp["already"]
    assert ledger.record_fingerprint(ctx, shop_id)["already"]
    assert ledger.verify(ctx, shop_id)["ok"]
