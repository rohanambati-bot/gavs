"""Durable carrier admission and workspace binding, using the existing settings table."""

from __future__ import annotations

import secrets
from contextlib import contextmanager
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select, text, update

from app.core.realtime import shop_topic
from app.db import app_settings, karigars, write_begin
from app.telephony.vobiz import VobizError, call_limit, digest, number_allowed

STATE_KEY = "vobiz_jury_line_v1"
EXPIRES = 30 * 60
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
        for key in ("codes", "retired", "calls", "verified", "used", "reasons", "nonces"):
            box.setdefault(key, {})
        stamp = now()
        box["codes"] = {key: row for key, row in box["codes"].items() if row["expires"] > stamp}
        box["retired"] = {key: until for key, until in box["retired"].items() if until > stamp}
        box["verified"] = {key: row for key, row in box["verified"].items() if row["expires"] > stamp}
        box["reasons"] = {key: row for key, row in box["reasons"].items() if row["expires"] > stamp}
        for row in box["calls"].values():
            if row.get("status") in ACTIVE and row["until"] <= stamp:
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


def cap_reason(ctx, box, key: str | None) -> str | None:
    day = datetime.fromtimestamp(now(), ctx.clock.tz).date().isoformat()
    today = [row for row in box.get("calls", {}).values() if row.get("day") == day]
    if len(today) >= ctx.settings.vobiz_calls_per_day:
        return "daily_cap"
    if key and sum(row.get("number") == key for row in today) >= ctx.settings.vobiz_calls_per_number_per_day:
        return "number_cap"
    return None


def issue(ctx, shop: str, worker: str, number: str) -> tuple[str, int]:
    if not number_allowed(ctx.settings.vobiz_inbound_allowlist, number):
        raise LineUnavailable("test_number")
    if reason := budget_reason(ctx):
        raise LineUnavailable(reason)
    key = phone_key(ctx, number)
    with state(ctx) as box:
        if reason := cap_reason(ctx, box, key):
            raise LineUnavailable(reason)
        # Keep one active code per workspace; the same handset can hold codes for separate workspaces.
        codes = {proof: row for proof, row in box["codes"].items() if row["shop"] != shop}
        for proof in box["codes"].keys() - codes.keys():
            box["retired"][proof] = box["codes"][proof]["expires"]
        for _ in range(100):
            code = f"{secrets.randbelow(10_000):04d}"
            proof = digest(ctx, "code", f"{key}:{code}")
            if proof not in codes and proof not in box["retired"]:
                expires = int(now()) + EXPIRES
                codes[proof] = {"shop": shop, "worker": worker, "number": key, "expires": expires}
                box["codes"] = codes
                box["reasons"].pop(shop, None)
                return code, expires
        raise LineUnavailable("line_busy")


def announce(ctx, shop: str, status: str) -> None:
    ctx.hub.publish(shop_topic(shop), {"kind": "phone_line", "status": status})


def _new_call(ctx, key: str, direction: str) -> dict:
    stamp = now()
    return {"number": key, "direction": direction, "status": "waiting", "wrong": 0,
            "day": datetime.fromtimestamp(stamp, ctx.clock.tz).date().isoformat(),
            "until": stamp + call_limit(ctx) + 35}


def mark_callback(ctx, shop: str, number: str, ident: str) -> None:
    key = phone_key(ctx, number)
    if not number_allowed(ctx.settings.vobiz_dial_allowlist, number):
        raise LineUnavailable("test_number")
    if reason := budget_reason(ctx):
        raise LineUnavailable(reason)
    with state(ctx) as box:
        verified = box["verified"].get(shop)
        if not verified or verified["number"] != key:
            raise LineUnavailable("number_unverified")
        if key in box["used"]:
            raise LineUnavailable("callback_used")
        if reason := cap_reason(ctx, box, key):
            raise LineUnavailable(reason)
        box["used"][key] = True  # reserve before REST. Unknown outcomes cannot be dialled again.
        box["calls"][ident] = {**_new_call(ctx, key, "outbound"), "shop": shop, "worker": verified["worker"]}
        box["reasons"].pop(shop, None)


def remember_nonce(ctx, path: str, nonce: str, fingerprint: str) -> bool:
    with state(ctx) as box:
        key = digest(ctx, "nonce", f"{path}:{nonce}")
        known = box["nonces"].get(key)
        if known is not None:
            return known == fingerprint
        box["nonces"][key] = fingerprint
        return True


def admit_inbound(ctx, ident: str, number: str) -> bool:
    key = phone_key(ctx, number)
    if not number_allowed(ctx.settings.vobiz_inbound_allowlist, number):
        return False
    existing = read(ctx).get("calls", {}).get(ident)
    if existing:
        return existing.get("status") in ACTIVE and existing.get("number") == key and existing["until"] > now()
    if not any(row["number"] == key and row["expires"] > now() for row in read(ctx).get("codes", {}).values()):
        return False
    balance_reason = budget_reason(ctx)
    affected = []
    with state(ctx) as box:
        existing = box["calls"].get(ident)
        if existing:
            return existing.get("status") in ACTIVE and existing.get("number") == key
        workspaces = [row["shop"] for row in box["codes"].values() if row["number"] == key]
        if not workspaces:
            return False
        reason = balance_reason or cap_reason(ctx, box, key)
        if not reason:
            box["calls"][ident] = _new_call(ctx, key, "inbound")
            return True
        for shop in workspaces:
            box["reasons"][shop] = {"reason": reason, "expires": now() + EXPIRES, "number": key}
            affected.append(shop)
        box["calls"][ident] = {"status": "ended"}
    for shop in affected:
        announce(ctx, shop, "unavailable")
    return False


def attach_outbound(ctx, ident: str, ref: str, number: str) -> bool:
    with state(ctx) as box:
        row = box["calls"].get(ident)
        if not row or row.get("status") not in ACTIVE or row.get("direction") != "outbound":
            return False
        if row["number"] != phone_key(ctx, number) or row.get("ref", ref) != ref:
            return False
        row["ref"] = ref
        return True


def take_stream(ctx, ident: str) -> dict | None:
    with state(ctx) as box:
        row = box["calls"].get(ident)
        if not row or row["status"] != "waiting":
            return None
        row["status"] = "streaming"
        return dict(row)


def redeem(ctx, ident: str, entry: str) -> tuple[dict | None, int]:
    with state(ctx) as box:
        row = box["calls"].get(ident)
        if not row or row["status"] != "streaming" or row.get("shop") or row["wrong"] >= 3:
            return None, 0
        proof = digest(ctx, "code", f"{row['number']}:{entry}") if len(entry) == 4 else ""
        linked = box["codes"].pop(proof, None)
        if linked:
            box["retired"][proof] = linked["expires"]
            row.update(shop=linked["shop"], worker=linked["worker"])
            box["verified"][linked["shop"]] = {
                "worker": linked["worker"], "number": row["number"], "expires": now() + EXPIRES,
            }
        else:
            row["wrong"] += 1
        return linked, max(3 - row["wrong"], 0)


def finish(ctx, ident: str, *, provider_ref: str | None = None) -> bool:
    with state(ctx) as box:
        row = box["calls"].setdefault(ident, {})
        if row.get("status") == "ended" or (provider_ref and row.get("ref", provider_ref) != provider_ref):
            return False
        row["status"] = "ended"
        shop = row.get("shop")
    if shop:
        announce(ctx, shop, "ended")
    return True
