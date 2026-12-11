#!/usr/bin/env bash
# Use only a new disposable PostgreSQL container and a loopback-only random port.
set -euo pipefail
cd "$(dirname "$0")/.."
export POSTGRES_PASSWORD
POSTGRES_PASSWORD="$(openssl rand -hex 32)"
container="$(docker run --rm -d -e POSTGRES_PASSWORD -p 127.0.0.1::5432 postgres:16-alpine)"
scratch="$(mktemp -d)"
cleanup() {
  docker stop "$container" >/dev/null
  rm -rf "$scratch"
}
trap cleanup EXIT
for attempt in {1..45}; do
  if docker exec "$container" pg_isready -h 127.0.0.1 -U postgres >/dev/null; then break; fi
  sleep 1
done
port="$(docker port "$container" 5432/tcp)"
port="${port##*:}"
export TEST_DATABASE_URL="postgresql+psycopg://postgres:$POSTGRES_PASSWORD@127.0.0.1:$port/postgres"
# The tamper demonstration in the API tests requires an admin login in this disposable database.
DATABASE_ADMIN_URL="$TEST_DATABASE_URL" uv run pytest -q tests/api/test_api_flow.py tests/api/test_pilot_workflows.py tests/api/test_delivery_channels.py \
  tests/api/test_manual_workflows.py tests/integration/test_p1_features.py::test_refiner_link_report_and_apply_rerun_the_loss_check \
  tests/integration/test_p1_features.py::test_an_issue_sent_twice_with_the_same_key_is_recorded_once

docker exec "$container" pg_dump -U postgres -Fc -f /tmp/shop.dump postgres
docker exec "$container" createdb -U postgres restored
docker exec "$container" pg_restore -U postgres -d restored --exit-on-error /tmp/shop.dump

export CHECK_PORT="$port" CHECK_DIR="$scratch"
uv run python - <<'PY'
import os
import secrets
from pathlib import Path

import psycopg
from fastapi.testclient import TestClient
from psycopg import sql

from app.config import Settings
from app.main import create_app
from app.services.ledger import verify

password = secrets.token_hex(32)
connection = dict(host="127.0.0.1", port=os.environ["CHECK_PORT"], user="postgres", password=os.environ["POSTGRES_PASSWORD"])
with psycopg.connect(dbname="postgres", **connection) as src, psycopg.connect(dbname="restored", **connection) as dest:
    query = "SELECT shop_id, seq, hash FROM events ORDER BY shop_id, seq"
    source_events = src.execute(query).fetchall()
    assert source_events and source_events == dest.execute(query).fetchall()
    dest.execute(sql.SQL("CREATE ROLE hgh_runtime LOGIN PASSWORD {}").format(sql.Literal(password)))
    dest.execute("GRANT USAGE ON SCHEMA public TO hgh_runtime")
    dest.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO hgh_runtime")
    dest.execute("REVOKE UPDATE, DELETE ON events FROM hgh_runtime")

root = Path(os.environ["CHECK_DIR"])
settings = Settings(
    _env_file=None, app_env="prod", demo_mode=False, session_cookie_secure=True,
    secret_key=secrets.token_hex(32), database_admin_url=None,
    database_url=f"postgresql+psycopg://hgh_runtime:{password}@127.0.0.1:{connection['port']}/restored",
    public_web_url="https://shop.test", public_api_url="https://shop.test", cors_origins=["https://shop.test"],
    storage_dir=root / "uploads", backup_dir=root / "backups", scheduler_enabled=False,
    gemini_api_key=None, lyzr_api_key=None, sarvam_api_key=None, whatsapp_provider="simulator",
    telephony_provider="browser", demo_nightly_reset=False,
)
with TestClient(create_app(settings), base_url=settings.public_web_url) as client:
    assert client.get("/api/health").json()["demo"] is False
    for shop in {event[0] for event in source_events}:
        report = verify(client.app.state.ctx, shop)
        assert report["ok"] and report["checked"] == sum(event[0] == shop for event in source_events)
print(f"Restored and verified {len(source_events)} events using a restricted application login.")
PY
