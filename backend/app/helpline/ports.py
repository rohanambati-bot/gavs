"""What the helpline state machine talks to. Interface stub from Phase 0: Track B codes the machine
against `HelplineBackend` (faked in tests); `app.helpline.service` adapts it to the real services."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Protocol


class HelplineDisabled(RuntimeError):
    """PIN_PEPPER is not set, so the helpline must not start."""


@dataclass(frozen=True)
class Say:
    key: str  # prompt key in the catalogue
    vars: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Hangup:
    reason: str


@dataclass(frozen=True)
class HandOff:
    call_id: str  # key 9: the bridge continues on this (authenticated) call row with STT + the AI


Out = Say | Hangup | HandOff


@dataclass(frozen=True)
class KarigarInfo:
    id: str
    language: str  # "hi" | "en" (anything else behaves as "hi")
    name: str


@dataclass(frozen=True)
class JobInfo:
    job_no: int
    item: str  # spoken name in the karigar's language
    weight: str  # spoken grams, e.g. "62.4"
    due_date: str  # ISO date
    version_seq: int  # the parchi version read out (confirm is bound to it)


@dataclass(frozen=True)
class DuesInfo:
    total_paise: int
    lines: list[tuple[int, int]]  # (job_no, owed_paise)


class HelplineBackend(Protocol):
    def find_karigar(self, phone: str) -> KarigarInfo | None: ...
    def pin_state(self, karigar_id: str) -> Literal["unset", "set", "locked"]: ...
    def redeem_setup_code(self, karigar_id: str, code: str, call_ref: str) -> Literal["ok", "wrong", "locked"]: ...
    def set_pin(self, karigar_id: str, pin: str, call_ref: str) -> None: ...
    def check_pin(self, karigar_id: str, pin: str, call_ref: str) -> Literal["ok", "wrong", "locked"]: ...
    def record_signin(self, karigar_id: str, call_ref: str, first_time: bool) -> None: ...
    def open_jobs(self, karigar_id: str) -> list[JobInfo]: ...
    def dues(self, karigar_id: str) -> DuesInfo: ...
    def pickable(self, karigar_id: str, kind: Literal["ready", "parchi"]) -> list[JobInfo]: ...
    def mark_ready(self, karigar_id: str, job_no: int, version_seq: int, call_ref: str) -> Literal["done", "already", "not_eligible", "stale"]: ...
    def confirm_parchi(self, karigar_id: str, job_no: int, version_seq: int, call_ref: str) -> Literal["done", "already", "not_eligible", "stale"]: ...
    def start_ai_call(self, karigar_id: str, phone: str) -> str: ...  # returns the call id


class HelplineSession:
    """One inbound call. Pure logic: no I/O except through `backend`; time comes from `now`."""

    mode: Literal["keypad", "ai"]

    def __init__(self, backend: HelplineBackend, *, from_phone: str, call_ref: str, now: Callable[[], datetime]):
        raise NotImplementedError

    def on_start(self) -> list[Out]:
        raise NotImplementedError

    def on_digit(self, digit: str) -> list[Out]:
        raise NotImplementedError

    def on_idle(self) -> list[Out]:  # the bridge calls this about once a second
        raise NotImplementedError

    def on_hangup(self) -> None:
        raise NotImplementedError
