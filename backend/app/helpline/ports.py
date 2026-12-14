"""What the helpline state machine talks to. Interface stub from Phase 0: Track B codes the machine
against `HelplineBackend` (faked in tests); `app.helpline.service` adapts it to the real services."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol


class HelplineDisabled(RuntimeError):
    """PIN_PEPPER is not set, so the helpline must not start."""


@dataclass(frozen=True)
class Say:
    key: str  # prompt key in the catalogue
    vars: dict[str, Any] = field(default_factory=dict)
    lang: str | None = None  # None = the session's language; the language menu sets it per option


@dataclass(frozen=True)
class Hangup:
    reason: str


@dataclass(frozen=True)
class HandOff:
    call_id: str  # key 9: the bridge continues on this (authenticated) call row with STT + the AI


@dataclass(frozen=True)
class Verified:
    """Outbound call: the karigar's PIN was right. Only now may the agent speak any job detail."""


Out = Say | Hangup | HandOff | Verified


@dataclass(frozen=True)
class KarigarInfo:
    id: str
    language: str  # "en" | "hi" | "te" | "kn" (anything else behaves as "en")
    name: str
    shop_language: str = "en"  # the shop's default language: the greeting is in it
    language_chosen: bool = False  # he picked a language from the menu on an earlier call


@dataclass(frozen=True)
class JobInfo:
    job_no: int
    item: str  # spoken name in the karigar's language
    weight: str  # spoken grams, e.g. "62.4"
    due_date: str  # ISO date
    version_seq: int  # the exact receipt, settlement proposal or payment being read
    amount_paise: int = 0
    detail: str = ""
    terms_change: bool = False  # menu 5 also reviews amendments, with a separate read-back


@dataclass(frozen=True)
class DuesInfo:
    total_paise: int
    lines: list[tuple[int, int]]  # (job_no, owed_paise)


ActionResult = Literal["done", "already", "not_eligible", "stale", "review"]
ActionKind = Literal["ready", "parchi", "settlement", "payment"]


class HelplineBackend(Protocol):
    def find_karigar(self, phone: str) -> KarigarInfo | None: ...
    def request_callback(self, karigar_id: str, call_ref: str) -> None: ...  # outbound, no PIN yet: ask the owner
    def ask_shop_to_call(self, karigar_id: str) -> None: ...
    def set_language(self, karigar_id: str, lang: str) -> None: ...  # saved; the menu is skipped next time
    def names(self, karigar_id: str, lang: str) -> tuple[str, str]: ...  # (his name, shop name) in lang's script
    def pin_state(self, karigar_id: str) -> Literal["unset", "set", "locked"]: ...
    def pin_tries_left(self, karigar_id: str) -> int: ...  # from the persisted counter, not the call's own count
    def redeem_setup_code(self, karigar_id: str, code: str, call_ref: str) -> Literal["ok", "wrong", "locked"]: ...
    def set_pin(self, karigar_id: str, pin: str, call_ref: str) -> None: ...
    def check_pin(self, karigar_id: str, pin: str, call_ref: str) -> Literal["ok", "wrong", "locked"]: ...
    def record_signin(self, karigar_id: str, call_ref: str, first_time: bool) -> None: ...
    def open_jobs(self, karigar_id: str) -> list[JobInfo]: ...
    def dues(self, karigar_id: str) -> DuesInfo: ...
    def pickable(self, karigar_id: str, kind: ActionKind) -> list[JobInfo]: ...
    def mark_ready(self, karigar_id: str, job_no: int, version_seq: int, call_ref: str) -> ActionResult: ...
    def confirm_parchi(self, karigar_id: str, job_no: int, version_seq: int, call_ref: str) -> ActionResult: ...
    def respond(self, karigar_id: str, job: JobInfo, kind: ActionKind, agree: bool) -> ActionResult: ...
    def start_ai_call(self, karigar_id: str, phone: str) -> str: ...  # returns the call id


def __getattr__(name: str):  # ports.HelplineSession stays importable; the implementation is in machine.py
    if name == "HelplineSession":
        from app.helpline.machine import HelplineSession

        return HelplineSession
    raise AttributeError(name)
