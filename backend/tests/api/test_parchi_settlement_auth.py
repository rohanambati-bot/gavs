def test_forwarded_parchi_is_readable_but_cannot_decide_settlement(owner, anon, demo_job, settlement_pin):
    job_id = demo_job["id"]
    owner_path = f"/api/jobs/{job_id}"
    parchi = f"/api/p/{demo_job['token']}"
    assert owner.post(owner_path + "/returns", json={"piece_g": "60", "final": True}).is_success
    proposed = owner.post(owner_path + "/settlement", json={"option": "absorb"})
    seq = proposed.json()["state"]["settlement"]["seq"]
    assert anon.get(parchi).json()["settlement"]["seq"] == seq
    for approve in (False, True):
        refused = anon.post(parchi + "/settlement", json={"approve": approve, "proposal_seq": seq})
        assert refused.status_code == 401
        assert refused.json()["error"]["code"] == "karigar_pin_required"
    assert anon.post(parchi + "/settlement", json={"approve": True, "proposal_seq": seq, "pin": "9999"}).status_code == 401
    current = owner.get(owner_path).json()["state"]["settlement"]
    assert not current["approvals"]["karigar"] and current["dispute"] is None

    accepted = anon.post(parchi + "/settlement", json={"approve": True, "proposal_seq": seq, "pin": settlement_pin})
    assert accepted.json()["result"] == "approved"
    assert owner.get(owner_path).json()["status"] == "settled"
