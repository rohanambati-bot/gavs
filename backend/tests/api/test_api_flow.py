"""The demo story over HTTP: what the jeweller app, the parchi page and the demo phone call."""

from __future__ import annotations

from datetime import date, timedelta

from app.agent import calls as agent_calls
from app.domain.units import receipt_code


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["ok"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "no-referrer"


def test_today_and_karigars(owner):
    t = owner.get("/api/today").json()
    assert t["totals"]["with_karigars_mg"] > 0
    assert any(c["karigar"]["name"] == "Bapi" for c in t["awaiting_confirmation"])
    ks = owner.get("/api/karigars").json()
    assert {k["name"] for k in ks} == {"Ramesh Soni", "Salim Shaikh", "Bapi Karmakar", "Dilip Pawar"}
    salim = next(k for k in ks if k["name"].startswith("Salim"))
    assert salim["owed_paise"] > 0  # settled job, pay still pending


def test_voice_parse_prefills_but_does_not_issue(owner, ramesh):
    before = len(owner.get("/api/jobs").json())
    r = owner.post("/api/voice/parse-job", json={"text": "Ramesh ko 62.4 gram 22 carat diya, 8% wastage, 5 tareekh tak"})
    p = r.json()
    assert p["karigar_id"] == ramesh and p["weight_g"] == "62.4" and p["karat"] == 22 and p["wastage_pct"] == "8"
    assert p["missing"] == [] and "62.4 ग्राम" in p["readback"]
    assert len(owner.get("/api/jobs").json()) == before  # parsing never creates a job


def test_speech_endpoints_report_unavailable_without_keys(owner):
    r = owner.post("/api/voice/speak", json={"text": "नमस्ते", "language": "hi"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "speech_unavailable"
    r = owner.post("/api/voice/transcribe", files={"audio": ("a.webm", b"\x1a\x45\xdf\xa3data", "audio/webm")})
    assert r.status_code == 503


def test_story_end_to_end(owner, anon, demo_job, app_ctx, ramesh_portal, settlement_pin):
    job_id, token = demo_job["id"], demo_job["token"]
    assert demo_job["status"] == "issued" and "not_confirmed" in demo_job["flags"]
    assert demo_job["fine_mg"] == 57_158

    # The judge scans the QR: same parchi, no login.
    p = anon.get(f"/api/p/{token}").json()
    assert p["job"]["issued_mg"] == 62_400 and p["can_confirm"] and p["receipt"]["code"]
    assert p["receipt"]["code"] == receipt_code(demo_job["timeline"][0]["receipt_code"].replace("-", "") + "0" * 56)
    r = anon.post(f"/api/p/{token}/confirm", json={"version_seq": p["version_seq"]})
    assert r.json()["result"] == "confirmed"
    # A second judge sees "already confirmed".
    assert anon.post(f"/api/p/{token}/confirm", json={}).json()["result"] == "already_confirmed"
    assert owner.get(f"/api/jobs/{job_id}").json()["status"] == "confirmed"

    # The same parchi also reached WhatsApp (simulated phone).
    thread = anon.get(f"/api/sim/whatsapp/{ramesh_portal}").json()["messages"]
    assert any(m["kind"] == "parchi_issued" for m in thread)

    # Demo clock jump: one day before due -> the agent rings the phone.
    j = owner.post("/api/demo/jump", json={"job_id": job_id, "days_before_due": 1}).json()
    assert ("called" in str(j["tick"]["calls"]))
    ringing = anon.get(f"/api/k/{ramesh_portal}/calls/active").json()["ringing"]
    assert ringing and ringing["purpose"] == "due_tomorrow"
    cid, ctoken = ringing["call_id"], ringing["token"]
    # The HTTP demo phone has no keypad, so it cannot pass the PIN step: it speaks nothing about the job.
    r = anon.post(f"/api/calls/{cid}/answer?token={ctoken}")
    assert r.status_code == 409 and r.json()["error"]["message"] == "PIN required: use the keypad helpline"
    view = anon.get(f"/api/calls/{cid}/session?token={ctoken}").json()
    assert view["job"] is None and view["transcript"] == [] and view["pin_required"]
    assert anon.post(f"/api/calls/{cid}/say?token={ctoken}", json={"text": "haan ji"}).status_code == 409
    a = agent_calls.open_verified(app_ctx, cid)  # what a right keypad PIN does; the HTTP page cannot do this
    assert "62.4" in a.lines[0]
    a = anon.post(f"/api/calls/{cid}/say?token={ctoken}", json={"text": "do din aur lagenge"}).json()
    assert a["lines"][0].startswith("ठीक है, तो नई तारीख")
    a = anon.post(f"/api/calls/{cid}/say?token={ctoken}", json={"text": "haan sahi hai"}).json()
    assert a["ended"] and a["outcome"] == "new_date_proposed"

    detail = owner.get(f"/api/jobs/{job_id}").json()
    assert "date_change_pending" in detail["flags"] and "occasion_risk" in detail["flags"]
    assert detail["calls"][-1]["outcome"]["outcome"] == "new_date_proposed"
    assert any(e["type"] == "call_completed" for e in detail["timeline"])
    prop = detail["state"]["due_proposals"][-1]
    due = date.fromisoformat(demo_job["due_date"])
    assert prop["new_date"] == (due + timedelta(days=2)).isoformat()
    r = owner.post(f"/api/jobs/{job_id}/due-date/decision", json={"proposal_id": prop["proposal_id"], "approve": True})
    assert r.json()["due_date"] == prop["new_date"]

    # Return from the scale: the loss card.
    r = owner.post(f"/api/jobs/{job_id}/returns", json={"piece_g": "52.310", "scrap_g": "2.940", "dust_g": "0.538",
                                                       "final": True})
    loss = r.json()["state"]["loss"]
    assert loss["excess_mg"] == 1620 and loss["excess_value_paise"] == 1_994_706 and loss["verdict"] == "red"

    # Settlement: owner approves in the app; karigar approves on the parchi link.
    r = owner.post(f"/api/jobs/{job_id}/settlement", json={"option": "adjust_pay"})
    assert r.json()["status"] == "loss_checked"
    p = anon.get(f"/api/p/{token}").json()
    assert p["can_settle"] and p["settlement"]["owed_after_paise"] == 2_500_000 - 1_994_706
    r = anon.post(f"/api/p/{token}/settlement", json={"pin": settlement_pin, "approve": True, "proposal_seq": p["settlement"]["seq"]})
    assert r.json()["result"] == "approved"
    assert owner.get(f"/api/jobs/{job_id}").json()["status"] == "settled"

    # Payment.
    payment = {"amount_rupees": "5052.94", "date": app_ctx.clock.today().isoformat(), "method": "upi"}
    headers = {"Idempotency-Key": "payment-attempt-001"}
    r = owner.post(f"/api/jobs/{job_id}/payments", json=payment, headers=headers)
    replay = owner.post(f"/api/jobs/{job_id}/payments", json=payment, headers=headers)
    assert replay.headers["Idempotent-Replay"] == "true"
    assert replay.json() == r.json()
    assert r.json()["status"] == "paid" and r.json()["owed_paise"] == 0

    # Verify, then the tamper demo.
    assert owner.get("/api/ledger/verify").json()["ok"]
    refused = owner.post("/api/demo/tamper/app-edit", json={}).json()
    assert "append-only" in refused["refused"]
    owner.post("/api/demo/tamper/insider-edit", json={"piece_g": "54.310"})
    v = owner.get("/api/ledger/verify").json()
    assert not v["ok"] and v["first_break"]["reason"] == "content_changed"
    assert v["first_break"]["receipt_code"] and "57.788 g" in v["first_break"]["message"]


def test_dispute_from_parchi_link_and_owner_correction(owner, anon, demo_job):
    token, job_id = demo_job["token"], demo_job["id"]
    r = anon.post(f"/api/p/{token}/dispute", json={"text": "maine 62 gram hi liya"})
    assert r.json()["result"] == "disputed"
    p = r.json()["parchi"]
    assert p["disputes"][0]["text"] == "maine 62 gram hi liya" and not p["can_confirm"]
    first_seq = demo_job["timeline"][0]["seq"]
    r = owner.post(f"/api/jobs/{job_id}/corrections", json={"target_seq": first_seq, "weight_g": "62.000",
                                                            "reason": "re-weighed with Ramesh"})
    assert r.json()["issued_mg"] == 62_000 and r.json()["status"] == "issued"
    p = anon.get(f"/api/p/{token}").json()
    assert p["can_confirm"] and p["disputes"][0]["resolved"]
    assert anon.post(f"/api/p/{token}/confirm", json={"version_seq": p["version_seq"]}).json()["result"] == "confirmed"


def test_whatsapp_simulator_buttons_and_commands(anon, demo_job, ramesh_portal):
    thread = anon.get(f"/api/sim/whatsapp/{ramesh_portal}").json()["messages"]
    parchi = [m for m in thread if m["kind"] == "parchi_issued"][-1]
    btn = parchi["buttons"][0]
    r = anon.post(f"/api/sim/whatsapp/{ramesh_portal}/send", json={"button_id": btn["id"], "button_title": btn["title"]})
    assert r.json()["result"] == "confirmed"
    thread = anon.get(f"/api/sim/whatsapp/{ramesh_portal}").json()["messages"]
    assert thread[-1]["kind"] == "confirm_ack" and thread[-1]["receipt_code"] in thread[-1]["body"]
    assert anon.post(f"/api/sim/whatsapp/{ramesh_portal}/send", json={"text": "baaki"}).json()["result"] == "dues"


def test_inbound_phone_line_answers_dues_from_the_database(owner, anon, app_ctx):
    from app.seed import SALIM
    from app.services.links import portal_token

    salim = portal_token(app_ctx.settings, SALIM)
    started = anon.post(f"/api/k/{salim}/call-line").json()
    assert "स्वागत" in started["lines"][0]
    owed = owner.get(f"/api/karigars/{SALIM}").json()["owed_paise"]
    r = anon.post(f"/api/calls/{started['call_id']}/say?token={started['token']}",
                  json={"text": "mera kitna paisa baaki hai?"}).json()
    from app.domain.units import format_paise

    assert format_paise(owed).removeprefix("₹") in r["lines"][0]
    r = anon.post(f"/api/calls/{started['call_id']}/say?token={started['token']}",
                  json={"text": "seth ji ko bol do kal aa jaunga"}).json()
    assert "लिख लिया" in r["lines"][0]
    r = anon.post(f"/api/calls/{started['call_id']}/say?token={started['token']}", json={"text": "bas, dhanyavaad"})
    assert r.json()["ended"]


def test_work_record_share_expiry_and_revocation(anon, app_ctx, ramesh_portal):
    r = anon.post(f"/api/k/{ramesh_portal}/record-share")
    assert r.status_code == 201
    token = r.json()["url"].rsplit("/", 1)[1]
    rec = anon.get(f"/api/r/{token}").json()
    assert rec["jobs_completed"] == 4 and rec["on_time_pct"] is not None and rec["fingerprint"]
    assert "shop" not in str(rec).lower() or "shop" not in rec  # no shop names in the record
    body = str(rec)
    assert "₹" not in body and "Sharma" not in body
    # Expired after 7 days.
    app_ctx.clock.set_offset(app_ctx.clock.offset_s + 8 * 86400)
    assert anon.get(f"/api/r/{token}").status_code == 404
    app_ctx.clock.set_offset(0)
    assert anon.get(f"/api/r/{token}").status_code == 200
    anon.delete(f"/api/k/{ramesh_portal}/record-share")
    assert anon.get(f"/api/r/{token}").status_code == 404


def test_receipt_code_public_check(anon, demo_job):
    code = demo_job["timeline"][0]["receipt_code"]
    r = anon.get(f"/api/check/{code}").json()
    assert r["matches"][0]["intact"] and r["matches"][0]["type"] == "job_issued"
    assert anon.get("/api/check/zzzz").json()["valid_format"] is False


def test_rates_and_settings(owner, app_ctx):
    today = app_ctx.clock.today().isoformat()
    assert owner.post("/api/rates", json={"date": today, "karat": 22, "rupees_per_g": "12400", "source": "IBJA"}) \
        .status_code == 201
    rates = owner.get("/api/rates").json()
    assert any(r["date"] == today and r["paise_per_g"] == 1_240_000 for r in rates)
    future = (app_ctx.clock.today() + timedelta(days=2)).isoformat()
    assert owner.post("/api/rates", json={"date": future, "karat": 22, "rupees_per_g": "1", "source": "x"}) \
        .status_code == 400
    assert owner.put("/api/shop/settings", json={"loss_tolerance_g": "0.050"}).status_code == 200
    assert owner.get("/api/auth/me").json()["loss_tolerance_mg"] == 50


def test_add_karigar_validation(owner):
    ok = owner.post("/api/karigars", json={"name": "Mohan Lal", "phone": "98200 11111", "language": "hi",
                                           "calls_consent": True})
    assert ok.status_code == 201 and ok.json()["phone"] == "+919820011111"
    dup = owner.post("/api/karigars", json={"name": "Someone", "phone": "+91 98200 11111"})
    assert dup.status_code == 409
    bad = owner.post("/api/karigars", json={"name": "X", "phone": "12345"})
    assert bad.status_code in (400, 422)
    no_consent = owner.post("/api/karigars", json={"name": "Y", "phone": "9820022222", "data_consent": False})
    assert no_consent.status_code == 400


def test_job_input_validation(owner, ramesh, app_ctx):
    base = {"karigar_id": ramesh, "item": "haar", "karat": 22, "weight_g": "62.4", "wastage_pct": "8",
            "due_date": (app_ctx.clock.today() + timedelta(days=5)).isoformat()}
    for patch, status in (
        ({"weight_g": "62.4001"}, 422), ({"weight_g": 62.4}, 422), ({"weight_g": "-1"}, 422),
        ({"weight_g": "20000"}, 400), ({"karat": 19}, 422), ({"wastage_pct": "45"}, 400),
        ({"due_date": "2020-01-01"}, 400), ({"karigar_id": "kar_nobody"}, 404), ({"extra": 1}, 422),
    ):
        r = owner.post("/api/jobs", json={**base, **patch})
        assert r.status_code == status, (patch, r.status_code, r.text)
        assert "error" in r.json()


def test_calls_respect_consent(owner, app_ctx, ramesh):
    owner.put(f"/api/karigars/{ramesh}/consent", json={"calls_consent": False})
    due = (app_ctx.clock.today() + timedelta(days=3)).isoformat()
    job = owner.post("/api/jobs", json={"karigar_id": ramesh, "item": "chain", "karat": 22, "weight_g": "10",
                                        "wastage_pct": "5", "due_date": due}).json()
    r = owner.post(f"/api/jobs/{job['id']}/calls", json={"purpose": "manual"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "no_consent"


def test_demo_create_job_and_reset(owner):
    r = owner.post("/api/demo/create-job").json()
    assert r["job_id"]
    assert owner.get("/api/demo/state").json()["demo_job"]["id"] == r["job_id"]
    assert owner.post("/api/demo/reset").json()["ok"]
    assert owner.get("/api/ledger/verify").json()["ok"]


def test_demo_ring_reuses_active_ring_and_clears_stale_calls(owner, anon, app_ctx, ramesh_portal):
    made = owner.post("/api/demo/create-job").json()
    job_id = made["job_id"]
    owner.post("/api/demo/jump", json={"job_id": job_id, "days_before_due": 1})
    state = owner.get("/api/demo/state").json()
    assert state["ringing"] and state["ringing"]["job_id"] == job_id

    # Clicking Ring now right after Jump clock re-rings the open call instead of failing with 409.
    r1 = owner.post("/api/demo/ring")
    assert r1.status_code == 200
    assert r1.json()["already_ringing"] is True and r1.json()["call_id"] == state["ringing"]["id"]

    # After 60 s without an answer, polling or placing a new call expires the stale ring automatically.
    app_ctx.clock.set_offset(app_ctx.clock.offset_s + 70)
    assert anon.get(f"/api/k/{ramesh_portal}/calls/active").json()["ringing"] is None
    manual = owner.post(f"/api/jobs/{job_id}/calls", json={"purpose": "manual"})
    assert manual.status_code == 200 and "/phone/" in manual.json()["phone_url"]

    # An abandoned in-progress call or prior attempts do not block Demo Ring now.
    agent_calls.open_verified(app_ctx, manual.json()["call_id"])
    r2 = owner.post("/api/demo/ring")
    assert r2.status_code == 200 and r2.json()["already_ringing"] is False

    # Resetting the demo clock cleans up future-dated ringing calls placed under the jumped clock.
    owner.post("/api/demo/clock/reset")
    assert anon.get(f"/api/k/{ramesh_portal}/calls/active").json()["ringing"] is None
