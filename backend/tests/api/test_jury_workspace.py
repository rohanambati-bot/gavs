from urllib.parse import urlsplit

import pytest
from fastapi import Response
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update

from app.api import channels
from app.db import jobs, karigars, shops, write_begin
from app.main import create_app
from app.services.links import parchi_url, portal_token


@pytest.fixture(autouse=True)
def jury_pin_pepper(app_ctx):
    app_ctx.settings.pin_pepper = "test-jury-pepper-that-never-leaves-the-fixture"


def test_jury_start_creates_isolated_repeatable_workspaces(owner, anon, app_ctx, shop_id, demo_job):
    original_id = demo_job["id"]
    old_cookie = owner.cookies.get("hgh_session")
    with app_ctx.engine.connect() as conn:
        old_count = conn.execute(select(func.count()).select_from(jobs).where(jobs.c.shop_id == shop_id)).scalar_one()
    first = owner.post("/api/demo/jury/start", json={"language": "te"})
    assert first.status_code == 201
    first = first.json()
    assert first["demo"] and first["pin_hint"] == "2468"
    assert owner.get("/api/auth/me").json()["shop_id"] == first["shop_id"]
    assert owner.get(f"/api/jobs/{original_id}").status_code == 404
    detail = owner.get(f"/api/jobs/{first['job_id']}").json()
    assert detail["status"] == "issued" and detail["state"]["issues"][0]["gross_mg"] == 62400
    assert detail["labour_paise"] == 2500000
    assert owner.get(f"/api/check/{first['receipt']['code']}").json()["matches"][0]["intact"]
    assert anon.get("/api" + urlsplit(first["portal_url"]).path).status_code == 200
    assert owner.get("/api/ledger/verify").json()["ok"]
    for method, path in (("get", "/api/demo/state"), ("post", "/api/demo/reset"),
                         ("post", "/api/demo/clock/reset"), ("post", "/api/demo/jump")):
        assert getattr(owner, method)(path).status_code == 403
    anon.cookies.set("hgh_session", old_cookie)
    assert anon.get(f"/api/jobs/{first['job_id']}").status_code == 404
    assert anon.get(f"/api/jobs/{original_id}").status_code == 200
    second = owner.post("/api/demo/jury/start").json()
    assert second["shop_id"] != first["shop_id"] and second["job_id"] != first["job_id"]
    assert owner.get(f"/api/jobs/{first['job_id']}").status_code == 404
    with app_ctx.engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(jobs).where(jobs.c.shop_id == shop_id)).scalar_one() == old_count
        assert conn.execute(select(shops.c.id).where(shops.c.id == first["shop_id"])).scalar_one()
    # The existing receipt still resolves, proving this did not reset or mutate the old tenant.
    assert anon.get("/api" + urlsplit(parchi_url(app_ctx.settings, original_id)).path).status_code == 200


@pytest.mark.parametrize("channel", ["whatsapp", "telephony"])
def test_jury_start_refuses_live_provider_before_any_writes(owner, app_ctx, channel):
    with app_ctx.engine.connect() as conn:
        before = conn.execute(select(func.count()).select_from(shops)).scalar_one()
    if channel == "whatsapp":
        app_ctx.whatsapp.name = "meta"
    else:
        app_ctx.settings.telephony_provider = "plivo"
    response = owner.post("/api/demo/jury/start")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "jury_requires_simulators"
    with app_ctx.engine.connect() as conn:
        assert conn.execute(select(func.count()).select_from(shops)).scalar_one() == before


def test_jury_start_is_not_available_outside_demo(settings, app_ctx):
    settings.demo_mode = False
    with TestClient(create_app(settings, ctx=app_ctx)) as client:
        assert client.post("/api/demo/jury/start").status_code == 404


def test_jury_start_requires_owner_login(anon):
    assert anon.post("/api/demo/jury/start").status_code == 401


def test_public_jury_entry_needs_no_credentials_and_cannot_reach_seed_data(anon, demo_job):
    assert anon.get("/api/auth/me").status_code == 401
    entry = anon.post("/api/demo/jury/enter", json={"language": "te"})
    assert entry.status_code == 201
    practice = entry.json()
    assert anon.get("/api/auth/me").json()["shop_id"] == practice["shop_id"]
    assert anon.get(f"/api/jobs/{demo_job['id']}").status_code == 404
    assert anon.get(f"/api/jobs/{practice['job_id']}").status_code == 200
    assert anon.post("/api/demo/reset").status_code == 403
    second = anon.post("/api/demo/jury/enter", json={}).json()
    assert second["job_id"] != practice["job_id"]
    assert anon.get(f"/api/jobs/{practice['job_id']}").status_code == 404


def test_public_jury_entry_checks_origin_and_paid_service_configuration(anon, app_ctx):
    path = "/api/demo/jury/enter"
    assert anon.post(path, json={}, headers={"Origin": "http://other.test"}).status_code == 403
    app_ctx.settings.gemini_api_key_secondary = "fixture"
    assert anon.post(path, json={}).status_code == 409
    assert anon.get("/api/auth/me").status_code == 401


DEMO_LOGIN = {"shop_id": "demo", "passcode": "try-hisab"}


def _sign_in(client):
    response = client.post("/api/auth/login", json=DEMO_LOGIN)
    assert response.status_code == 200, response.json()
    return response.json()["shop_id"]


def test_public_demo_login_creates_a_fresh_workspace_each_time(anon, demo_job):
    assert anon.post("/api/auth/login", json={**DEMO_LOGIN, "passcode": "wrong"}).status_code == 401
    assert anon.post("/api/auth/login", json={"shop_id": "admin", "passcode": "admin123"}).status_code == 401
    assert anon.post("/api/auth/login", json={**DEMO_LOGIN, "username": "owner"}).status_code == 401
    first = _sign_in(anon)
    assert anon.get("/api/auth/me").json()["shop_id"] == first
    first_job = anon.get("/api/jobs").json()[0]["id"]
    assert anon.get(f"/api/jobs/{demo_job['id']}").status_code == 404
    assert _sign_in(anon) != first
    assert anon.get(f"/api/jobs/{first_job}").status_code == 404
    assert anon.get("/api/jobs").json()[0]["id"] != first_job


def test_demo_login_cannot_read_or_mutate_foreign_jobs_karigars_or_settlements(client, anon):
    _sign_in(anon)
    foreign = anon.get("/api/jobs").json()[0]
    job_id = foreign["id"]
    before = anon.get(f"/api/jobs/{job_id}").json()["state"]
    karigar_id = before["karigar_id"]
    _sign_in(client)
    assert client.get(f"/api/jobs/{job_id}").status_code == 404
    assert client.get(f"/api/karigars/{karigar_id}").status_code == 404
    assert client.post(f"/api/jobs/{job_id}/top-up", json={"weight_g": "1"}).status_code == 404
    assert client.put(f"/api/karigars/{karigar_id}/upi", json={"upi_id": "worker@bank"}).status_code == 404
    assert client.post(f"/api/jobs/{job_id}/settlement", json={"option": "absorb"}).status_code == 404
    assert client.post(f"/api/p/{job_id}/settlement", json={"approve": True, "proposal_seq": 1}).status_code == 404
    assert anon.get(f"/api/jobs/{job_id}").json()["state"] == before
    assert anon.get(f"/api/karigars/{karigar_id}").json()["upi_id"] is None


def test_demo_receipt_requires_its_workspace_session(client, anon):
    _sign_in(client)
    job = client.get("/api/jobs").json()[0]
    job_detail = client.get(f"/api/jobs/{job['id']}").json()
    parchi = "/api" + urlsplit(job_detail["parchi_url"]).path
    code = client.get(parchi).json()["receipt"]["code"]
    path = f"/api/check/{code}"
    own = client.get(path)
    assert own.json()["matches"][0]["intact"]
    assert own.headers["Cache-Control"] == "private, no-store"
    assert anon.get(path).json()["matches"] == []
    other = _sign_in(anon)
    assert anon.get(path).json()["matches"] == []
    assert anon.get(path).json()["sent_but_missing"] == 0
    assert anon.get(f"/api/check/{job['id']}").json()["matches"] == []
    assert client.get("/api/auth/me").json()["shop_id"] != other


def test_demo_worker_portals_do_not_link_matching_phones_across_workspaces(client, anon, app_ctx):
    from app.services import jobs as commands

    first = _sign_in(client)
    second = _sign_in(anon)
    with write_begin(app_ctx.engine) as conn:
        first_worker = conn.execute(select(karigars.c.id, karigars.c.phone).where(
            karigars.c.shop_id == first, karigars.c.name.like("Ramesh%"))).one()
        second_worker = conn.scalar(select(karigars.c.id).where(karigars.c.shop_id == second,
                                                                karigars.c.name.like("Ramesh%")))
        conn.execute(update(karigars).where(karigars.c.id == second_worker).values(phone=first_worker.phone))
    for browser, worker in ((client, first_worker.id), (anon, second_worker)):
        own_job = next(j["id"] for j in browser.get("/api/jobs").json()
                       if j["karigar"]["id"] == worker and j["status"] == "issued")
        commands.karigar_confirm(app_ctx, job_id=own_job, version_seq=None, channel="jury_test")
    for browser, worker in ((client, first_worker.id), (anon, second_worker)):
        code = portal_token(app_ctx.settings, worker)
        assert browser.get(f"/api/k/{code}").json()["other_shops"] == []


def test_demo_sse_uses_the_signed_workspace_and_rejects_foreign_ids(client, anon, monkeypatch):
    foreign = _sign_in(anon)
    job = anon.get("/api/jobs").json()[0]
    karigar_id = anon.get("/api/karigars").json()[0]["id"]
    own = _sign_in(client)
    subscribed = []

    async def record_topics(request, ctx, *topics):
        subscribed.append(topics)
        return Response(media_type="text/event-stream")

    monkeypatch.setattr(channels, "_sse", record_topics)
    params = {"shop_id": foreign, "topic": f"shop:{foreign}"}
    assert client.get("/api/stream", params=params, headers={"X-Shop-Id": foreign}).status_code == 200
    assert client.get(f"/api/stream/p/{job['id']}").status_code == 404
    assert client.get(f"/api/stream/k/{karigar_id}").status_code == 404
    assert subscribed == [(f"shop:{own}", f"owner:{own}")]


def test_demo_login_cannot_administer_shops_or_monitoring(client, anon):
    foreign = _sign_in(anon)
    _sign_in(client)
    assert client.put("/api/shop/settings", json={"loss_tolerance_g": "0.1"}).status_code == 403
    rate = {"date": "2026-01-01", "karat": 22, "rupees_per_g": "12000", "source": "Test"}
    assert client.post("/api/rates", json=rate).status_code == 403
    assert client.post("/api/ledger/backup").status_code == 403
    assert client.post("/api/ledger/fingerprint").status_code == 403
    assert client.post("/api/demo/reset", json={"shop_id": foreign}).status_code == 403
    assert client.post("/api/demo/tick").status_code == 403
    assert client.get("/api/staff").status_code == 404
    assert client.post("/api/staff", json={}).status_code == 404
    assert client.get("/api/metrics").status_code == 404
    assert client.get("/api/ready").json() == {"ok": True}
    assert anon.get("/api/jobs").json()


def test_demo_workspace_creation_is_rate_limited_across_entry_points(client, app_ctx):
    with app_ctx.engine.connect() as conn:
        before = conn.scalar(select(func.count()).select_from(shops))
    for _ in range(9):
        assert client.post("/api/demo/jury/enter", json={}).status_code == 201
    _sign_in(client)
    for path, body in (("/api/auth/login", DEMO_LOGIN), ("/api/demo/jury/start", {}), ("/api/demo/jury/enter", {})):
        response = client.post(path, json=body)
        assert response.status_code == 429
        assert response.json()["error"]["code"] == "rate_limited"
    with app_ctx.engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(shops)) == before + 10


def test_public_demo_credentials_do_not_sign_in_outside_demo(anon, app_ctx, monkeypatch):
    monkeypatch.setattr(app_ctx.settings, "demo_mode", False)
    response = anon.post("/api/auth/login", json=DEMO_LOGIN)
    assert response.status_code == 401
    assert anon.get("/api/auth/me").status_code == 401


def test_jury_never_queues_live_messages_or_places_live_calls(owner, app_ctx):
    from app.agent.calls import CallRefused, place_call
    from app.db import messages
    from app.services import jobs as commands

    jury = owner.post("/api/demo/jury/start").json()
    # A future provider switch must not turn synthetic jury work into real communications.
    app_ctx.whatsapp.name = "meta"
    app_ctx.settings.telephony_provider = "plivo"
    with pytest.raises(CallRefused, match="never places real calls"):
        place_call(app_ctx, job_id=jury["job_id"], purpose="manual", enforce_hours=False)
    commands.karigar_confirm(app_ctx, job_id=jury["job_id"], version_seq=None, channel="jury_test")
    with app_ctx.engine.connect() as conn:
        providers = conn.execute(select(messages.c.provider).where(messages.c.shop_id == jury["shop_id"])).scalars().all()
    assert providers and set(providers) == {"simulator"}


def test_reservation_switches_no_session_and_is_redeemed_once(anon, app_ctx, demo_job):
    from fastapi.testclient import TestClient as Client

    assert anon.get("/api/auth/me").status_code == 401
    reserved = anon.post("/api/demo/jury/reserve", json={"language": "en"})
    assert reserved.status_code == 201
    assert "hgh_session" not in anon.cookies and anon.get("/api/auth/me").status_code == 401  # nothing switched yet
    token = reserved.json()["reservation"]
    entry = anon.post("/api/demo/jury/enter", json={"language": "en", "reservation": token}).json()
    assert anon.get("/api/auth/me").json()["shop_id"] == entry["shop_id"]
    assert "bootstrap" not in entry  # the reservation already carried the first screen
    boot = reserved.json()["bootstrap"]
    assert boot["me"]["shop_id"] == entry["shop_id"] and boot["today"] == anon.get("/api/today").json()
    # A second tab with the same token gets its own workspace, never the first visitor's.
    with Client(anon.app, base_url=str(anon.base_url)) as other:
        again = other.post("/api/demo/jury/enter", json={"language": "en", "reservation": token}).json()
    assert again["shop_id"] != entry["shop_id"]
    # A token for another language, or a forged one, is ignored the same way.
    forged = token[:-2] + ("AA" if not token.endswith("AA") else "BB")
    for body in ({"language": "te", "reservation": token}, {"language": "en", "reservation": forged}):
        fresh = anon.post("/api/demo/jury/enter", json=body).json()
        assert fresh["shop_id"] != entry["shop_id"] and fresh["bootstrap"]["me"]["shop_id"] == fresh["shop_id"]


def test_pool_hands_out_prebuilt_workspaces_once_and_drops_stale_ones(app_ctx, monkeypatch):
    from app.services import jury_pool

    app_ctx.settings.jury_pool_size = 2
    assert jury_pool.refill(app_ctx) == 5  # 2 English + 1 each for hi, kn, te
    assert jury_pool.refill(app_ctx) == 0
    first, second = jury_pool.take(app_ctx, "en"), jury_pool.take(app_ctx, "en")
    assert first and second and first["shop_id"] != second["shop_id"]
    assert jury_pool.take(app_ctx, "en") is None
    assert jury_pool.take(app_ctx, "te")["language"] == "te"
    real = jury_pool.time.time
    monkeypatch.setattr(jury_pool.time, "time", lambda: real() + jury_pool.MAX_AGE_S + 1)
    assert jury_pool.take(app_ctx, "hi") is None  # too old: dropped, never handed out


def test_large_json_responses_are_gzipped(anon):
    entry = anon.post("/api/demo/jury/enter", json={"language": "en"})
    job = anon.get(f"/api/jobs/{entry.json()['job_id']}", headers={"Accept-Encoding": "gzip"})
    assert job.headers.get("content-encoding") == "gzip"


def test_fresh_deduction_gives_the_tour_a_new_job_awaiting_the_karigar(anon, owner):
    anon.post("/api/demo/jury/enter", json={"language": "en"})
    fresh = anon.post("/api/demo/jury/fresh-deduction")
    assert fresh.status_code == 201
    job = anon.get(f"/api/jobs/{fresh.json()['job_id']}").json()
    st = job["state"]["settlement"]
    assert st["option"] == "adjust_pay" and st["adjust_paise"] < 0
    assert st["approvals"]["owner"] and not st["approvals"]["karigar"] and st["dispute"] is None
    assert owner.post("/api/demo/jury/fresh-deduction").json()["error"]["code"] == "practice_only"


def test_karigar_home_carries_rate_and_versions_and_he_can_ask_for_more_days(client, app_ctx):
    from datetime import date, timedelta

    from app.services.links import portal_token

    shop = _sign_in(client)
    with app_ctx.engine.connect() as conn:
        ramesh = conn.scalar(select(karigars.c.id).where(karigars.c.shop_id == shop, karigars.c.name.like("Ramesh%")))
        crew = conn.scalar(select(func.count()).select_from(karigars).where(karigars.c.shop_id == shop))
    assert crew == 4
    home = client.get(f"/api/k/{portal_token(app_ctx.settings, ramesh)}").json()
    assert home["rate"]["source"].startswith("Demo fixture") and home["rate"]["karat"] == 22
    open_job = next(j for j in home["jobs"] if j["status"] == "issued")
    assert {j["status"] for j in home["jobs"]} >= {"issued", "paid"}  # active and past work
    origin = {"Origin": "http://testserver"}
    asked = client.post(f"/api/p/{open_job['parchi_token']}/more-days", json={"days": 2, "reason": "stones late"},
                        headers=origin)
    assert asked.status_code == 200, asked.text
    pending = [p for p in client.get(f"/api/jobs/{open_job['id']}").json()["state"]["due_proposals"]
               if p["status"] == "pending"]
    assert [p["new_date"] for p in pending] == [(date.fromisoformat(open_job["due_date"]) + timedelta(days=2)).isoformat()]
    assert client.post(f"/api/p/{open_job['parchi_token']}/more-days", json={"days": 0}, headers=origin).status_code == 422
    done = client.post(f"/api/p/{open_job['parchi_token']}/confirm", json={"version_seq": open_job["version_seq"]},
                       headers=origin)
    assert done.status_code == 200


def test_an_empty_pool_hands_out_the_lean_shop_so_a_visitor_never_waits_for_the_other_karigars(app_ctx, monkeypatch):
    from app.services import jury_pool

    monkeypatch.setattr(app_ctx.settings, "jury_pool_size", 2)
    monkeypatch.setattr(jury_pool, "refill_soon", lambda ctx: None)  # no background build in this test
    entry = jury_pool.take_or_build(app_ctx, "en")
    with app_ctx.engine.connect() as conn:
        count = conn.scalar(select(func.count()).select_from(karigars).where(karigars.c.shop_id == entry["shop_id"]))
    assert count == 1
    full = jury_pool.build(app_ctx, "en")
    with app_ctx.engine.connect() as conn:
        count = conn.scalar(select(func.count()).select_from(karigars).where(karigars.c.shop_id == full["shop_id"]))
    assert count == 4
