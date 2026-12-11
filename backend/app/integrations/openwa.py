"""Adapter for the self-hosted rmyndharis/OpenWA gateway."""

import re
from base64 import b64decode
from binascii import Error as Base64Error

import httpx

from app.config import Settings
from app.integrations.whatsapp import InboundMessage, OutboundMessage, SendResult, StatusUpdate, to_wa_number

PHONE_JID = re.compile(r"([1-9][0-9]{6,14})@(?:c\.us|s\.whatsapp\.net)")
LID = re.compile(r"[0-9]{1,30}@lid")
TEXT_ACTION = re.compile(r"(?i:reply) ((?:c|d|sa|sd|pc|pd|mp):job_[a-f0-9]{12}(?::[0-9]+)?)")


class OpenWA:
    name = "openwa"

    def __init__(self, settings: Settings, http: httpx.Client | None = None):
        self.base = f"{settings.openwa_url.rstrip('/')}/api/sessions/{settings.openwa_session_id}"
        self.headers = {"X-API-Key": settings.openwa_api_key or ""}
        self.http = http or httpx.Client(timeout=10, trust_env=False)

    def send(self, msg: OutboundMessage, *, window_open: bool) -> SendResult:
        actions = "\n".join(f"{label} → reply {action}" for action, label in msg.buttons)
        body = f"{msg.body}\n\n{actions}" if actions else msg.body
        if len(body) > 4096:
            return SendResult("failed", error="message exceeds OpenWA's 4096-character limit")
        headers = dict(self.headers)
        if msg.callback_ref:
            headers["Idempotency-Key"] = msg.callback_ref
        try:
            response = self.http.post(
                f"{self.base}/messages/send-text", headers=headers,
                json={"chatId": f"{to_wa_number(msg.to_phone)}@c.us", "text": body, "linkPreview": False},
            )
            if not response.is_success:
                status = "unknown" if response.status_code >= 500 or response.status_code in {408, 409} else "failed"
                return SendResult(status, error=f"OpenWA HTTP {response.status_code}")
            message_id = response.json().get("messageId")
        except (httpx.HTTPError, ValueError, AttributeError):
            return SendResult("unknown", error="OpenWA response unavailable")
        if not isinstance(message_id, str) or not 0 < len(message_id) <= 120:
            return SendResult("unknown", error="missing or invalid OpenWA message ID")
        return SendResult("accepted", message_id)

    def phone_for_sender(self, sender: str) -> str | None:
        match = PHONE_JID.fullmatch(sender)
        if match:
            return "+" + match[1]
        if not LID.fullmatch(sender):
            return None
        reply = self.http.get(f"{self.base}/contacts/{sender}/phone", headers=self.headers)
        reply.raise_for_status()
        phone = reply.json().get("phone")
        match = PHONE_JID.fullmatch(str(phone))
        if match:
            return "+" + match[1]
        if re.fullmatch(r"\+?[1-9][0-9]{6,14}", str(phone)):
            return "+" + str(phone).lstrip("+")
        return None

    def download_media(self, media_id: str) -> tuple[bytes, str]:
        raise LookupError("OpenWA pilot transcribes voice notes delivered inline")


def inbound_message(data: dict, phone: str) -> tuple[InboundMessage, tuple[bytes, str] | None]:
    body = data.get("body")
    text = body if isinstance(body, str) else ""
    action = TEXT_ACTION.fullmatch(text.strip()) if data.get("type") == "text" else None
    if action:
        return InboundMessage(phone, data["id"], "button", text=text, button_id=action[1]), None
    if data.get("type") in ("voice", "audio"):
        media = data.get("media")
        if isinstance(media, dict) and isinstance(media.get("data"), str):
            try:
                audio = b64decode(media["data"], validate=True)
            except Base64Error:
                audio = b""
            mime = media.get("mimetype")
            if audio and isinstance(mime, str) and mime.startswith("audio/"):
                return InboundMessage(phone, data["id"], "audio"), (audio, mime)
        return InboundMessage(phone, data["id"], "audio"), None
    return InboundMessage(phone, data["id"], "text" if data.get("type") == "text" else "other", text), None


def receipt(event: str, data: dict) -> StatusUpdate | None:
    message_id = data.get("messageId") or data.get("id")
    status = data.get("status")
    if event == "message.failed":
        status = "failed"
    if status == "played":
        status = "read"
    if isinstance(message_id, str) and 0 < len(message_id) <= 120 and status in ("sent", "delivered", "read", "failed"):
        return StatusUpdate(message_id, status, error="OpenWA reported a send failure" if status == "failed" else None)
    return None
