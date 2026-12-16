from __future__ import annotations

import os
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import make_url, select

from app.config import Settings
from app.context import AppContext, build_context
from app.db import messages
from app.main import create_app
from app.seed import DEMO_PASSCODE, DEMO_SHOP_ID, RAMESH, seed_demo
from app.services.links import parchi_token, portal_token


def make_settings(tmp_path, **overrides) -> Settings:
    url = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 'test.db'}"
    if os.environ.get("TEST_DATABASE_URL"):
        target = make_url(url)
        # Fixtures wipe the whole database, including the protected event history.
        if target.get_backend_name() in {"postgres", "postgresql"} and (
            target.host not in {"127.0.0.1", "::1", "localhost"} or target.database != "hgh_test"
            or target.query or os.environ.get("DATABASE_ADMIN_URL", url) != url
        ):
            raise RuntimeError("Use scripts/check_postgres.sh with a disposable local hgh_test database")
    base = dict(
        app_env="test", demo_mode=True, demo_language="hi", secret_key="test-secret-key-that-is-long-enough-123",
        database_url=url, storage_dir=tmp_path / "uploads", backup_dir=tmp_path / "backups",
        scheduler_enabled=False, public_web_url="http://web.test", public_api_url="http://api.test",
        cors_origins=["http://web.test"], sarvam_api_key=None, gemini_api_key=None, lyzr_api_key=None,
        whatsapp_provider="simulator", telephony_provider="browser", gemini_retry_delay_s=0,
        jury_pool_size=0,  # tests that need the pool set it; no background builds otherwise
    )
    base.update(overrides)
    return Settings(_env_file=None, **base)


@pytest.fixture
def settings(tmp_path) -> Settings:
    return make_settings(tmp_path)


@pytest.fixture
def ctx(settings) -> AppContext:
    c = build_context(settings)
    if settings.database_url.startswith("postgres"):
        from app.seed import wipe

        wipe(c)
    return c


@pytest.fixture
def seeded(ctx) -> AppContext:
    seed_demo(ctx, demo_pins=False, second_shop=False)  # first-time PIN setup is what most tests walk
    return ctx


@pytest.fixture
def shop_id() -> str:
    return DEMO_SHOP_ID


@pytest.fixture
def ramesh() -> str:
    return RAMESH


@pytest.fixture
def passcode() -> str:
    return DEMO_PASSCODE


def next_fifth(today: date) -> date:
    d = today + timedelta(days=1)
    while d.day != 5:
        d += timedelta(days=1)
    return d


def karigar_messages(ctx: AppContext, karigar_id: str) -> list[dict]:
    with ctx.engine.connect() as conn:
        rows = conn.execute(select(messages).where(messages.c.karigar_id == karigar_id)
                            .order_by(messages.c.created_at, messages.c.id)).mappings().all()
    return [dict(r) for r in rows]


# ------------------------------------------------------------ HTTP clients
@pytest.fixture
def app_ctx(ctx):
    seed_demo(ctx, demo_pins=False, second_shop=False)  # first-time PIN setup is what most tests walk
    return ctx


@pytest.fixture
def client(settings, app_ctx):
    app = create_app(settings, ctx=app_ctx)
    with TestClient(app, base_url="http://api.test") as c:
        yield c


@pytest.fixture
def anon(settings, app_ctx):
    """A second client with no cookies: the karigar, a judge, or an attacker."""
    app = create_app(settings, ctx=app_ctx)
    with TestClient(app, base_url="http://api.test") as c:
        yield c


@pytest.fixture
def owner(client, shop_id, passcode):
    r = client.post("/api/auth/login", json={"shop_id": shop_id, "passcode": passcode})
    assert r.status_code == 200, r.text
    return client


@pytest.fixture
def demo_job(owner, app_ctx, ramesh):
    due = next_fifth(app_ctx.clock.today())
    r = owner.post("/api/jobs", json={
        "karigar_id": ramesh, "item": "haar", "karat": 22, "weight_g": "62.4", "wastage_pct": "8",
        "labour_rupees": "25000", "due_date": due.isoformat(),
        "occasion": {"kind": "wedding", "date": due.replace(day=7).isoformat()}, "source": "voice"})
    assert r.status_code == 201, r.text
    job = r.json()
    job["token"] = parchi_token(app_ctx.settings, job["id"])
    return job


@pytest.fixture
def ramesh_portal(app_ctx, ramesh):
    return portal_token(app_ctx.settings, ramesh)


@pytest.fixture
def settlement_pin(app_ctx, ramesh, monkeypatch):
    from app.services import pin

    monkeypatch.setattr(app_ctx.settings, "pin_pepper", "settlement-test-only-pepper")
    pin.set_pin(app_ctx, ramesh, "2468", call_ref="test")
    return "2468"
