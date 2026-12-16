"""Security: who can reach what, and what the record never holds."""

from __future__ import annotations

import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.security import sign, unsign, verify_meta_signature
from app.db import events, karigars
from app.main import create_app
from app.seed import seed_demo
from app.services import ledger
from tests.conftest import make_settings

OWNER_ROUTES = [
    ("GET", "/api/today"), ("GET", "/api/karigars"), ("GET", "/api/jobs"), ("POST", "/api/jobs"),
    ("GET", "/api/ledger/verify"), ("POST", "/api/voice/parse-job"), ("GET", "/api/rates"),
    ("POST", "/api/demo/reset"), ("POST", "/api/demo/jump"), ("GET", "/api/stream"), ("GET", "/api/sim/owner"),
    ("GET", "/api/stream/ticket"),
]


@pytest.mark.parametrize(("method", "path"), OWNER_ROUTES)
def test_owner_routes_need_login(anon, method, path):
    r = anon.request(method, path, json={})
    assert r.status_code == 401, path
    assert r.json()["error"]["code"] == "login_required"


def test_wrong_passcode_and_rate_limited_login(anon, shop_id):
    for _ in range(10):
        r = anon.post("/api/auth/login", json={"shop_id": shop_id, "passcode": "0000"})
        assert r.status_code == 401
    r = anon.post("/api/auth/login", json={"shop_id": shop_id, "passcode": "0000"})
    assert r.status_code == 429


def test_session_cookie_flags_and_tampering(client, shop_id, passcode, settings):
    r = client.post("/api/auth/login", json={"shop_id": shop_id, "passcode": passcode})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    forged = sign({"shop": "shop_other", "iat": 9_999_999_999}, "not-the-secret")
    client.cookies.set("hgh_session", forged)
    assert client.get("/api/today").status_code == 401
    assert unsign(forged, settings.secret_key, max_age_s=60) is None
    old = sign({"shop": shop_id, "iat": 1}, settings.secret_key)
    assert unsign(old, settings.secret_key, max_age_s=60) is None  # expired


def test_cross_site_writes_are_refused(owner, ramesh):
    r = owner.post("/api/jobs", json={}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "bad_origin"
    r = owner.get("/api/today", headers={"Origin": "https://evil.example"})
    assert r.status_code == 200  # reads are fine; CORS stops the browser from reading the answer


def test_owner_cannot_reach_another_shops_job(owner, app_ctx, demo_job):
    from app.db import write_begin
    from app.services.directory import create_shop

    with write_begin(app_ctx.engine) as conn:
        create_shop(conn, app_ctx.clock, shop_id="shop_other", name="Other", passcode="9999")
    other = TestClient(owner.app, base_url="http://api.test")
    other.post("/api/auth/login", json={"shop_id": "shop_other", "passcode": "9999"})
    assert other.get(f"/api/jobs/{demo_job['id']}").status_code == 404
    assert other.post(f"/api/jobs/{demo_job['id']}/payments", json={"amount_rupees": "1", "date": "2026-11-28",
                                                                    "method": "upi"}).status_code == 404


def test_parchi_tokens_are_unguessable_and_scoped(anon, demo_job):
    assert anon.get("/api/p/not-a-real-token").status_code == 404
    token = demo_job["token"]
    altered = token[:-1] + ("y" if token.endswith("x") else "x")
    assert anon.get(f"/api/p/{altered}").status_code == 404
    assert anon.get(f"/api/p/{'a' * 500}").status_code == 404
    assert len(demo_job["token"]) >= 32
    assert demo_job["id"] not in demo_job["token"]


def test_public_endpoints_are_rate_limited(anon):
    codes = [anon.get("/api/check/7F3A-91C2").status_code for _ in range(22)]
    assert 429 in codes


def test_meta_webhook_signature(client, settings, app_ctx):
    s = make_settings(app_ctx.settings.storage_dir.parent, whatsapp_provider="meta", meta_wa_token="t",
                      meta_wa_phone_number_id="1", meta_wa_app_secret="appsecret", meta_wa_verify_token="vt")
    app = create_app(s, ctx=app_ctx)
    app_ctx.settings = s
    with TestClient(app, base_url="http://api.test") as c:
        body = json.dumps({"entry": []}).encode()
        assert c.post("/api/whatsapp/webhook", content=body).status_code == 401
        assert c.post("/api/whatsapp/webhook", content=body,
                      headers={"X-Hub-Signature-256": "sha256=deadbeef"}).status_code == 401
        good = "sha256=" + hmac.new(b"appsecret", body, hashlib.sha256).hexdigest()
        assert c.post("/api/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": good}).status_code == 200
        ok = c.get("/api/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "vt",
                                                    "hub.challenge": "42"})
        assert ok.status_code == 200 and ok.text == "42"
        assert c.get("/api/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "no",
                                                      "hub.challenge": "42"}).status_code == 403
        # The simulator is switched off when real WhatsApp is configured.
        assert c.post("/api/sim/whatsapp/x/send", json={"text": "hi"}).status_code in (404,)


def test_signature_helper_edge_cases():
    assert not verify_meta_signature(b"x", None, "s")
    assert not verify_meta_signature(b"x", "md5=abc", "s")


def test_events_never_hold_names_or_phone_numbers(owner, anon, demo_job, app_ctx):
    anon.post(f"/api/p/{demo_job['token']}/dispute", json={"text": "galat hai"})
    with app_ctx.engine.connect() as conn:
        rows = conn.execute(select(events)).mappings().all()
        names = conn.execute(select(karigars.c.name, karigars.c.phone)).all()
    blob = json.dumps([dict(r) for r in rows], ensure_ascii=False)
    for name, phone in names:
        assert name not in blob and name.split()[0] not in blob
        assert phone not in blob and phone[-10:] not in blob


def test_erasure_keeps_the_chain_valid(owner, anon, demo_job, ramesh, app_ctx, ramesh_portal):
    call = anon.post(f"/api/k/{ramesh_portal}/call-line").json()
    r = owner.delete(f"/api/karigars/{ramesh}/personal-data")
    assert r.status_code == 200 and r.json()["chain"] is True
    with app_ctx.engine.connect() as conn:
        k = conn.execute(select(karigars).where(karigars.c.id == ramesh)).mappings().one()
    assert k["name"] is None and k["phone"] is None and k["erased_at"]
    assert owner.get(f"/api/jobs/{demo_job['id']}").json()["karigar"]["name"] == "Karigar (erased)"
    # His links stop working, and the agent can no longer call him.
    assert anon.get(f"/api/p/{demo_job['token']}").status_code == 404
    assert anon.post(f"/api/p/{demo_job['token']}/confirm", json={}).status_code == 404
    assert anon.get(f"/api/k/{ramesh_portal}").status_code == 404
    assert anon.get(f"/api/calls/{call['call_id']}/session", params={"token": call["token"]}).status_code == 404
    assert owner.post(f"/api/jobs/{demo_job['id']}/calls", json={"purpose": "manual"}).status_code == 409


def test_agent_cannot_be_steered_to_another_karigars_jobs(app_ctx, owner, demo_job):
    from app.agent.tools import ToolBox, ToolError
    from app.seed import SALIM

    tools = ToolBox(app_ctx, karigar_id=SALIM, call_id="call_x", job_id=None)
    with pytest.raises(ToolError):
        tools.get_job(job_no=demo_job["job_no"])
    with pytest.raises(ToolError):
        tools.call("record_payment", {"amount": 1})
    assert all(j["job_no"] != demo_job["job_no"] for j in tools.list_open_jobs()["open_jobs"])


def test_tts_only_voices_lines_the_agent_said(anon, app_ctx, owner, demo_job):
    from app.agent.calls import place_call

    placed = place_call(app_ctx, job_id=demo_job["id"], purpose="manual", enforce_hours=False)
    cid, tok = placed["call_id"], placed["token"]
    anon.post(f"/api/calls/{cid}/answer?token={tok}")
    r = anon.post(f"/api/calls/{cid}/tts?token={tok}", json={"text": "anything I want you to say"})
    assert r.status_code == 403
    assert anon.post(f"/api/calls/{cid}/answer?token=wrong").status_code == 404


def test_uploads_reject_non_images(owner):
    r = owner.post("/api/uploads/scale-photo", files={"photo": ("x.jpg", b"<script>alert(1)</script>", "image/jpeg")})
    assert r.status_code == 415
    r = owner.post("/api/uploads/scale-photo", files={"photo": ("x.svg", b"<svg/>", "image/svg+xml")})
    assert r.status_code == 415
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    r = owner.post("/api/uploads/scale-photo", files={"photo": ("x.png", png, "image/png")})
    assert r.status_code == 201 and r.json()["reading"]["confidence"] == "none"  # no Gemini key: kept as evidence


def test_sql_injection_attempts_are_just_data(owner, anon):
    r = owner.get("/api/jobs", params={"status": "issued' OR '1'='1"})
    assert r.status_code == 200 and r.json() == []
    assert anon.get("/api/check/' OR 1=1 --").status_code in (200, 400)
    assert owner.get("/api/ledger/verify").json()["ok"]


def test_demo_routes_do_not_exist_outside_demo_mode(tmp_path):
    s = make_settings(tmp_path, demo_mode=False)
    from app.context import build_context

    ctx = build_context(s)
    seed_demo(ctx, demo_pins=False, second_shop=False)
    with TestClient(create_app(s, ctx=ctx), base_url="http://api.test") as c:
        c.post("/api/auth/login", json={"shop_id": "shop_sharma", "passcode": "2026"})
        assert c.post("/api/demo/reset").status_code == 404
        assert c.post("/api/demo/tamper/insider-edit", json={}).status_code == 404
        assert c.get("/api/today").status_code == 200


def test_prod_settings_refuse_unsafe_config(tmp_path):
    with pytest.raises(ValueError):
        make_settings(tmp_path, app_env="prod", demo_mode=True)
    with pytest.raises(ValueError):
        make_settings(tmp_path, app_env="prod", demo_mode=False, session_cookie_secure=False)
    with pytest.raises(ValueError):
        make_settings(tmp_path, whatsapp_provider="meta")


def test_chain_cannot_be_rewritten_through_the_app(app_ctx, shop_id, demo_job):
    assert "append-only" in ledger.try_app_edit(app_ctx, shop_id, 1)
    assert ledger.verify(app_ctx, shop_id)["ok"]


def test_production_requires_explicit_signing_key(monkeypatch):
    from app.config import Settings

    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(ValueError, match="SECRET_KEY"):
        Settings(_env_file=None, app_env="prod", demo_mode=False, session_cookie_secure=True)


@pytest.mark.parametrize("command", ["seed-demo", "demo-reset"])
def test_demo_cli_refuses_before_connecting(command, tmp_path, monkeypatch):
    from app import cli

    monkeypatch.setattr(cli, "get_settings", lambda: make_settings(tmp_path, demo_mode=False))
    monkeypatch.setattr(cli, "build_context", lambda _: pytest.fail("unexpected database access"))
    assert cli.main([command]) == 2


def test_production_startup_and_demo_boundaries(tmp_path):
    s = make_settings(tmp_path, app_env="prod", demo_mode=False, session_cookie_secure=True,
                      public_api_url="https://shop.test", public_web_url="https://shop.test",
                      cors_origins=["https://shop.test"])
    from app.db import init_db, make_engine

    with pytest.raises(RuntimeError, match="Schema incomplete"), TestClient(create_app(s)):
        pass
    engine = make_engine(s.database_url)
    init_db(engine)
    engine.dispose()
    with TestClient(create_app(s), base_url="https://shop.test") as client:
        health = client.get("/api/health")
        assert health.json()["demo"] is False
        assert "no-store" in health.headers["cache-control"]
        assert client.post("/api/demo/reset").status_code == 404
        assert client.post("/api/sim/whatsapp/test/send", json={"text": "hello"}).status_code == 404
        assert client.post("/api/auth/login", json={"shop_id": "shop_sharma", "passcode": "2026"}).status_code == 401


def test_restore_practice_ledger_into_production_profile(tmp_path):
    import sqlite3

    from app.context import build_context

    # Explicit paths isolate this exercise even when the suite is run against Postgres.
    original = tmp_path / "original.db"
    restored = tmp_path / "restored.db"
    source = build_context(make_settings(tmp_path, database_url=f"sqlite:///{original}"))
    seed_demo(source, demo_pins=False, second_shop=False)
    before = ledger.verify(source, "shop_sharma")
    assert before["ok"] and before["checked"] > 0
    source.engine.dispose()
    with sqlite3.connect(original) as src, sqlite3.connect(restored) as dest:
        src.backup(dest)
    src.close()
    dest.close()

    s = make_settings(tmp_path, app_env="prod", demo_mode=False, session_cookie_secure=True,
                      database_url=f"sqlite:///{restored}", public_web_url="https://shop.test",
                      public_api_url="https://shop.test", cors_origins=["https://shop.test"])
    recovered = build_context(s)
    with TestClient(create_app(s, ctx=recovered), base_url=s.public_web_url) as client:
        assert client.get("/api/health").json()["demo"] is False
        report = ledger.verify(recovered, "shop_sharma")
        assert report["ok"]
        assert report["head_hash"] == before["head_hash"]
        assert report["checked"] == before["checked"]
    recovered.engine.dispose()
