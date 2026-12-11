"""WhatsApp adapters.

* SimulatorWhatsApp keeps messages in our own table; the demo phone page shows them and its
  buttons call the very same inbound handler as the real webhook.
* MetaWhatsApp sends through the WhatsApp Cloud API. Free-form and button messages only work
  inside the 24-hour window after the karigar last wrote to us; outside it an approved template
  is needed, so we either send the configured template or report `window_closed` honestly.
"""

from __future__ import annotations

import logging
import secrets
from dataclasses import dataclass, field
from typing import Protocol

import httpx

from app.config import Settings

log = logging.getLogger(__name__)

BODY_LIMIT = 1024
BUTTON_TITLE_LIMIT = 20
MAX_BUTTONS = 3


@dataclass
class OutboundMessage:
    to_phone: str
    body: str
    buttons: list[tuple[str, str]] = field(default_factory=list)  # (id, title)
    template_text: str | None = None  # one-line summary used as the template parameter
    language: str = "en"
    callback_ref: str | None = None


@dataclass
class SendResult:
    status: str  # sent | failed | window_closed
    provider_message_id: str | None = None
    error: str | None = None


@dataclass
class InboundMessage:
    from_phone: str
    provider_message_id: str
    kind: str  # text | button | audio | other
    text: str | None = None
    button_id: str | None = None
    media_id: str | None = None


@dataclass
class StatusUpdate:
    provider_message_id: str
    status: str  # sent | delivered | read | failed
    callback_ref: str | None = None
    error: str | None = None


class WhatsAppProvider(Protocol):
    name: str

    def send(self, msg: OutboundMessage, *, window_open: bool) -> SendResult: ...

    def download_media(self, media_id: str) -> tuple[bytes, str]: ...


class SimulatorWhatsApp:
    name = "simulator"

    def send(self, msg: OutboundMessage, *, window_open: bool) -> SendResult:
        return SendResult("sent", f"sim_{secrets.token_hex(8)}")

    def download_media(self, media_id: str) -> tuple[bytes, str]:
        raise LookupError("the simulator stores voice notes as uploads; there is no remote media")


def to_wa_number(phone: str) -> str:
    """WhatsApp wants digits with the country code and no plus sign."""
    return "".join(ch for ch in phone if ch.isdigit())


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


class MetaWhatsApp:
    name = "meta"

    def __init__(self, settings: Settings, http: httpx.Client | None = None):
        self.s = settings
        self.http = http or httpx.Client(timeout=10)
        self.base = f"https://graph.facebook.com/{settings.meta_graph_version}"

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.s.meta_wa_token}"}

    def build_payload(self, msg: OutboundMessage, *, window_open: bool) -> dict | None:
        envelope = {"messaging_product": "whatsapp", "to": to_wa_number(msg.to_phone)}
        if msg.callback_ref:
            envelope["biz_opaque_callback_data"] = msg.callback_ref
        if not window_open:
            code = self.s.meta_wa_template_codes.get(msg.language)
            legacy = self.s.meta_wa_template_lang
            if not code and legacy.split("_")[0] == msg.language:
                code = legacy
            if not self.s.meta_wa_template_name or not code:
                return None
            summary = " ".join((msg.template_text or msg.body).split())
            if len(summary) > BODY_LIMIT:
                return None
            return {
                **envelope, "type": "template",
                "template": {
                    "name": self.s.meta_wa_template_name,
                    "language": {"code": code},
                    "components": [{"type": "body", "parameters": [
                        {"type": "text", "text": summary}]}],
                },
            }
        if msg.buttons:
            return {
                **envelope, "type": "interactive",
                "interactive": {
                    "type": "button",
                    "body": {"text": _clip(msg.body, BODY_LIMIT)},
                    "action": {"buttons": [
                        {"type": "reply", "reply": {"id": bid, "title": _clip(title, BUTTON_TITLE_LIMIT)}}
                        for bid, title in msg.buttons[:MAX_BUTTONS]
                    ]},
                },
            }
        return {**envelope, "type": "text",
                "text": {"body": _clip(msg.body, 4096), "preview_url": True}}

    def send(self, msg: OutboundMessage, *, window_open: bool) -> SendResult:
        payload = self.build_payload(msg, window_open=window_open)
        if payload is None:
            return SendResult("window_closed", error="no approved template fits this message and recipient language")
        try:
            r = self.http.post(f"{self.base}/{self.s.meta_wa_phone_number_id}/messages",
                               headers=self._headers(), json=payload)
        except httpx.HTTPError as exc:
            log.warning("whatsapp provider request did not complete: %s", type(exc).__name__)
            return SendResult("unknown", error="provider response unavailable")
        if r.status_code >= 400:
            log.warning("whatsapp send rejected: HTTP %s", r.status_code)
            return SendResult("failed" if r.status_code < 500 else "unknown", error=f"provider HTTP {r.status_code}")
        data = r.json()
        mid = (data.get("messages") or [{}])[0].get("id")
        return SendResult("accepted", mid) if mid else SendResult("unknown", error="missing provider message ID")

    def download_media(self, media_id: str) -> tuple[bytes, str]:
        meta = self.http.get(f"{self.base}/{media_id}", headers=self._headers())
        meta.raise_for_status()
        info = meta.json()
        blob = self.http.get(info["url"], headers=self._headers())
        blob.raise_for_status()
        return blob.content, info.get("mime_type", "audio/ogg")


def parse_meta_webhook(payload: dict) -> tuple[list[InboundMessage], list[StatusUpdate]]:
    """Pull messages and delivery statuses out of a Cloud API webhook body."""
    inbound: list[InboundMessage] = []
    statuses: list[StatusUpdate] = []
    for entry in payload.get("entry", []) or []:
        for change in entry.get("changes", []) or []:
            value = change.get("value", {}) or {}
            for m in value.get("messages", []) or []:
                kind = m.get("type")
                base = {"from_phone": "+" + str(m.get("from", "")), "provider_message_id": m.get("id", "")}
                if kind == "text":
                    inbound.append(InboundMessage(kind="text", text=(m.get("text") or {}).get("body", ""), **base))
                elif kind == "interactive":
                    reply = (m.get("interactive") or {}).get("button_reply") or {}
                    inbound.append(InboundMessage(kind="button", button_id=reply.get("id"), text=reply.get("title"),
                                                  **base))
                elif kind == "button":  # quick-reply buttons on templates
                    b = m.get("button") or {}
                    inbound.append(InboundMessage(kind="button", button_id=b.get("payload"), text=b.get("text"),
                                                  **base))
                elif kind == "audio":
                    inbound.append(InboundMessage(kind="audio", media_id=(m.get("audio") or {}).get("id"), **base))
                else:
                    inbound.append(InboundMessage(kind="other", **base))
            for st in value.get("statuses", []) or []:
                if st.get("id") and st.get("status"):
                    errors = st.get("errors") or []
                    code = errors[0].get("code") if errors else None
                    statuses.append(StatusUpdate(st["id"], st["status"], st.get("biz_opaque_callback_data"),
                                                 f"provider error {code}" if isinstance(code, int) else None))
    return inbound, statuses


def make_whatsapp(settings: Settings) -> WhatsAppProvider:
    if settings.whatsapp_provider == "meta":
        return MetaWhatsApp(settings)
    if settings.whatsapp_provider == "openwa":
        from app.integrations.openwa import OpenWA

        return OpenWA(settings)
    return SimulatorWhatsApp()
