"""PIN, setup codes and lockout for the keypad helpline. Interface stub from Phase 0: Track C
implements it. The PIN and the setup code are never logged, evented, or returned after issue."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from app.context import AppContext

Result = Literal["ok", "wrong", "locked"]


def pin_state(ctx: AppContext, karigar_id: str) -> Literal["unset", "set", "locked"]:
    raise NotImplementedError


def locked_until(ctx: AppContext, karigar_id: str) -> datetime | None:
    raise NotImplementedError


def redeem_setup_code(ctx: AppContext, karigar_id: str, code: str, *, call_ref: str) -> Result:
    """Wrong or expired code counts toward the shared 3-try lockout; the 3rd returns "locked"."""
    raise NotImplementedError


def set_pin(ctx: AppContext, karigar_id: str, pin: str, *, call_ref: str) -> None:
    """Hash with scrypt + salt + PIN_PEPPER, store, and write helpline_pin_set."""
    raise NotImplementedError


def check_pin(ctx: AppContext, karigar_id: str, pin: str, *, call_ref: str) -> Result:
    """3rd wrong try sets locked_until = now + 15 min and writes helpline_lockout."""
    raise NotImplementedError


def record_signin(ctx: AppContext, karigar_id: str, *, call_ref: str, first_time: bool) -> None:
    raise NotImplementedError


def issue_setup_code(ctx: AppContext, shop_id: str, karigar_id: str) -> tuple[str, str]:
    """Returns (code, expires_at). Voids older unused codes. Writes no event."""
    raise NotImplementedError


def reset_pin(ctx: AppContext, shop_id: str, karigar_id: str) -> tuple[str, str]:
    """Owner reset: clear PIN and lock, void codes, write helpline_pin_reset (actor owner), issue a code."""
    raise NotImplementedError
