from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db import jobs, shops
from app.main import create_app
from app.services.links import parchi_url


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
    assert anon.get(f"/api/check/{first['receipt']['code']}").json()["matches"][0]["intact"]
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


def test_public_demo_login_uses_an_isolated_shop(anon, demo_job):
    path = "/api/auth/login"
    assert anon.post(path, json={"shop_id": "admin", "passcode": "wrong"}).status_code == 401
    credentials = {"shop_id": "admin", "passcode": "admin123"}
    first = anon.post(path, json=credentials)
    assert first.status_code == 200
    shop_id = first.json()["shop_id"]
    assert anon.get("/api/auth/me").json()["shop_id"] == shop_id
    assert anon.get(f"/api/jobs/{demo_job['id']}").status_code == 404
    second = anon.post(path, json=credentials)
    assert second.status_code == 200
    assert second.json()["shop_id"] != shop_id


def test_public_demo_credentials_do_not_sign_in_outside_demo(anon, app_ctx, monkeypatch):
    monkeypatch.setattr(app_ctx.settings, "demo_mode", False)
    response = anon.post("/api/auth/login", json={"shop_id": "admin", "passcode": "admin123"})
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
