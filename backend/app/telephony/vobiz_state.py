"""Durable carrier admission and workspace binding, using the existing settings table."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select, text, update

from app.core.realtime import shop_topic
from app.db import app_settings, karigars, write_begin
from app.telephony.vobiz import VobizError, call_limit, digest, number_allowed

STATE_KEY = "vobiz_jury_outbound_v1"
ACTIVE = {"waiting", "streaming"}


class LineUnavailable(ValueError):
    pass


def now() -> float:
    return datetime.now(UTC).timestamp()


@contextmanager
def state(ctx):
    # INSERT and SELECT FOR UPDATE serialize the first request and concurrent workers in PostgreSQL.
    # SQLite uses BEGIN IMMEDIATE through write_begin.
    with write_begin(ctx.engine) as conn:
        conn.execute(text(
            "INSERT INTO app_settings (key, value) VALUES (:key, '{}') ON CONFLICT (key) DO NOTHING"
        ), {"key": STATE_KEY})
        query = select(app_settings.c.value).where(app_settings.c.key == STATE_KEY)
        if conn.dialect.name == "postgresql":
            query = query.with_for_update()
        box = conn.execute(query).scalar_one()
        stamp = now()
        box["calls"] = {key: row for key, row in box.get("calls", {}).items()
                        if row["created"] > stamp - 172800}
        box["nonces"] = {key: row for key, row in box.get("nonces", {}).items()
                         if row["created"] > stamp - 172800}
        for row in box["calls"].values():
            if row["status"] in ACTIVE and row["until"] <= stamp:
                row["status"] = "ended"
        yield box
        conn.execute(update(app_settings).where(app_settings.c.key == STATE_KEY).values(value=box))


def read(ctx) -> dict:
    return ctx.setting(STATE_KEY, {}) or {}


def worker_for(ctx, shop: str) -> str | None:
    if not shop.startswith("shop_jury_"):
        return None
    with ctx.engine.connect() as conn:
        return conn.scalar(select(karigars.c.id).where(karigars.c.shop_id == shop, karigars.c.erased_at.is_(None))
                           .order_by(karigars.c.created_at, karigars.c.id).limit(1))


def phone_key(ctx, number: str) -> str:
    return digest(ctx, "caller", number)


def budget_reason(ctx) -> str | None:
    try:
        balance = ctx.vobiz.available_balance(ctx)
    except VobizError:
        return "balance_unavailable"
    return "low_balance" if balance < Decimal(str(ctx.settings.vobiz_min_balance_rupees)) else None


def _today(ctx, box) -> list[dict]:
    day = datetime.fromtimestamp(now(), ctx.clock.tz).date().isoformat()
    return [row for row in box.get("calls", {}).values() if row.get("day") == day]


def calls_left(ctx, box) -> int:
    """Live demo calls still allowed today across all visitors (the widget shows it)."""
    return max(0, min(ctx.settings.vobiz_calls_per_day, 15) - len(_today(ctx, box)))


def cap_reason(ctx, box, key: str | None) -> str | None:
    today = _today(ctx, box)
    if len(today) >= min(ctx.settings.vobiz_calls_per_day, 15):
        return "daily_cap"
    if key and sum(row.get("number") == key for row in today) >= min(ctx.settings.vobiz_calls_per_number_per_day, 1):
        return "number_cap"
    return None


def workspace_pin(ctx, shop: str) -> str:
    return f"{int(digest(ctx, 'practice-pin', shop)[:12], 16) % 10_000:04d}"


def announce(ctx, shop: str, status: str) -> None:
    ctx.hub.publish(shop_topic(shop), {"kind": "phone_line", "status": status})


def latest(box: dict, shop: str) -> dict:
    return max((row for row in box.get("calls", {}).values() if row["shop"] == shop),
               key=lambda row: row["created"], default={})


def status(row: dict) -> str:
    phase = row.get("status")
    if phase in ACTIVE and row["until"] <= now():
        return "ended"
    return {"waiting": "ringing", "streaming": "connected"}.get(phase, phase or "idle")


def duplicate(ctx, box: dict, shop: str, attempt: str, number: str, language: str) -> dict | None:
    row = next((row for row in box.get("calls", {}).values()
                if row["shop"] == shop and row["attempt"] == attempt), None)
    if row and (row["number"] != phone_key(ctx, number) or row["language"] != language):
        raise LineUnavailable("request_conflict")
    return row


def reserve(ctx, shop: str, worker: str, number: str, language: str, attempt: str, ident: str) -> tuple[dict, bool]:
    if row := duplicate(ctx, read(ctx), shop, attempt, number, language):
        return row, False
    if not number_allowed(ctx.settings.vobiz_test_allowlist, number):
        raise LineUnavailable("test_number")
    if reason := budget_reason(ctx):
        raise LineUnavailable(reason)
    key = phone_key(ctx, number)
    with state(ctx) as box:
        if row := duplicate(ctx, box, shop, attempt, number, language):
            return row, False
        if reason := cap_reason(ctx, box, key):
            raise LineUnavailable(reason)
        if status(latest(box, shop)) in {"ringing", "connected"}:
            raise LineUnavailable("workspace_busy")
        stamp = now()
        row = {"number": key, "shop": shop, "worker": worker, "language": language, "attempt": attempt,
               "status": "waiting", "created": stamp, "until": stamp + call_limit(ctx) + 35,
               "day": datetime.fromtimestamp(stamp, ctx.clock.tz).date().isoformat()}
        box["calls"][ident] = row
        return dict(row), True


def remember_nonce(ctx, path: str, nonce: str, fingerprint: str) -> bool:
    with state(ctx) as box:
        key = digest(ctx, "nonce", f"{path}:{nonce}")
        known = box["nonces"].get(key)
        if known is not None:
            return known["fingerprint"] == fingerprint
        box["nonces"][key] = {"fingerprint": fingerprint, "created": now()}
        return True


def attach_outbound(ctx, ident: str, ref: str, number: str) -> bool:
    with state(ctx) as box:
        row = box["calls"].get(ident)
        if not row or row["status"] not in ACTIVE:
            return False
        if row["number"] != phone_key(ctx, number) or row.get("ref", ref) != ref:
            return False
        row["ref"] = ref
        return True


def take_stream(ctx, ident: str) -> dict | None:
    with state(ctx) as box:
        row = box["calls"].get(ident)
        if not row or row["status"] != "waiting" or not row.get("ref"):
            return None
        row["status"] = "streaming"
    announce(ctx, row["shop"], "connected")
    return dict(row)


def set_phase(ctx, ident: str, phase: str, language: str | None = None) -> None:
    """The call bar follows the gate: the language menu, then the chosen language (shown, not secret)."""
    with state(ctx) as box:
        row = box["calls"].get(ident)
        if not row:
            return
        row["phase"] = phase
        if language:
            row["call_language"] = language
    announce(ctx, row["shop"], "connected")


def link_agent_call(ctx, ident: str, call_id: str) -> bool:
    with state(ctx) as box:
        row = box["calls"].get(ident)
        if not row or row["status"] != "streaming" or row.get("agent_call"):
            return False
        row["agent_call"] = call_id
    announce(ctx, row["shop"], "connected")
    return True


def finish(ctx, ident: str, *, provider_ref: str | None = None, failed: bool = False) -> bool:
    with state(ctx) as box:
        row = box["calls"].get(ident)
        if not row or row["status"] not in ACTIVE:
            return False
        if provider_ref and row.get("ref", provider_ref) != provider_ref:
            return False
        # A late HTTP timeout must not terminate an already connected call.
        if failed and row.get("ref"):
            return False
        row["status"] = phase = "failed" if failed else "ended"
    announce(ctx, row["shop"], phase)
    return True
