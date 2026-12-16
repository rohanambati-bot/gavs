"""Independent request-boundary checks for replacement terms and terminal obligations."""

from datetime import date, timedelta

import pytest


def test_stale_change_cannot_apply_but_can_always_be_rejected(owner, anon, demo_job):
    jid, token = demo_job["id"], demo_job["token"]
    old = demo_job["due_date"]
    new = (date.fromisoformat(old) + timedelta(days=1)).isoformat()
    proposed = owner.put(f"/api/jobs/{jid}/due-date", json={"due_date": new}).json()
    seq = proposed["state"]["term_changes"][-1]["seq"]
    # The first receipt confirmation changes the proposal's accounting basis.
    assert anon.post(f"/api/p/{token}/confirm", json={}).is_success
    path = f"/api/p/{token}/term-change"
    refused = anon.post(path, json={"proposal_seq": seq, "approve": True})
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "stale_proposal"
    assert owner.get(f"/api/jobs/{jid}").json()["due_date"] == old
    # Staleness must never leave an unresolvable pending proposal.
    assert anon.post(path, json={"proposal_seq": seq, "approve": False}).is_success
    assert owner.get(f"/api/jobs/{jid}").json()["state"]["term_changes"][-1]["status"] == "rejected"
    replacement = owner.put(f"/api/jobs/{jid}/due-date", json={"due_date": new}).json()
    next_seq = replacement["state"]["term_changes"][-1]["seq"]
    assert next_seq != seq
    assert anon.post(path, json={"proposal_seq": next_seq, "approve": True}).is_success
    assert owner.get(f"/api/jobs/{jid}").json()["due_date"] == new


@pytest.mark.parametrize("paid", [False, True])
def test_settled_or_paid_terms_cannot_be_rewritten_through_any_owner_endpoint(owner, anon, demo_job, paid, settlement_pin):
    jid, token = demo_job["id"], demo_job["token"]
    assert anon.post(f"/api/p/{token}/confirm", json={}).is_success
    assert owner.post(f"/api/jobs/{jid}/returns", json={"piece_g": "60", "final": True}).is_success
    proposed = owner.post(f"/api/jobs/{jid}/settlement", json={"option": "absorb"}).json()
    seq = proposed["state"]["settlement"]["seq"]
    assert anon.post(f"/api/p/{token}/settlement", json={"pin": settlement_pin, "proposal_seq": seq, "approve": True}).is_success
    if paid:
        today = owner.get("/api/today").json()["today"]
        assert owner.post(f"/api/jobs/{jid}/payments", json={
            "amount_rupees": "25000", "date": today, "method": "cash",
        }).is_success
    before = owner.get(f"/api/jobs/{jid}").json()
    issue = before["state"]["issues"][0]["seq"]
    returned = before["state"]["returns"][0]["seq"]
    for body in [
        {"target_seq": issue, "weight_g": "1", "reason": "Cannot replace accepted gold"},
        {"target_seq": issue, "wastage_pct": "30", "reason": "Cannot replace accepted wastage"},
        {"target_seq": issue, "labour_rupees": "1", "reason": "Cannot reduce accepted labour"},
        {"target_seq": returned, "piece_g": "59", "reason": "Cannot replace settled return"},
    ]:
        assert owner.post(f"/api/jobs/{jid}/corrections", json=body).status_code == 409
    assert owner.post(f"/api/jobs/{jid}/top-up", json={"weight_g": "2"}).status_code == 409
    assert owner.put(f"/api/jobs/{jid}/due-date", json={"due_date": demo_job["due_date"]}).status_code == 409
    after = owner.get(f"/api/jobs/{jid}").json()
    assert after["state"] == before["state"]
    assert after["owed_paise"] == before["owed_paise"]
    assert owner.get("/api/ledger/verify").json()["ok"]
