"""Public jury deployment uses production transport protections and isolated synthetic shops."""

import secrets

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from app.config import Settings
from app.db import shops
from app.main import create_app


def hosted(**changes):
    args = dict(app_env="jury", demo_mode=True, public_web_url="https://web.test", public_api_url="https://api.test",
                cors_origins=["https://web.test"], secret_key=secrets.token_hex(32), pin_pepper=secrets.token_hex(32),
                session_cookie_secure=True, database_url="postgresql://runtime@db.test/db?sslmode=verify-full")
    args.update(changes)
    return Settings(_env_file=None, **args)


@pytest.mark.parametrize("changes", [
    {"telephony_provider": "plivo"}, {"whatsapp_provider": "meta"}, {"scheduler_enabled": True},
    {"lyzr_api_key": "synthetic"}, {"session_cookie_secure": False}, {"cors_origins": ["https://other.test"]},
    {"database_url": "postgresql://runtime@db.test/db?sslmode=require"}, {"pin_pepper": "short"},
    {"database_admin_url": "postgresql://db.test/db"}, {"demo_nightly_reset": True},
])
def test_hosted_simulation_rejects_unsafe_settings(changes):
    with pytest.raises(ValidationError):
        hosted(**changes)


def test_jury_only_no_bootstrap_admin_no_global_controls(ctx):
    ctx.settings = hosted()
    with TestClient(create_app(ctx.settings, ctx=ctx), base_url="https://web.test") as client:
        with ctx.engine.connect() as conn:
            assert conn.scalar(select(func.count()).select_from(shops)) == 0
        assert client.get("/api/openapi.json").status_code == 404
        assert client.get("/api/ready").status_code == 200
        result = client.post("/api/demo/jury/enter", json={"language": "te"})
        assert result.status_code == 201
        assert "Secure" in result.headers["set-cookie"] and "HttpOnly" in result.headers["set-cookie"]
        assert client.get("/api/auth/me").json()["shop_id"] == result.json()["shop_id"]
        assert client.post("/api/demo/reset").status_code == 404
        assert client.post("/api/demo/tamper/insider-edit").status_code == 404
        assert client.get("/api/auth/me").headers["cache-control"] == "no-store"


def test_readiness_distinguishes_database_outage(ctx, monkeypatch):
    def offline():
        raise OperationalError(None, None, RuntimeError("DB unavailable"))

    with TestClient(create_app(ctx.settings, ctx=ctx)) as client:
        monkeypatch.setattr(ctx.engine, "connect", offline)
        assert client.get("/health").status_code == 200
        response = client.get("/api/ready")
        assert response.status_code == 503 and response.json() == {"ok": False}
