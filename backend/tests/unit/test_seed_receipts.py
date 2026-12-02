"""The demo's earlier jobs get the same receipt codes on every fresh database, so the one shown in the intro video
(D9AB-2F97, Ramesh's first confirmation) can be typed into /check by a judge."""
from __future__ import annotations

from sqlalchemy import select

from app.config import Settings
from app.context import build_context
from app.db import events
from app.domain.units import receipt_code
from app.seed import seed_demo

INTRO_VIDEO_CODE = "D9AB-2F97"


def _codes(tmp_path, name: str) -> list[str]:
    s = Settings(_env_file=None, database_url=f"sqlite:///{tmp_path}/{name}.db", app_env="dev", demo_mode=True,
                 secret_key="x" * 40, sarvam_api_key="", gemini_api_key="", scheduler_enabled=False,
                 storage_dir=str(tmp_path), backup_dir=str(tmp_path))
    ctx = build_context(s)
    seed_demo(ctx)
    with ctx.engine.connect() as conn:
        return [receipt_code(r.hash) for r in conn.execute(select(events.c.hash).order_by(events.c.created_at, events.c.seq))]


def test_earlier_demo_receipts_are_the_same_on_every_fresh_database(tmp_path):
    a, b = _codes(tmp_path, "a"), _codes(tmp_path, "b")
    assert INTRO_VIDEO_CODE in a
    assert a[:30] == b[:30]  # the fixed-date history; today-relative jobs come after it
