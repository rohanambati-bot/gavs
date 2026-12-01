"""The contract every telephony provider (Plivo, Vobiz) implements. Interface stub from Phase 0:
Track A fills in the adapters; nothing else imports provider internals."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol


class NotSupported(RuntimeError):
    """The provider has no such feature (e.g. Plivo has no REST text-to-speech here)."""


@dataclass(frozen=True)
class StreamEvent:
    """One normalised frame from the provider's media WebSocket."""

    kind: Literal["start", "media", "dtmf", "closed"]
    call_ref: str | None = None  # the provider's call id (Vobiz CallUUID / Plivo call uuid)
    stream_id: str | None = None  # Vobiz needs it on every command; Plivo: None
    audio_b64: str | None = None  # media only
    sample_rate: int | None = None  # start only: inbound audio rate
    digit: str | None = None  # dtmf only: one of 0-9 * # A-D


class TelephonyProvider(Protocol):
    name: str  # "plivo" | "vobiz"

    # REST side
    def place_call(self, ctx, *, call_id: str, to_phone: str) -> str | None: ...  # provider call id

    def hangup(self, ctx, provider_call_id: str) -> None: ...

    def speak_text(self, ctx, provider_call_id: str, text: str, lang: str) -> None: ...  # raises NotSupported

    # webhook side
    def answer_xml(self, ctx, *, call_id: str | None, inbound: bool, call_ref: str | None = None) -> str: ...

    def webhook_ok(self, ctx, *, call_id: str | None, token: str | None) -> bool: ...

    # WebSocket side
    def parse_frame(self, raw: str) -> StreamEvent | None: ...  # None = ignore this frame

    def play_frame(self, ulaw: bytes, *, stream_id: str | None) -> str: ...  # JSON text to send

    def clear_frame(self, *, stream_id: str | None) -> str | None: ...
