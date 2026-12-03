"""The shared public demo resets itself every night, so one judge's changes do not stay for the next.

Runs inside the API process (not as a separate command) because the demo clock offset lives in that process's
memory as well as in the settings table; a reset from outside would leave the running server's clock moved.
Off unless DEMO_MODE and DEMO_NIGHTLY_RESET are both true.
"""

from __future__ import annotations

import logging

from app.context import AppContext

log = logging.getLogger(__name__)


def reset_demo(ctx: AppContext) -> dict:
    """Wipe and re-seed the simulated shops and put the clock back to real time (the Demo screen's Reset)."""
    from app.seed import seed_demo, wipe

    ctx.clock.set_offset(0)
    wipe(ctx)
    ctx.put_setting("clock_offset_s", 0)
    return seed_demo(ctx)


class NightlyReset:
    def __init__(self, ctx: AppContext):
        self.ctx = ctx
        self._sched = None

    def start(self) -> None:
        s = self.ctx.settings
        if not (s.demo_mode and s.demo_nightly_reset):
            return
        from apscheduler.schedulers.background import BackgroundScheduler

        self._sched = BackgroundScheduler(daemon=True, timezone=self.ctx.clock.tz)
        self._sched.add_job(self._safe_reset, "cron", hour=s.demo_reset_hour, minute=0, id="demo_nightly_reset",
                            max_instances=1, coalesce=True)
        self._sched.start()
        log.info("demo data resets every night at %02d:00 (%s)", s.demo_reset_hour, self.ctx.clock.tz)

    def _safe_reset(self) -> None:
        try:
            out = reset_demo(self.ctx)
            log.info("nightly demo reset done: %s", out.get("shop_id"))
        except Exception:
            log.exception("nightly demo reset failed")

    def stop(self) -> None:
        if self._sched:
            self._sched.shutdown(wait=False)
