#!/usr/bin/env bash
# Use only a new disposable PostgreSQL container and a loopback-only random port.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
export POSTGRES_PASSWORD
POSTGRES_PASSWORD="$(openssl rand -hex 32)"
container="$(docker run --rm -d -e POSTGRES_PASSWORD -e POSTGRES_DB=hgh_test -p 127.0.0.1::5432 "${POSTGRES_IMAGE:-postgres:16-alpine}")"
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
export TEST_DATABASE_URL="postgresql+psycopg://postgres:$POSTGRES_PASSWORD@127.0.0.1:$port/hgh_test"
# The tamper demonstration in the API tests requires an admin login in this disposable database.
export DATABASE_ADMIN_URL="$TEST_DATABASE_URL"
uv run python -m pytest -q --tb=short tests/api/test_api_flow.py tests/api/test_pilot_workflows.py tests/api/test_delivery_channels.py \
  tests/integration/test_postgres.py tests/integration/test_lifecycle.py::test_full_lifecycle \
  tests/integration/test_settlement_boundaries.py \
  tests/security/test_security.py::test_owner_cannot_reach_another_shops_job \
  tests/integration/test_lifecycle.py::test_append_only_trigger_refuses_update_and_delete \
  tests/api/test_manual_workflows.py tests/api/test_openwa_recovery.py \
  tests/integration/test_p1_features.py::test_refiner_link_report_and_apply_rerun_the_loss_check \
  tests/integration/test_p1_features.py::test_an_issue_sent_twice_with_the_same_key_is_recorded_once

export CHECK_PORT="$port" CHECK_DIR="$scratch"
# Seed independent evidence before taking the dump. These keys exist only inside this private drill.
uv run python - <<'PY'
import base64
import hashlib
import json
import os
import secrets
from pathlib import Path

from fastapi.testclient import TestClient

from app.api.deps import SESSION_COOKIE
from app.db import write_begin
from app.main import create_app
from app.services import directory, pin
from app.services.links import parchi_token
from tests.conftest import make_settings

root = Path(os.environ["CHECK_DIR"])
keys = {"secret_key": secrets.token_hex(32), "pin_pepper": secrets.token_hex(32)}
(root / "operator-keys.json").write_text(json.dumps(keys))
settings = make_settings(root, demo_mode=False, storage_dir=root / "source-uploads", **keys)
image = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jStkAAAAASUVORK5CYII=")
with TestClient(create_app(settings), base_url="http://web.test") as client:
    ctx = client.app.state.ctx
    password = secrets.token_urlsafe(18)
    with write_begin(ctx.engine) as conn:
        shop = directory.create_shop(conn, ctx.clock, name="Restore rehearsal", passcode=password)
    assert client.post("/api/auth/login", json={"shop_id": shop, "passcode": password}).is_success
    worker = client.post("/api/karigars", json={"name": "Practice worker", "phone": "+99900000077"}).json()["id"]
    code = f"{secrets.randbelow(10000):04d}"
    pin.set_pin(ctx, worker, code, call_ref="rehearsal")
    upload = client.post("/api/uploads/scale-photo", data={"read": "false"},
                         files={"photo": ("scale.png", image, "image/png")}).json()
    job = client.post("/api/jobs", json={"karigar_id": worker, "item": "chain", "weight_g": "1",
                      "karat": 22, "wastage_pct": "5", "due_date": ctx.clock.today().isoformat(),
                      "photo_ids": [upload["id"]]}).json()
    witness = {"job": job["id"], "link": parchi_token(settings, job["id"]), "worker": worker, "pin": code,
               "session": client.cookies[SESSION_COOKIE], "upload": upload["id"], "sha256": hashlib.sha256(image).hexdigest()}
    (root / "witness.json").write_text(json.dumps(witness))
PY
# Stop and start the actual database. A separate backend process must reopen the same ledger.
docker restart "$container" >/dev/null
for attempt in {1..45}; do
  if docker exec "$container" pg_isready -h 127.0.0.1 -U postgres >/dev/null; then break; fi
  sleep 1
done
port="$(docker port "$container" 5432/tcp)"
export CHECK_PORT="${port##*:}"
mkdir "$scratch/backup" "$scratch/restore"
cp -R "$scratch/source-uploads" "$scratch/backup/uploads"
cp "$scratch/operator-keys.json" "$scratch/restore/keys.json"
docker exec "$container" pg_dump -U postgres -Fc -f /tmp/shop.dump hgh_test
docker exec "$container" createdb -U postgres restored
docker exec "$container" pg_restore -U postgres -d restored --exit-on-error /tmp/shop.dump

cp -R "$scratch/backup/uploads" "$scratch/restore/uploads"
uv run python - <<'PY'
import hashlib
import json
import os
import secrets
from pathlib import Path

import psycopg
from fastapi.testclient import TestClient
from psycopg import sql

from app.api.deps import SESSION_COOKIE
from app.config import Settings
from app.main import create_app
from app.services import pin
from app.services.ledger import verify

password = secrets.token_hex(32)
connection = dict(host="127.0.0.1", port=os.environ["CHECK_PORT"], user="postgres", password=os.environ["POSTGRES_PASSWORD"])
with psycopg.connect(dbname="hgh_test", **connection) as src, psycopg.connect(dbname="restored", **connection) as dest:
    query = "SELECT shop_id, seq, hash FROM events ORDER BY shop_id, seq"
    source_events = src.execute(query).fetchall()
    assert source_events and source_events == dest.execute(query).fetchall()
    dest.execute(sql.SQL("CREATE ROLE hgh_runtime LOGIN PASSWORD {}").format(sql.Literal(password)))
    dest.execute("GRANT USAGE ON SCHEMA public TO hgh_runtime")
    dest.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO hgh_runtime")
    dest.execute("GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO hgh_runtime")
    dest.execute("REVOKE UPDATE, DELETE ON events FROM hgh_runtime")
    dest.execute("REVOKE INSERT, UPDATE, DELETE ON hgh_migrations FROM hgh_runtime")

root = Path(os.environ["CHECK_DIR"])
witness = json.loads((root / "witness.json").read_text())
settings = Settings(
    _env_file=None, app_env="prod", demo_mode=False, session_cookie_secure=True,
    **json.loads((root / "restore/keys.json").read_text()), database_admin_url=None,
    database_url=f"postgresql+psycopg://hgh_runtime:{password}@127.0.0.1:{connection['port']}/restored",
    public_web_url="https://shop.test", public_api_url="https://shop.test", cors_origins=["https://shop.test"],
    storage_dir=root / "restore/uploads", backup_dir=root / "backups", scheduler_enabled=False,
    gemini_api_key=None, lyzr_api_key=None, sarvam_api_key=None, whatsapp_provider="simulator",
    telephony_provider="browser", demo_nightly_reset=False,
)
with TestClient(create_app(settings), base_url=settings.public_web_url) as client:
    assert client.get("/api/health").json()["demo"] is False
    from scripts.check_postgres_runtime import check
    os.environ["DATABASE_URL"] = settings.database_url
    check(root / "smoke")
    assert client.get("/api/p/" + witness["link"]).is_success
    client.cookies.set(SESSION_COOKIE, witness["session"])
    job = client.get("/api/jobs/" + witness["job"]).json()
    assert job["state"]["issues"][0]["photo_ids"] == [witness["upload"]]
    photo = client.get("/api/uploads/" + witness["upload"])
    assert photo.is_success and hashlib.sha256(photo.content).hexdigest() == witness["sha256"]
    assert pin.check_pin(client.app.state.ctx, witness["worker"], witness["pin"], call_ref="restore-test") == "ok"
    for shop in {event[0] for event in source_events}:
        report = verify(client.app.state.ctx, shop)
        assert report["ok"] and report["checked"] == sum(event[0] == shop for event in source_events)
print(f"Restored and verified {len(source_events)} events using a restricted application login.")
print("Verified the saved owner's session, worker PIN, original parchi link and scale photo digest after restore.")
PY
