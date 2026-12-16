"""The per-call trace: ordered, timestamped steps stored on the call row (`calls.trace`) and shown on the call detail.

Only these kinds and keys are ever stored, so a PIN, a setup code or a typed digit cannot get in by accident:
prompt (key, lang, source), phase, pin (what, result, tries_left), brain (via, ms, errors), outcome, hangup.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Connection, select, update

from app.context import AppContext
from app.db import calls, write_begin

SOURCES = {"cached", "live_sarvam", "fallback_text", "browser_tts", "provided", "unavailable"}
PHASES = {"language", "identity", "pin", "menu", "agent", "goodbye"}
PIN_WHAT = {"enter_pin", "setup_code", "new_pin", "repeat_pin"}
PIN_RESULT = {"ok", "wrong", "locked", "cleared", "silence", "mismatch", "saved", "short", "long"}
BRAIN_VIA = {"gemini", "fallback_model", "lyzr", "script", "owner", "opening", "language", "objection", "keypad"}
INTENTS = {"repeat", "read_weight", "read_fine_gold", "read_purity", "read_wastage", "read_making_details",
           "read_due", "read_labour", "read_gold_held", "read_money_owed",
           "on_track", "need_more_time", "confirm_yes", "confirm_no", "grams_wrong", "labour_wrong", "change_language",
           "unclear"}


def _text(v: Any, n: int = 40) -> str:
    return str(v)[:n]


def make_step(now: str, kind: str, **data: Any) -> dict[str, Any] | None:
    """One trace step with only allowed fields and values; None if the kind is unknown."""
    step: dict[str, Any] = {"t": now, "kind": kind}
    if kind == "prompt":
        step |= {"key": _text(data.get("key")), "lang": _text(data.get("lang"), 4),
                 "source": data.get("source") if data.get("source") in SOURCES else "provided"}
    elif kind == "phase":
        if data.get("phase") not in PHASES:
            return None
        step["phase"] = data["phase"]
    elif kind == "pin":
        if data.get("what") not in PIN_WHAT or data.get("result") not in PIN_RESULT:
            return None
        step |= {"what": data["what"], "result": data["result"]}
        if isinstance(data.get("tries_left"), int):
            step["tries_left"] = data["tries_left"]
    elif kind == "brain":
        step |= {"via": data.get("via") if data.get("via") in BRAIN_VIA else "script", "ms": int(data.get("ms") or 0),
                 "errors": [_text(e, 60) for e in (data.get("errors") or [])][:3]}
        parts = str(data.get("intent") or "").split("+")
        if parts != [""] and all(p in INTENTS for p in parts):
            step["intent"] = "+".join(parts[:4])
    elif kind == "outcome":
        step["outcome"] = _text(data.get("outcome"))
    elif kind == "hangup":
        step["reason"] = _text(data.get("reason"))
    else:
        return None
    return step


def append(conn: Connection, call_id: str, steps: list[dict[str, Any]]) -> None:
    """Add finished steps to a call's trace, inside the caller's transaction."""
    if not steps:
        return
    have = conn.execute(select(calls.c.trace).where(calls.c.id == call_id)).scalar() or []
    conn.execute(update(calls).where(calls.c.id == call_id).values(trace=[*have, *steps]))


def add(ctx: AppContext, call_id: str, kind: str, **data: Any) -> None:
    step = make_step(ctx.clock.now_iso(), kind, **data)
    if step:
        with write_begin(ctx.engine) as conn:
            append(conn, call_id, [step])
