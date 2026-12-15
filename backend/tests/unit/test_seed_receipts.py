"""The demo's earlier jobs get the same receipt codes on every fresh database, so the one shown in the intro video
(3DEF-33F7, Ramesh's first confirmation) can be typed into /check by a judge. Due dates stay relative to the real date."""
from __future__ import annotations

from datetime import datetime

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import Settings
from app.context import build_context
from app.db import events, jobs
from app.domain.units import receipt_code
from app.main import create_app
from app.seed import seed_demo

INTRO_VIDEO_CODE = "3DEF-33F7"


def _seeded(tmp_path, name: str, day: str | None = None):
    s = Settings(_env_file=None, database_url=f"sqlite:///{tmp_path}/{name}.db", app_env="dev", demo_mode=True,
                 secret_key="x" * 40, sarvam_api_key="", gemini_api_key="", scheduler_enabled=False,
                 storage_dir=str(tmp_path), backup_dir=str(tmp_path))
    ctx = build_context(s)
    if day:  # pretend it is that day (10:00 local) while seeding
        ctx.clock.set_offset(ctx.clock.offset_to_reach(datetime.fromisoformat(f"{day}T10:00:00")))
    seed_demo(ctx)
    with ctx.engine.connect() as conn:
        codes = [receipt_code(r.hash) for r in conn.execute(select(events.c.hash).order_by(events.c.created_at, events.c.seq))]
    return ctx, codes


def test_the_intro_receipt_is_found_by_the_public_check_on_a_fresh_seed(tmp_path):
    ctx, _ = _seeded(tmp_path, "a")
    # Exercise the public URL a judge uses, not only the ledger function.
    with TestClient(create_app(ctx.settings, ctx=ctx)) as client:
        response = client.get(f"/api/check/{INTRO_VIDEO_CODE}")
    assert response.status_code == 200
    res = response.json()
    assert res["matches"] and res["matches"][0]["intact"] is True


def test_the_receipt_is_the_same_whatever_day_the_demo_is_seeded_and_open_jobs_stay_in_the_future(tmp_path):
    for day in ("2026-12-13", "2026-12-20", "2026-12-27"):
        ctx, codes = _seeded(tmp_path, day, day)
        assert INTRO_VIDEO_CODE in codes
        with ctx.engine.connect() as conn:
            open_due = [r.state["due_date"][:10] for r in conn.execute(select(jobs.c.state)) if r.state["closed_seq"] is None]
        # the Today screen always has one overdue (by 2 days), one due today and the upcoming ones
        assert sum(d < day for d in open_due) == 1 and sum(d == day for d in open_due) == 1 and sum(d > day for d in open_due) >= 2, (day, open_due)
