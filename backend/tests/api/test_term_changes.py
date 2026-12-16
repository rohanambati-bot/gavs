"""New requests cannot replace agreed gold or money terms unilaterally."""

from datetime import date, timedelta

import pytest


def agreed(owner, anon, demo_job):
    jid, token = demo_job["id"], demo_job["token"]
    assert anon.post(f"/api/p/{token}/confirm", json={}).is_success
    return jid, f"/api/p/{token}"


def proposal(response):
    assert response.is_success, response.text
    return response.json()["state"]["term_changes"][-1]["seq"]


def decide(anon, path, seq, approve=True):
    return anon.post(f"{path}/term-change", json={"proposal_seq": seq, "approve": approve})


@pytest.mark.parametrize("field,value,effective", [
    ("weight_g", "61.000", "gross_mg"),
    ("wastage_pct", "3", "wastage_bp"),
    ("labour_rupees", "500", "labour_paise"),
])
def test_agreed_correction_waits_for_worker_and_rejection_is_terminal(owner, anon, demo_job, field, value, effective):
    jid, path = agreed(owner, anon, demo_job)
    before = owner.get(f"/api/jobs/{jid}").json()
    target = before["state"]["issues"][0]["seq"]
    body = {"target_seq": target, "reason": "Both must check", field: value}
    seq = proposal(owner.post(f"/api/jobs/{jid}/corrections", json=body))
    pending = owner.get(f"/api/jobs/{jid}").json()
    assert pending["state"]["issues"] == before["state"]["issues"]
    assert pending["state"]["labour_paise"] == before["state"]["labour_paise"]
    assert pending["state"]["wastage_bp"] == before["state"]["wastage_bp"]
    public_change = anon.get(path).json()["term_changes"][-1]
    old = before["state"]["issues"][0][effective] if effective == "gross_mg" else before["state"][effective]
    assert public_change["before"] == {effective: old}
    assert "basis" not in public_change
    assert owner.post(f"/api/jobs/{jid}/returns", json={"piece_g": "60", "final": True}).status_code == 409
    assert decide(anon, path, seq, False).json()["result"] == "rejected"
    assert decide(anon, path, seq).status_code == 409
    assert owner.get(f"/api/jobs/{jid}").json()["state"]["issues"] == before["state"]["issues"]
    seq2 = proposal(owner.post(f"/api/jobs/{jid}/corrections", json=body))
    assert seq2 != seq
    assert decide(anon, path, seq2).json()["result"] == "approved"
    final = owner.get(f"/api/jobs/{jid}").json()
    expected = {"gross_mg": 61_000, "wastage_bp": 300, "labour_paise": 50_000}[effective]
    assert (final["state"]["issues"][0][effective] if effective == "gross_mg" else final["state"][effective]) == expected
    assert final["status"] == "confirmed"
    assert owner.get("/api/ledger/verify").json()["ok"]


def test_public_correction_comparison_preserves_unrefined_dust_null(owner, anon, demo_job):
    jid, path = agreed(owner, anon, demo_job)
    returned = owner.post(f"/api/jobs/{jid}/returns", json={"piece_g": "60", "dust_g": "1", "final": True}).json()
    target = returned["state"]["returns"][0]["seq"]
    assert owner.post(f"/api/jobs/{jid}/corrections", json={
        "target_seq": target, "dust_recovered_fine_g": "0.500", "reason": "Assay reported"}).is_success
    change = anon.get(path).json()["term_changes"][-1]
    assert change["before"] == {"dust_recovered_fine_mg": None}
    assert "basis" not in change


def test_correction_comparison_includes_original_purity_for_both_parties(owner, anon, demo_job):
    jid, path = agreed(owner, anon, demo_job)
    before = owner.get(f"/api/jobs/{jid}").json()["state"]
    response = owner.post(f"/api/jobs/{jid}/corrections", json={
        "target_seq": before["issues"][0]["seq"], "karat": 18, "reason": "Purity checked again"})
    seq = proposal(response)
    old_purity = {"karat": 22, "fineness": 916}
    assert response.json()["state"]["term_changes"][-1]["before"] == old_purity
    public_change = anon.get(path).json()["term_changes"][-1]
    assert public_change["before"] == old_purity
    assert "basis" not in public_change
    assert decide(anon, path, seq).is_success
    assert anon.get(path).json()["term_changes"][-1]["before"] == old_purity


def test_item_correction_comparison_preserves_the_original_item(owner, anon, app_ctx, demo_job, shop_id):
    from app.services import jobs

    jid, path = agreed(owner, anon, demo_job)
    before = owner.get(f"/api/jobs/{jid}").json()["state"]
    changed = jobs.correct(app_ctx, shop_id=shop_id, job_id=jid, target_seq=before["issues"][0]["seq"],
                           changes={"item": "chain"}, reason="Correct item description")
    seq = changed.event["seq"]
    old_item = {"item": before["item"]}
    assert owner.get(f"/api/jobs/{jid}").json()["state"]["term_changes"][-1]["before"] == old_item
    public_change = anon.get(path).json()["term_changes"][-1]
    assert public_change["before"] == old_item
    assert "basis" not in public_change
    assert decide(anon, path, seq).is_success
    final = anon.get(path).json()
    assert final["job"]["item"] == "chain"
    assert final["term_changes"][-1]["before"] == old_item


def test_owner_date_edit_is_only_a_proposal_and_owner_can_cancel(owner, anon, demo_job):
    jid, path = agreed(owner, anon, demo_job)
    old = demo_job["due_date"]
    due = (date.fromisoformat(old) + timedelta(days=2)).isoformat()
    seq = proposal(owner.put(f"/api/jobs/{jid}/due-date", json={"due_date": due}))
    assert owner.get(f"/api/jobs/{jid}").json()["due_date"] == old
    own = f"/api/jobs/{jid}/term-change"
    assert owner.post(own, json={"proposal_seq": seq, "approve": True}).status_code == 409
    assert owner.post(own, json={"proposal_seq": seq, "approve": False}).is_success
    assert decide(anon, path, seq).status_code == 409
    seq = proposal(owner.put(f"/api/jobs/{jid}/due-date", json={"due_date": due}))
    assert decide(anon, path, seq).is_success
    assert owner.get(f"/api/jobs/{jid}").json()["due_date"] == due


def test_topup_does_not_change_custody_until_agreed(owner, anon, demo_job):
    jid, path = agreed(owner, anon, demo_job)
    before = owner.get(f"/api/jobs/{jid}").json()["issued_mg"]
    seq = proposal(owner.post(f"/api/jobs/{jid}/top-up", json={"weight_g": "2.000"}))
    assert owner.get(f"/api/jobs/{jid}").json()["issued_mg"] == before
    assert decide(anon, path, seq).is_success
    assert owner.get(f"/api/jobs/{jid}").json()["issued_mg"] == before + 2000


def test_return_correction_preserves_loss_and_blocks_settlement_until_approved(owner, anon, demo_job):
    jid, path = agreed(owner, anon, demo_job)
    ret = owner.post(f"/api/jobs/{jid}/returns", json={"piece_g": "60", "final": True}).json()
    target = ret["state"]["returns"][0]["seq"]
    seq = proposal(owner.post(f"/api/jobs/{jid}/corrections", json={
        "target_seq": target, "piece_g": "59", "reason": "Scale checked again"}))
    current = owner.get(f"/api/jobs/{jid}").json()
    assert current["state"]["returns"][0]["piece_mg"] == 60_000
    assert current["state"]["loss"] == ret["state"]["loss"]
    assert owner.post(f"/api/jobs/{jid}/settlement", json={"option": "absorb"}).status_code == 409
    assert decide(anon, path, seq).is_success
    current = owner.get(f"/api/jobs/{jid}").json()
    assert current["state"]["returns"][0]["piece_mg"] == 59_000
    assert current["state"]["loss"] != ret["state"]["loss"]
    assert current["status"] == "loss_checked"


def test_proposal_is_scoped_and_settled_obligation_cannot_be_changed(owner, anon, demo_job, settlement_pin):
    jid, path = agreed(owner, anon, demo_job)
    response = owner.put(f"/api/jobs/{jid}/due-date", json={"due_date": demo_job["due_date"]})
    seq = proposal(response)
    assert anon.post(f"/api/jobs/{jid}/term-change", json={"proposal_seq": seq, "approve": False}).status_code == 401
    assert anon.post("/api/p/not-a-private-token/term-change", json={"proposal_seq": seq, "approve": True}).status_code == 404
    assert decide(anon, path, seq).is_success
    ret = owner.post(f"/api/jobs/{jid}/returns", json={"piece_g": "60", "final": True}).json()
    st = owner.post(f"/api/jobs/{jid}/settlement", json={"option": "absorb"}).json()["state"]["settlement"]["seq"]
    assert anon.post(f"{path}/settlement", json={"pin": settlement_pin, "proposal_seq": st, "approve": True}).is_success
    assert owner.post(f"/api/jobs/{jid}/corrections", json={"target_seq": ret["state"]["issues"][0]["seq"],
        "labour_rupees": "1", "reason": "Cannot reduce agreed pay"}).status_code == 409


def test_terms_decision_is_scoped_to_the_private_job_link(owner, anon, app_ctx, demo_job, ramesh):
    from app.services import jobs
    from app.services.links import parchi_token

    jid, path = agreed(owner, anon, demo_job)
    seq = proposal(owner.post(f"/api/jobs/{jid}/top-up", json={"weight_g": "2"}))
    other = jobs.issue_job(app_ctx, shop_id=demo_job["state"]["shop_id"], karigar_id=ramesh,
                           item="chain", karat=22, gross_mg=1000, wastage_bp=500,
                           labour_paise=1000, due_date=date.fromisoformat(demo_job["due_date"]))
    other_path = f"/api/p/{parchi_token(app_ctx.settings, other.job['job_id'])}"
    assert decide(anon, other_path, seq).status_code == 409
    pending = owner.get(f"/api/jobs/{jid}").json()["state"]["term_changes"][-1]
    assert pending["status"] == "pending"
    assert decide(anon, path, seq).is_success
