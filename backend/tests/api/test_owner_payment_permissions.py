from sqlalchemy import insert

from app.core.security import hash_passcode
from app.db import staff_accounts, write_begin
from app.services import jobs


def test_only_owner_can_change_upi_or_match_a_bank_payment(owner, anon, demo_job, app_ctx, shop_id, ramesh):
    job_id = demo_job["id"]
    job_url = f"/api/jobs/{job_id}"
    upi_url = f"/api/karigars/{ramesh}/upi"
    assert owner.post(job_url + "/returns", json={"piece_g": "62", "final": True}).is_success
    proposed = owner.post(job_url + "/settlement", json={"option": "absorb"}).json()["state"]["settlement"]
    jobs.karigar_settlement(app_ctx, job_id=job_id, approve=True, proposal_seq=proposed["seq"], channel="test")
    paid = owner.post(job_url + "/payments", json={
        "amount_rupees": "1", "date": app_ctx.clock.today().isoformat(), "method": "upi",
    })
    assert paid.is_success
    seq = paid.json()["state"]["payments"][0]["seq"]
    match_url = f"{job_url}/payments/{seq}/bank-match"
    assert owner.put(upi_url, json={"upi_id": "worker@bank"}).is_success
    assert anon.put(upi_url, json={"upi_id": "staff@bank"}).status_code == 401
    assert anon.post(match_url, json={"statement_reference": "TEST-MATCH"}).status_code == 401

    staff_pass = "practice staff fixture"
    with write_begin(app_ctx.engine) as conn:
        conn.execute(insert(staff_accounts).values(
            id="staff_pay_test", shop_id=shop_id, username="staff", name="Staff", passcode_hash=hash_passcode(staff_pass),
        ))
    assert anon.post("/api/auth/login", json={"shop_id": shop_id, "username": "staff", "passcode": staff_pass}).is_success
    assert anon.get(job_url).is_success
    assert anon.put(upi_url, json={"upi_id": "staff@bank"}).json()["error"]["code"] == "owner_required"
    assert anon.post(match_url, json={"statement_reference": "TEST-MATCH"}).json()["error"]["code"] == "owner_required"
    assert owner.get(f"/api/karigars/{ramesh}").json()["upi_id"] == "worker@bank"
    assert not owner.get(job_url).json()["state"]["payments"][0].get("bank_match")

    matched = owner.post(match_url, json={"statement_reference": "TEST-MATCH"})
    assert matched.is_success
    assert matched.json()["state"]["payments"][0]["bank_match"]["statement_reference"] == "TEST-MATCH"
