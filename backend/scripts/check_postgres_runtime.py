"""Verify a restricted PostgreSQL runtime with a synthetic gold issue that is always rolled back.

Run from the backend folder with DATABASE_URL in the environment, using
uv run python -m scripts.check_postgres_runtime. No provider credentials are needed.
"""

import os
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import select, text

from app.config import Settings
from app.context import build_context
from app.db import events, jobs, messages, shops
from app.services import directory
from app.services.jobs import issue_job
from app.services.store import UnitOfWork, rebuild_job_state


def check(root: Path) -> None:
    url = os.environ["DATABASE_URL"]
    if not url.startswith(("postgres://", "postgresql://", "postgresql+psycopg://")):
        raise RuntimeError("A restricted PostgreSQL login is required")
    settings = Settings(
        _env_file=None, app_env="prod", demo_mode=False, demo_nightly_reset=False, database_url=url,
        database_admin_url=None, secret_key=secrets.token_hex(32), pin_pepper=secrets.token_hex(32),
        session_cookie_secure=True, scheduler_enabled=False, public_api_url="https://verification.test",
        public_web_url="https://verification.test", cors_origins=["https://verification.test"],
        storage_dir=root / "uploads", backup_dir=root / "backups", whatsapp_provider="simulator",
        telephony_provider="browser", gemini_api_key=None, sarvam_api_key=None, lyzr_api_key=None,
    )
    ctx = build_context(settings)
    try:
        # No commit and no after-commit callbacks, even when the check succeeds.
        with ctx.engine.connect() as conn:
            if conn.scalar(text("SELECT has_table_privilege('events', 'UPDATE, DELETE, TRUNCATE')")):
                raise RuntimeError("The runtime can rewrite events")
            shop = directory.create_shop(conn, ctx.clock, name="Synthetic rehearsal", passcode=secrets.token_hex(16))
            worker = directory.create_karigar(conn, ctx.clock, settings, shop_id=shop,
                                              name="Synthetic worker", phone="+99900000077")
            outcome = issue_job(ctx, shop_id=shop, karigar_id=worker["id"], item="chain", karat=22,
                                gross_mg=62_400, wastage_bp=800, labour_paise=2_500_000,
                                due_date=ctx.clock.today(), transaction=UnitOfWork(conn))
            conn.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
            job_id = outcome.job["job_id"]
            if rebuild_job_state(conn, job_id) != outcome.job:
                raise RuntimeError("Ledger replay differs from the issued job")
            if conn.scalar(select(jobs.c.issued_mg).where(jobs.c.id == job_id)) != 62_400:
                raise RuntimeError("Incorrect gross gold weight")
            if conn.scalar(select(messages.c.id).where(messages.c.job_id == job_id)) is None:
                raise RuntimeError("Missing receipt")
            conn.rollback()
        with ctx.engine.connect() as conn:
            for table, column in ((shops, shops.c.id), (events, events.c.shop_id), (jobs, jobs.c.shop_id),
                                  (messages, messages.c.shop_id)):
                if conn.scalar(select(column).select_from(table).where(column == shop)):
                    raise RuntimeError(f"Unexpected row remaining in {table.name}")
        print("Restricted login verified. Gold issue, replay, receipt and rollback passed.")
    finally:
        ctx.engine.dispose()


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        check(Path(tmp))
