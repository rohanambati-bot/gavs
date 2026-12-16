from datetime import date

from sqlalchemy import insert, update

from app.core.security import hash_passcode
from app.db import staff_accounts, write_begin
from app.services.store import rebuild_job_state

WAV = b"RIFF\x28\0\0\0WAVEfmt \x10\0\0\0\x01\0\x01\0\xc0\x5d\0\0\x80\xbb\0\0\x02\0\x10\0data\x04\0\0\0\0\0\0\0"


def proposal(owner, anon, demo_job):
    jid, token = demo_job["id"], demo_job["token"]
    assert anon.post(f"/api/p/{token}/confirm", json={}).json()["result"] == "confirmed"
    assert owner.post(f"/api/jobs/{jid}/returns", json={"piece_g": "60.0", "final": True}).status_code == 200
    r = owner.post(f"/api/jobs/{jid}/settlement", json={"option": "absorb"})
    return r.json()["state"]["settlement"]["seq"]


def test_spoken_objection_survives_without_transcription(owner, anon, demo_job, app_ctx, settlement_pin):
    seq = proposal(owner, anon, demo_job)
    jid, token = demo_job["id"], demo_job["token"]
    path = f"/api/p/{token}"
    detail = next(job for job in owner.get("/api/jobs").json() if job["id"] != jid)
    other = owner.get(f"/api/jobs/{detail['id']}").json()["parchi_url"].rsplit("/", 1)[-1]
    upload = {"audio": ("voice.wav", WAV, "audio/wav")}
    wrong = anon.post(f"/api/p/{other}/voice-note", files=upload).json()["audio_id"]
    response = anon.post(f"{path}/voice-note", files=upload)
    assert response.status_code == 201 and response.json()["text"] == ""
    audio_id = response.json()["audio_id"]
    body = {"approve": False, "proposal_seq": seq}
    assert anon.post(f"{path}/settlement", json={"pin": settlement_pin, **body, "audio_id": wrong}).status_code == 400
    assert anon.post(f"{path}/settlement", json={"pin": settlement_pin, **body, "audio_id": audio_id}).json()["result"] == "disputed"
    detail = owner.get(f"/api/jobs/{jid}").json()
    assert detail["state"]["settlement"]["dispute"]["audio_id"] == audio_id
    assert detail["timeline"][-1]["payload"]["audio_sha256"]
    assert anon.get(f"/api/uploads/{audio_id}").status_code == 401
    assert owner.get(f"/api/uploads/{audio_id}").content == WAV
    with app_ctx.engine.connect() as conn:
        assert rebuild_job_state(conn, jid)["settlement"]["dispute"]["audio_id"] == audio_id


def test_payment_evidence_preserves_record_and_objection(owner, anon, demo_job, app_ctx, settlement_pin):
    seq = proposal(owner, anon, demo_job)
    jid, token = demo_job["id"], demo_job["token"]
    path = f"/api/p/{token}"
    assert anon.post(f"{path}/settlement", json={"pin": settlement_pin, "approve": True, "proposal_seq": seq}).json()["result"] == "approved"
    payment = {"amount_rupees": "500", "date": app_ctx.clock.today().isoformat(), "method": "upi", "reference": "UTR1212"}
    r = owner.post(f"/api/jobs/{jid}/payments", json=payment)
    pay = r.json()["state"]["payments"][0]["seq"]
    match = f"/api/jobs/{jid}/payments/{pay}/bank-match"
    assert owner.post(match, json={"statement_reference": "OTHER123"}).status_code == 409
    assert anon.post(match, json={"statement_reference": "UTR1212"}).status_code == 401
    assert owner.post(match, json={"statement_reference": "UTR1212"}).status_code == 200
    assert anon.post(f"{path}/payment-confirm", json={"payment_seq": pay}).json()["result"] == "ok"
    assert anon.post(f"{path}/payment-confirm", json={"payment_seq": pay}).json()["result"] == "already_verified"
    r = anon.post(f"{path}/payment-dispute", json={"payment_seq": pay})
    evidence = r.json()["parchi"]["payments"][0]
    assert evidence["disputed"] and evidence["confirmed"] and evidence["bank_matched"]
    assert evidence["amount_paise"] == 50_000
    assert owner.get("/api/ledger/verify").json()["ok"]


def test_two_staff_are_attributed_and_revocation_blocks_existing_cookie(owner, anon, demo_job, app_ctx, shop_id):
    seats = [("staff_a", "anu", "Anu"), ("staff_b", "ravi", "Ravi")]
    password = "a practice staff password"
    with write_begin(app_ctx.engine) as conn:
        for sid, username, name in seats:
            conn.execute(insert(staff_accounts).values(id=sid, shop_id=shop_id, username=username, name=name,
                                                      passcode_hash=hash_passcode(password)))
    jid = demo_job["id"]
    for index, (sid, user, name) in enumerate(seats):
        r = anon.post("/api/auth/login", json={"shop_id": shop_id, "username": user, "passcode": password})
        assert r.status_code == 200
        assert anon.get("/api/auth/me").json()["staff_name"] == name
        due = date.fromisoformat(demo_job["due_date"]).replace(day=15+index)
        r = anon.put(f"/api/jobs/{jid}/due-date", json={"due_date": due.isoformat()})
        assert r.status_code == 200, r.text
        assert r.json()["timeline"][-1]["payload"]["staff"] == {"id": sid, "name": name}
        proposal = r.json()["state"]["term_changes"][-1]["seq"]
        assert r.json()["due_date"] == demo_job["due_date"]
        assert anon.post(f"/api/jobs/{jid}/term-change", json={"proposal_seq": proposal, "approve": False}).is_success
    with write_begin(app_ctx.engine) as conn:
        conn.execute(update(staff_accounts).where(staff_accounts.c.id == "staff_b").values(revoked_at="now"))
    assert anon.get(f"/api/jobs/{jid}").status_code == 401
    assert owner.get("/api/ledger/verify").json()["ok"]
