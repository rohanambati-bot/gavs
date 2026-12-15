"""The features brief 2.2 asks for beyond the core: one karigar across several jewellers, the agent's desk (plan,
done, waiting for the owner, recovered), how long karigars wait for pay, his UPI ID, the refiner's report, and
actions queued offline that are recorded exactly once."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.context import build_context
from app.integrations.whatsapp import InboundMessage
from app.main import create_app
from app.seed import RAMESH, RAMESH_AT_RAO, SECOND_SHOP_ID, seed_demo
from app.services import desk, directory, records
from app.services.inbound import handle_inbound
from app.services.links import portal_token
from tests.conftest import make_settings, next_fifth

RAMESH_PHONE = "+99900000014"


@pytest.fixture
def two_shops(tmp_path):
    ctx = build_context(make_settings(tmp_path))
    seed_demo(ctx, demo_pins=False)  # with the second shop
    return ctx


def login(client, shop_id):
    r = client.post("/api/auth/login", json={"shop_id": shop_id, "passcode": "2026"})
    assert r.status_code == 200, r.text
    return client


# ------------------------------------------------------------------ one karigar, several jewellers


def test_his_own_page_shows_both_jewellers_but_each_shop_sees_only_its_own(two_shops):
    app = create_app(two_shops.settings, ctx=two_shops)
    with TestClient(app, base_url="http://api.test") as c:
        page = c.get(f"/api/k/{portal_token(two_shops.settings, RAMESH)}").json()
        assert page["shop"]["name"] == "Sharma Jewellers"
        assert [o["shop"]["name"] for o in page["other_shops"]] == ["Rao Jewellers"]
        assert {j["item"] for j in page["other_shops"][0]["jobs"]} == {"bracelet", "tops"}
        rao_jobs = login(c, SECOND_SHOP_ID).get("/api/jobs").json()
    assert rao_jobs and all(j["karigar"]["id"] == RAMESH_AT_RAO for j in rao_jobs)  # nothing from Sharma Jewellers


def test_a_number_typed_by_another_shop_is_not_linked_until_he_confirms_a_parchi_there(two_shops):
    from app.db import write_begin

    with write_begin(two_shops.engine) as conn:
        directory.create_shop(conn, two_shops.clock, shop_id="shop_x", name="X", name_local=None, owner_name="X",
                              owner_phone=None, language="hi", passcode="2026", loss_tolerance_mg=20)
        directory.create_karigar(conn, two_shops.clock, two_shops.settings, shop_id="shop_x", name="Ramesh",
                                 phone=RAMESH_PHONE)
        k = directory.get_karigar(conn, RAMESH)
        linked = {r["shop_id"] for r in directory.linked_karigars(conn, k)}
    assert linked == {SECOND_SHOP_ID}  # shop_x never had a parchi confirmed by him


def test_live_portals_and_lender_shares_require_each_shop_link(two_shops):
    from app.db import write_begin
    from app.seed import SALIM

    two_shops.settings.demo_mode = False
    root = "/api/k/" + portal_token(two_shops.settings, RAMESH)
    second = portal_token(two_shops.settings, RAMESH_AT_RAO)
    wrong_person = portal_token(two_shops.settings, SALIM)
    with TestClient(create_app(two_shops.settings, ctx=two_shops)) as client:
        assert client.get(root).json()["other_shops"] == []
        for proof in (wrong_person, "a" * 32):
            assert client.post(root + "/shops", json={"portals": [proof]}).status_code == 400
            assert client.post(root + "/record-share", json={"portals": [proof]}).status_code == 400
        selection = {"portals": [second, second]}
        combined = client.post(root + "/shops", json=selection).json()
        assert [s["shop"]["name"] for s in combined["other_shops"]] == ["Rao Jewellers"]
        for body, count in (({}, 1), (selection, 2)):
            share = client.post(root + "/record-share", json=body)
            assert share.status_code == 201
            target = "/api/r/" + share.json()["url"].rsplit("/", 1)[1]
            assert client.get(target).json()["jewellers"] == count
        assert not client.get(root).json()["other_shops"]
        with write_begin(two_shops.engine) as conn:
            directory.erase_karigar(conn, two_shops.clock, RAMESH_AT_RAO, shop_id=SECOND_SHOP_ID)
        assert client.get(target).json()["jewellers"] == 1
        assert client.delete(root + "/record-share").json()["revoked"] == 2
        assert client.get(target).status_code == 404


def test_a_button_reaches_the_shop_of_its_job_even_when_the_other_shop_wrote_last(two_shops):
    from sqlalchemy import select

    from app.db import jobs

    with two_shops.engine.connect() as conn:
        bapi_job = conn.execute(select(jobs.c.id, jobs.c.state).where(jobs.c.status == "issued")
                                .order_by(jobs.c.id)).first()
        rao_open = conn.execute(select(jobs.c.id).where(jobs.c.karigar_id == RAMESH_AT_RAO,
                                                        jobs.c.status == "confirmed")).scalar()
    assert bapi_job and rao_open
    # Ramesh's Sharma row: a fresh job, so a button for it must reach Sharma Jewellers, not Rao.
    from datetime import timedelta

    from app.services import jobs as cmd

    out = cmd.issue_job(two_shops, shop_id="shop_sharma", karigar_id=RAMESH, item="chain", karat=22, gross_mg=10_000,
                        wastage_bp=500, labour_paise=0, due_date=two_shops.clock.today() + timedelta(days=5))
    res = handle_inbound(two_shops, InboundMessage(from_phone=RAMESH_PHONE, provider_message_id="w1", kind="button",
                                                   button_id=f"c:{out.job['job_id']}:{out.job['version_seq']}"))
    assert res["result"] == "confirmed"


def test_the_work_record_counts_every_jeweller(two_shops):
    rec = records.work_record(two_shops, RAMESH)
    assert rec["jobs_completed"] == 5 and rec["jewellers"] == 2  # 4 at Sharma, 1 at Rao
    assert rec["upi_payments"] == 5 and rec["paid_within_days"] is not None
    assert "Sharma" not in str(rec) and "Rao" not in str(rec)  # totals only, no shop names


# ------------------------------------------------------------------ the agent's desk and days to pay


def test_the_desk_shows_the_plan_what_waits_for_the_owner_and_that_it_is_paused(seeded):
    out = desk.agent_desk(seeded, "shop_sharma")
    kinds = {p["kind"] for p in out["plan"]}
    assert out["paused"] is True  # the scheduler is off unless switched on deliberately
    assert {"call_overdue", "nudge_pay", "nightly"} <= kinds
    assert any(w["kind"] == "pay" and w["amount_paise"] > 0 for w in out["waiting"])  # Salim's settled job
    assert all(p["at"] for p in out["plan"])
    assert out["plan"] == sorted(out["plan"], key=lambda p: p["at"])


def test_the_desk_lists_a_finished_call_and_a_recovery(app_ctx, demo_job, ramesh):
    from app.agent import calls as agent_calls
    from app.agent.trace import append
    from app.db import write_begin

    with write_begin(app_ctx.engine) as conn:
        directory.set_call_consent(conn, app_ctx.clock, ramesh, True)
    cid = agent_calls.place_call(app_ctx, job_id=demo_job["id"], purpose="due_tomorrow", enforce_hours=False)["call_id"]
    agent_calls.open_verified(app_ctx, cid)
    with write_begin(app_ctx.engine) as conn:  # as if Lyzr had failed on a turn and the script took it
        from sqlalchemy import update

        from app.db import calls

        conn.execute(update(calls).where(calls.c.id == cid).values(state={"policy": "lyzr", "verified": True}))
        append(conn, cid, [{"t": app_ctx.clock.now_iso(), "kind": "brain", "via": "script", "ms": 5, "errors": ["x"]}])
    agent_calls.hang_up(app_ctx, cid)
    out = desk.agent_desk(app_ctx, "shop_sharma", job_id=demo_job["id"])
    assert any(d["kind"] == "call" for d in out["done"])
    assert out["recovered"] and out["recovered"][0]["failed"] == "lyzr" and out["recovered"][0]["next"] == "script"


def test_days_to_pay(seeded):
    out = desk.pay_days(seeded, "shop_sharma")
    assert out["avg_days"] is not None and out["avg_days"] >= 1  # Ramesh was paid two days after each settlement
    assert out["unpaid_jobs"] >= 1 and out["longest_unpaid_days"] is not None  # Salim's pay is still waiting


def test_desk_and_today_routes(owner):
    assert "plan" in owner.get("/api/agent/desk").json()
    assert "avg_days" in owner.get("/api/today").json()["pay_days"]


# ------------------------------------------------------------------ UPI ID


def test_upi_id_is_checked_shown_to_the_owner_and_erased_with_him(owner, ramesh):
    assert owner.put(f"/api/karigars/{ramesh}/upi", json={"upi_id": "not a upi"}).status_code == 400
    assert owner.put(f"/api/karigars/{ramesh}/upi", json={"upi_id": "ramesh.soni@okhdfc"}).json()["upi_id"] \
        == "ramesh.soni@okhdfc"
    got = owner.get(f"/api/karigars/{ramesh}").json()
    assert got["upi_id"] == "ramesh.soni@okhdfc" and got["pin"] in ("unset", "set", "locked")
    assert owner.delete(f"/api/karigars/{ramesh}/personal-data").status_code == 200
    assert owner.get(f"/api/karigars/{ramesh}").json()["upi_id"] is None


# ------------------------------------------------------------------ the refiner's report


def test_refiner_link_report_and_apply_rerun_the_loss_check(owner, anon, demo_job):
    jid = demo_job["id"]
    r = owner.post(f"/api/jobs/{jid}/returns", json={"piece_g": "52.310", "scrap_g": "2.940", "dust_g": "0.538",
                                                      "final": True})
    assert r.status_code == 200
    before = r.json()["state"]["loss"]["excess_mg"]
    assert before == 1620
    made = owner.post(f"/api/jobs/{jid}/refiner").json()
    assert owner.post(f"/api/jobs/{jid}/refiner").json() == made
    token = made["url"].rsplit("/", 1)[1]
    view = anon.get(f"/api/f/{token}").json()
    assert view["dust_mg"] == 538 and "karigar" not in view and "Ramesh" not in str(view)  # no name, no money
    assert anon.post(f"/api/f/{token}", data={"fine_g": "0.900"}).status_code == 400  # more than the dust sent
    assert anon.post(f"/api/f/{token}", data={"fine_g": "0.410"},
                     files={"photo": ("memo.ogg", b"OggSsample", "audio/ogg")}).status_code == 415
    image = bytes.fromhex("89504e470d0a1a0a") + b"synthetic assay"
    report = anon.post(f"/api/f/{token}", data={"fine_g": "0.410", "note": "assay 76%"},
                       files={"photo": ("memo.png", image, "image/png")})
    assert report.json()["fine_mg"] == 410
    upload = anon.get(f"/api/f/{token}").json()["report"]["upload_id"]
    assert anon.get(f"/api/uploads/{upload}").status_code == 401
    assert owner.get(f"/api/uploads/{upload}").content == image
    # A new weighing can reduce the dust available between reporting and applying.
    correction = {"target_seq": r.json()["state"]["returns"][-1]["seq"], "reason": "weighed again"}
    proposed = owner.post(f"/api/jobs/{jid}/corrections", json={**correction, "dust_g": "0.350"})
    assert proposed.is_success
    assert proposed.json()["state"]["returns"][-1]["dust_mg"] == 538
    worker_path = f"/api/p/{demo_job['token']}/term-change"
    seq = proposed.json()["state"]["term_changes"][-1]["seq"]
    assert anon.post(worker_path, json={"proposal_seq": seq, "approve": True}).is_success
    apply_url = f"/api/jobs/{jid}/refiner/{made['id']}/apply"
    assert owner.post(apply_url).status_code == 400
    assert anon.get(f"/api/f/{token}").json()["applied"] is False
    assert anon.post(f"/api/f/{token}", data={"fine_g": "0.310"}).is_success
    assert anon.get(f"/api/f/{token}").json()["report"]["upload_id"] == upload
    assert owner.get("/api/agent/desk").json()["waiting"][-1]["kind"] in ("refiner", "settle", "pay", "date")
    proposed = owner.post(apply_url).json()
    assert proposed["refiner"][0]["applied_at"] is None
    seq = proposed["state"]["term_changes"][-1]["seq"]
    assert anon.post(worker_path, json={"proposal_seq": seq, "approve": True}).is_success
    job = owner.get(f"/api/jobs/{jid}").json()
    assert job["refiner"][0]["applied_at"] and job["state"]["loss"] is not None
    assert job["refiner"][0]["url"] == made["url"] and job["refiner"][0]["dust_mg"] == 350
    assert anon.post(f"/api/f/{token}", data={"fine_g": "0.400"}).status_code == 409  # used: cannot change now


def test_refiner_needs_unrefined_dust_after_the_return(owner, demo_job):
    assert owner.post(f"/api/jobs/{demo_job['id']}/refiner").status_code == 409  # not back yet


# ------------------------------------------------------------------ queued offline, sent twice, recorded once


def test_an_issue_sent_twice_with_the_same_key_is_recorded_once(owner, ramesh, app_ctx):
    body = {"karigar_id": ramesh, "item": "chain", "karat": 22, "weight_g": "10", "wastage_pct": "5",
            "due_date": next_fifth(app_ctx.clock.today()).isoformat()}
    before = len(owner.get("/api/jobs").json())
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    gate = Barrier(2)
    headers = {"Idempotency-Key": "offline-0001-abcd"}

    def submit():
        gate.wait(timeout=10)
        return owner.post("/api/jobs", json=body, headers=headers)

    with ThreadPoolExecutor(max_workers=2) as pool:
        submissions = [pool.submit(submit) for _ in range(2)]
        a, b = (future.result(timeout=30) for future in submissions)
    assert a.status_code == b.status_code == 201 and a.json() == b.json()
    assert sum(r.headers.get("Idempotent-Replay") == "true" for r in [a, b]) == 1
    assert owner.post("/api/jobs", json={**body, "weight_g": "11"}, headers=headers).status_code == 409
    assert len(owner.get("/api/jobs").json()) == before + 1
    reused = owner.post(f"/api/jobs/{a.json()['id']}/returns", json={"piece_g": "9", "final": True},
                        headers={"Idempotency-Key": "offline-0001-abcd"})
    assert reused.status_code == 409
    assert owner.post("/api/jobs", json=body, headers={"Idempotency-Key": "bad key!"}).status_code == 400


# ------------------------------------------------------------------ hallmark (HUID) on the returned piece


def test_a_hallmark_huid_is_recorded_on_the_return(owner, demo_job):
    jid = demo_job["id"]
    bad = owner.post(f"/api/jobs/{jid}/returns", json={"piece_g": "52.310", "final": True, "huid": "ab-12"})
    assert bad.status_code in (400, 422)
    r = owner.post(f"/api/jobs/{jid}/returns", json={"piece_g": "52.310", "scrap_g": "2.940", "dust_g": "0.538",
                                                      "final": True, "huid": "ab12c3"})
    assert r.status_code == 200 and r.json()["state"]["returns"][0]["huid"] == "AB12C3"
    ev = next(e for e in r.json()["timeline"] if e["type"] == "return_logged")
    assert ev["payload"]["huid"] == "AB12C3"  # in the hashed record, so the karigar's receipt code covers it


# ------------------------------------------------------------------ the shared demo resets every night


def test_the_nightly_reset_puts_the_clock_back_and_reseeds(app_ctx, demo_job):
    from app.services.demo_reset import NightlyReset, reset_demo

    app_ctx.clock.set_offset(3 * 86_400)
    out = reset_demo(app_ctx)
    assert app_ctx.clock.offset_s == 0 and out["shop_id"] == "shop_sharma"
    nightly = NightlyReset(app_ctx)
    nightly.start()  # off unless DEMO_NIGHTLY_RESET is set
    assert nightly._sched is None
    app_ctx.settings.demo_nightly_reset = True
    nightly.start()
    try:
        job = nightly._sched.get_job("demo_nightly_reset")
        assert job is not None and "hour='3'" in str(job.trigger)
    finally:
        nightly.stop()
        app_ctx.settings.demo_nightly_reset = False


# ------------------------------------------------------------------ questions in plain words, from the record


@pytest.mark.parametrize("q,intent", [
    ("Which karigar is late most often?", "late"), ("sabse zyada der kaun karta hai", "late"),
    ("How much gold is with karigars?", "gold"), ("kiske paas kitna sona hai", "gold"),
    ("Whom do I owe, and how much?", "owe"), ("ಯಾರಿಗೆ ಎಷ್ಟು ಬಾಕಿ?", "owe"),
    ("Who loses the most gold over wastage?", "wastage"), ("What is due this week?", "due"),
    ("How long do karigars wait for pay?", "pay"), ("what is the weather", None),
])
def test_questions_find_their_topic(q, intent):
    from app.services.ask import intent_of

    assert intent_of(q) == intent


def test_answers_use_only_numbers_from_the_record(seeded):
    import re

    from app.services.ask import ask

    owe = ask(seeded, "shop_sharma", "Whom do I owe?")
    gold = ask(seeded, "shop_sharma", "How much gold is with karigars?", lang="hi")
    late = ask(seeded, "shop_sharma", "Which karigar is late most often?")
    with seeded.engine.connect() as conn:
        from app.services import views

        cards = views.list_jobs(seeded, conn, "shop_sharma")
    total_owed = sum(c["owed_paise"] or 0 for c in cards)
    total_gold = sum(c["gold_held_mg"] for c in cards)
    from app.domain.units import format_mg, format_paise

    assert format_paise(total_owed) in owe["answer"] and owe["rows"]
    assert format_mg(total_gold) in gold["answer"] and "सोना" in gold["answer"]
    assert late["intent"] == "late"
    assert re.search(r"\d+ of \d+ jobs", late["answer"]) or late["answer"] == "No karigar has been late so far."
    assert ask(seeded, "shop_sharma", "tell me a joke")["intent"] is None


def test_ask_route(owner):
    r = owner.post("/api/ask", json={"question": "How much gold is with karigars?", "lang": "en"})
    assert r.status_code == 200 and r.json()["intent"] == "gold" and r.json()["via"] == "record"


# ------------------------------------------------------------------ GST job-work papers (drafts for the CA)


def test_the_parchi_carries_a_rule_55_challan_and_itc04_lists_gold_out_and_back(owner, demo_job, app_ctx):
    import csv
    import re

    from app.services.gst import fy_of

    assert owner.put("/api/shop/settings", json={"gstin": "not-a-gstin"}).status_code == 400
    assert owner.put("/api/shop/settings", json={"gstin": "29abcde1234f1z5"}).status_code == 200
    assert owner.get("/api/auth/me").json()["gstin"] == "29ABCDE1234F1Z5"
    ch = owner.get(f"/api/jobs/{demo_job['id']}").json()["challan"]
    assert re.fullmatch(r"JW/\d{4}/\d{5}", ch["no"]) and len(ch["no"]) <= 16
    assert ch["hsn"] == "7108" and ch["gstin"] == "29ABCDE1234F1Z5" and ch["quantity_mg"] == 62_400

    owner.post(f"/api/jobs/{demo_job['id']}/returns",
               json={"piece_g": "52.310", "scrap_g": "2.940", "dust_g": "0.538", "final": True})
    r = owner.get(f"/api/reports/itc04?fy={fy_of(app_ctx.clock.today())[0]}")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    assert r.text.startswith("# DRAFT ITC-04 for your CA")
    rows = list(csv.DictReader(r.text.splitlines()[1:]))
    assert any(x["table"] == "4" and x["challan_no"] == ch["no"] and x["quantity_g"] == "62.400" for x in rows)
    back = [x for x in rows if x["table"] == "5A" and x["original_challan_no"] == ch["no"]]
    assert any(x["quantity_g"] == "55.788" for x in back) and any(x["losses_g"] == "6.612" for x in back)
    assert owner.get("/api/reports/itc04?fy=2026&half=3").status_code == 400
    assert owner.put("/api/shop/settings", json={"gstin": ""}).status_code == 200
    assert owner.get("/api/auth/me").json()["gstin"] is None


def test_itc04_counts_a_job_s_losses_once_after_a_refiner_recheck(owner, demo_job, app_ctx):
    """Caught live on 4 Dec: a refiner's report re-ran the loss check and the draft listed the losses twice."""
    import csv

    from app.services.gst import fy_of

    jid = demo_job["id"]
    owner.post(f"/api/jobs/{jid}/returns", json={"piece_g": "52.310", "scrap_g": "2.940", "dust_g": "0.538",
                                                 "final": True})
    made = owner.post(f"/api/jobs/{jid}/refiner").json()
    owner.post(f"/api/f/{made['url'].rsplit('/', 1)[1]}", data={"fine_g": "0.410"})
    pending = owner.post(f"/api/jobs/{jid}/refiner/{made['id']}/apply").json()
    seq = pending["state"]["term_changes"][-1]["seq"]
    assert owner.post(f"/api/p/{demo_job['token']}/term-change", json={
        "proposal_seq": seq, "approve": True}).is_success
    ch = owner.get(f"/api/jobs/{jid}").json()["challan"]["no"]
    text = owner.get(f"/api/reports/itc04?fy={fy_of(app_ctx.clock.today())[0]}").text
    losses = [x["losses_g"] for x in csv.DictReader(text.splitlines()[1:])
              if x["original_challan_no"] == ch and x["losses_g"]]
    assert losses == ["6.139"]
