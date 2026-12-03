"""PIN, setup codes and lockout for the keypad helpline.

The PIN and the setup code are never logged, evented, or returned after issue. Hash = scrypt over
HMAC-SHA256(PIN_PEPPER, pin) with a per-karigar salt; setup codes are stored as HMAC(SECRET_KEY, id:code).
Lockout only blocks the helpline: no other channel reads `locked_until`.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from typing import Any, Literal

from sqlalchemy import Connection, delete, insert, select, update

from app.context import AppContext
from app.core.clock import iso, parse_iso
from app.db import karigars, pin_setup_codes, write_begin
from app.domain.job import Actor, EventType
from app.services.directory import DirectoryError, get_karigar
from app.services.store import record_karigar_event

Result = Literal["ok", "wrong", "locked"]

CODE_TTL = timedelta(hours=24)
LOCK_FOR = timedelta(minutes=15)
MAX_TRIES = 3
CHANNEL = "keypad"


class PepperMissing(RuntimeError):
    """PIN_PEPPER is not set, so no PIN can be hashed or checked."""


def _digits(value: object, n: int) -> bool:
    return isinstance(value, str) and len(value) == n and value.isascii() and value.isdigit()


def _hash_pin(ctx: AppContext, pin: str, salt: bytes) -> str:
    pepper = ctx.settings.pin_pepper
    if not pepper:
        raise PepperMissing("PIN_PEPPER is not set")
    pre = hmac.new(pepper.encode(), pin.encode(), hashlib.sha256).digest()
    return hashlib.scrypt(pre, salt=salt, n=2**14, r=8, p=1, dklen=32).hex()


def _code_hash(ctx: AppContext, karigar_id: str, code: str) -> str:
    return hmac.new(ctx.settings.secret_key.encode(), f"{karigar_id}:{code}".encode(), hashlib.sha256).hexdigest()


def _row(conn: Connection, karigar_id: str) -> dict[str, Any]:
    row = conn.execute(select(karigars).where(karigars.c.id == karigar_id).with_for_update()).mappings().first()
    if row is None:
        raise DirectoryError("no_karigar", "karigar not found")
    return dict(row)


def _is_locked(k: dict[str, Any], now: str) -> bool:
    return bool(k["locked_until"]) and k["locked_until"] > now


def _fail(ctx: AppContext, conn: Connection, k: dict[str, Any], call_ref: str) -> Result:
    """Count one wrong try (PIN or setup code); the third locks the helpline for 15 minutes."""
    n = k["failed_pin_attempts"] + 1
    if n < MAX_TRIES:
        conn.execute(update(karigars).where(karigars.c.id == k["id"]).values(failed_pin_attempts=n))
        return "wrong"
    until = iso(ctx.clock.now() + LOCK_FOR)
    conn.execute(update(karigars).where(karigars.c.id == k["id"]).values(failed_pin_attempts=0,
                                                                         locked_until=until))
    record_karigar_event(conn, ctx.clock, shop_id=k["shop_id"], karigar_id=k["id"],
                         type=EventType.HELPLINE_LOCKOUT.value, payload={"call_ref": call_ref, "until": until},
                         actor=Actor.SYSTEM.value, channel=CHANNEL)
    return "locked"


def pin_state(ctx: AppContext, karigar_id: str) -> Literal["unset", "set", "locked"]:
    with ctx.engine.connect() as conn:
        k = _row(conn, karigar_id)
    if _is_locked(k, ctx.clock.now_iso()):
        return "locked"
    return "set" if k["pin_hash"] else "unset"


def tries_left(ctx: AppContext, karigar_id: str) -> int:
    """Tries left in this lock window, from the persisted counter (shared by the PIN and the setup code)."""
    with ctx.engine.connect() as conn:
        k = _row(conn, karigar_id)
    return max(MAX_TRIES - int(k["failed_pin_attempts"] or 0), 0)


def locked_until(ctx: AppContext, karigar_id: str) -> datetime | None:
    with ctx.engine.connect() as conn:
        k = _row(conn, karigar_id)
    if not _is_locked(k, ctx.clock.now_iso()):
        return None
    return parse_iso(k["locked_until"])


def redeem_setup_code(ctx: AppContext, karigar_id: str, code: str, *, call_ref: str) -> Result:
    """Wrong or expired code counts toward the shared 3-try lockout; the 3rd returns "locked".
    A right code is not used up here: set_pin does that, so a call that drops mid-setup can retry."""
    with write_begin(ctx.engine) as conn:
        k = _row(conn, karigar_id)
        now = ctx.clock.now_iso()
        if _is_locked(k, now):
            return "locked"
        row = None
        if _digits(code, 6):
            row = conn.execute(select(pin_setup_codes).where(
                pin_setup_codes.c.code_hash == _code_hash(ctx, karigar_id, code),
                pin_setup_codes.c.karigar_id == karigar_id)).mappings().first()
        if row is None or row["used_at"] is not None or row["expires_at"] <= now:
            return _fail(ctx, conn, k, call_ref)
        # the code is only used up when the new PIN is saved (set_pin), so a dropped call can retry it
        conn.execute(update(karigars).where(karigars.c.id == karigar_id).values(failed_pin_attempts=0))
        return "ok"


def set_pin(ctx: AppContext, karigar_id: str, pin: str, *, call_ref: str) -> None:
    """Hash with scrypt + salt + PIN_PEPPER, store, and write helpline_pin_set."""
    if not _digits(pin, 4):
        raise ValueError("the PIN must be exactly 4 digits")
    salt = secrets.token_bytes(16)
    digest = _hash_pin(ctx, pin, salt)
    with write_begin(ctx.engine) as conn:
        k = _row(conn, karigar_id)
        conn.execute(update(karigars).where(karigars.c.id == karigar_id).values(
            pin_hash=digest, pin_salt=salt.hex(), pin_set_at=ctx.clock.now_iso(), failed_pin_attempts=0))
        conn.execute(update(pin_setup_codes).where(pin_setup_codes.c.karigar_id == karigar_id,
                                                   pin_setup_codes.c.used_at.is_(None))
                     .values(used_at=ctx.clock.now_iso()))
        record_karigar_event(conn, ctx.clock, shop_id=k["shop_id"], karigar_id=karigar_id,
                             type=EventType.HELPLINE_PIN_SET.value, payload={"call_ref": call_ref},
                             actor=Actor.KARIGAR.value, channel=CHANNEL)


def check_pin(ctx: AppContext, karigar_id: str, pin: str, *, call_ref: str) -> Result:
    """3rd wrong try sets locked_until = now + 15 min and writes helpline_lockout."""
    if not ctx.settings.pin_pepper:
        raise PepperMissing("PIN_PEPPER is not set")
    with write_begin(ctx.engine) as conn:
        k = _row(conn, karigar_id)
        if _is_locked(k, ctx.clock.now_iso()):
            return "locked"
        good = False
        if k["pin_hash"] and k["pin_salt"] and _digits(pin, 4):
            good = hmac.compare_digest(_hash_pin(ctx, pin, bytes.fromhex(k["pin_salt"])), k["pin_hash"])
        if not good:
            return _fail(ctx, conn, k, call_ref)
        conn.execute(update(karigars).where(karigars.c.id == karigar_id).values(failed_pin_attempts=0))
        return "ok"


def record_signin(ctx: AppContext, karigar_id: str, *, call_ref: str, first_time: bool) -> None:
    with write_begin(ctx.engine) as conn:
        k = _row(conn, karigar_id)
        record_karigar_event(conn, ctx.clock, shop_id=k["shop_id"], karigar_id=karigar_id,
                             type=EventType.HELPLINE_SIGNIN.value,
                             payload={"call_ref": call_ref, "first_time": first_time},
                             actor=Actor.KARIGAR.value, channel=CHANNEL)


def _issue(ctx: AppContext, conn: Connection, karigar_id: str) -> tuple[str, str]:
    code = f"{secrets.randbelow(10**6):06d}"
    expires = iso(ctx.clock.now() + CODE_TTL)
    conn.execute(delete(pin_setup_codes).where(pin_setup_codes.c.karigar_id == karigar_id))  # voids older codes
    conn.execute(insert(pin_setup_codes).values(code_hash=_code_hash(ctx, karigar_id, code), karigar_id=karigar_id,
                                                expires_at=expires))
    return code, expires


def _owned(conn: Connection, shop_id: str, karigar_id: str) -> dict[str, Any]:
    k = get_karigar(conn, karigar_id, shop_id=shop_id)
    if k["erased_at"]:
        raise DirectoryError("erased", "this karigar's data was erased")
    return k


def issue_setup_code(ctx: AppContext, shop_id: str, karigar_id: str) -> tuple[str, str]:
    """Returns (code, expires_at). Voids older unused codes. Writes no event."""
    with write_begin(ctx.engine) as conn:
        _owned(conn, shop_id, karigar_id)
        return _issue(ctx, conn, karigar_id)


def reset_pin(ctx: AppContext, shop_id: str, karigar_id: str) -> tuple[str, str]:
    """Owner reset: clear PIN and lock, void codes, write helpline_pin_reset (actor owner), issue a code."""
    with write_begin(ctx.engine) as conn:
        _owned(conn, shop_id, karigar_id)
        conn.execute(update(karigars).where(karigars.c.id == karigar_id).values(
            pin_hash=None, pin_salt=None, pin_set_at=None, failed_pin_attempts=0, locked_until=None))
        record_karigar_event(conn, ctx.clock, shop_id=shop_id, karigar_id=karigar_id,
                             type=EventType.HELPLINE_PIN_RESET.value, payload={}, actor=Actor.OWNER.value,
                             channel="web")
        return _issue(ctx, conn, karigar_id)
