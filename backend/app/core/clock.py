"""The app's clock. In demo mode it can jump forward ("1 day before due") so the scheduler and
the agent behave exactly as they would on that day. In production the offset is always zero."""

from __future__ import annotations

import threading
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo


def iso(dt: datetime) -> str:
    """Canonical UTC timestamp used in the record: 2026-12-02T10:15:30.123456Z."""
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def parse_iso(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=UTC)


class Clock:
    def __init__(self, tz: str = "Asia/Kolkata", offset_s: float = 0.0):
        self.tz = ZoneInfo(tz)
        self._offset = timedelta(seconds=offset_s)
        self._lock = threading.Lock()

    @property
    def offset_s(self) -> float:
        return self._offset.total_seconds()

    def set_offset(self, seconds: float) -> None:
        with self._lock:
            self._offset = timedelta(seconds=seconds)

    def now(self) -> datetime:
        return datetime.now(UTC) + self._offset

    def now_iso(self) -> str:
        return iso(self.now())

    def local_now(self) -> datetime:
        return self.now().astimezone(self.tz)

    def today(self) -> date:
        return self.local_now().date()

    def offset_to_reach(self, target_local: datetime) -> float:
        """Offset (seconds) that makes now() equal target_local."""
        if target_local.tzinfo is None:
            target_local = target_local.replace(tzinfo=self.tz)
        return (target_local.astimezone(UTC) - datetime.now(UTC)).total_seconds()
