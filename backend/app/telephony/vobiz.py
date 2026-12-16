"""Vobiz carrier adapter. Browser telephony continues to use BrowserProvider."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode
from xml.sax.saxutils import escape

import httpx

from app.telephony.base import StreamEvent

API = "https://api.vobiz.ai/api/v1/Account"
PREFIX = "/api/telephony/vobiz"
REFERENCE = re.compile(r"[A-Za-z0-9_-]{8,100}")
DIGITS = "0123456789*#"


class VobizError(RuntimeError):
    """A safe error message that contains no request data or credentials."""


def normalize_number(raw: str) -> str:
    value = raw.strip()
    if not re.fullmatch(r"\+?[0-9 ()-]{7,28}", value):
        raise ValueError("Use a telephone number with its country code")
    digits = re.sub(r"[^0-9]", "", value)
    if not value.startswith("+"):
        if digits.startswith("00"):
            digits = digits[2:]
        elif len(digits) == 10:
            digits = "91" + digits
    if not re.fullmatch(r"[1-9][0-9]{6,14}", digits) or digits.startswith("999"):
        raise ValueError("Use a telephone number with its country code")
    return "+" + digits


def normalize_indian_mobile(raw: str) -> str:
    digits = re.sub(r"[\s.()\[\]-]", "", raw).removeprefix("+").removeprefix("0")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if not re.fullmatch(r"[6-9][0-9]{9}", digits):
        raise ValueError("Enter an Indian mobile number")
    return "+91" + digits


def allowed_numbers(raw: str) -> set[str]:
    return {normalize_indian_mobile(number) for number in raw.split(",") if number.strip()}


def number_allowed(raw: str, number: str) -> bool:
    return not raw.strip() or number in allowed_numbers(raw)


def callback_signature_ok(ctx, path: str, headers) -> bool:
    key = ctx.settings.vobiz_auth_token
    signature = headers.get("x-vobiz-signature-v3", "")
    nonce = headers.get("x-vobiz-signature-v3-nonce", "")
    if not (key and re.fullmatch(r"[\x21-\x7e]{1,128}", nonce) and len(signature) == 44 and signature.isascii()):
        return False
    url = ctx.settings.public_api_url.rstrip("/") + path
    expected = base64.b64encode(hmac.digest(key.encode(), f"{url}.{nonce}".encode(), "sha256")).decode()
    return hmac.compare_digest(expected, signature)



def callback_form_ok(ctx, path: str, form: dict[str, str], signature: str) -> bool:
    # V3 authenticates the URL and nonce. Only V1 also signs the decoded form (including caller ID).
    if len(signature) != 28 or not signature.isascii():
        return False
    url = ctx.settings.public_api_url.rstrip("/") + path
    parameters = "&".join(f"{key}={form[key]}" for key in sorted(form))
    message = (url + parameters).encode()
    expected = base64.b64encode(hmac.digest(ctx.settings.vobiz_auth_token.encode(), message, "sha1")).decode()
    return hmac.compare_digest(expected, signature)


def digest(ctx, purpose: str, value: str) -> str:
    return hmac.new(ctx.settings.secret_key.encode(), f"vobiz:{purpose}:{value}".encode(), hashlib.sha256).hexdigest()


def call_limit(ctx) -> int:
    return ctx.settings.call_max_seconds or 180


class VobizProvider:
    name = "vobiz"
    chunk = 480

    def __init__(self, http: httpx.Client | None = None):
        self.http = http or httpx.Client(timeout=httpx.Timeout(5, connect=3), follow_redirects=False)

    def _request(self, ctx, method: str, path: str, **kwargs) -> dict:
        s = ctx.settings
        try:
            response = self.http.request(method, f"{API}/{s.vobiz_auth_id}/{path}",
                                         headers={"X-Auth-ID": s.vobiz_auth_id, "X-Auth-Token": s.vobiz_auth_token},
                                         **kwargs)
            response.raise_for_status()
            data = response.json() if response.content else {}
        except (httpx.HTTPError, ValueError):
            raise VobizError("Vobiz did not confirm the request") from None
        if not isinstance(data, dict):
            raise VobizError("Vobiz returned an invalid response")
        return data

    def available_balance(self, ctx) -> Decimal:
        data = self._request(ctx, "GET", "balance/INR")
        try:
            balance = Decimal(str(data["available_balance"]))
            # Promo credit is spent first and kept apart from available_balance (17 Dec: ₹25 paid + ₹41.18 promo).
            promo = Decimal(str(data.get("promotional_balance") or 0)) - Decimal(
                str(data.get("promotional_reserved_balance") or 0))
            if data.get("currency") != "INR" or data.get("status") != "active" or not (
                    balance.is_finite() and promo.is_finite()):
                raise ValueError
            balance += max(promo, Decimal(0))
        except (KeyError, ValueError, InvalidOperation):
            raise VobizError("Vobiz balance could not be verified") from None
        return balance

    def place_call(self, ctx, *, call_id: str, to_phone: str) -> str:
        s = ctx.settings
        if not s.vobiz_live_enabled or not number_allowed(s.vobiz_dial_allowlist, to_phone):
            raise VobizError("The callback number is not eligible")
        base = s.public_api_url.rstrip("/") + PREFIX
        query = urlencode({"call_id": call_id, "k": s.vobiz_webhook_token, "sig": digest(ctx, "callback", call_id)})
        result = self._request(ctx, "POST", "Call/", json={
            "from": s.vobiz_number, "to": to_phone, "ring_timeout": 30, "time_limit": call_limit(ctx),
            "answer_url": f"{base}/answer?{query}", "answer_method": "POST",
            "hangup_url": f"{base}/hangup?{query}", "hangup_method": "POST",
        })
        ref = result.get("request_uuid")
        if isinstance(ref, list):
            ref = ref[0] if ref else None
        if not isinstance(ref, str) or not REFERENCE.fullmatch(ref):
            raise VobizError("Vobiz did not return a call reference")
        return ref

    def hangup(self, ctx, provider_call_id: str) -> None:
        if REFERENCE.fullmatch(provider_call_id):
            self._request(ctx, "DELETE", f"Call/{provider_call_id}/")

    def speak_text(self, ctx, provider_call_id: str, text: str, lang: str) -> None:
        # The bridge measures playback and gates DTMF against it. REST speech does not provide that boundary.
        raise VobizError("Carrier audio unavailable")

    def answer_xml(self, ctx, *, call_id: str | None, inbound: bool, call_ref: str | None = None) -> str:
        ident = call_id or call_ref
        if not ident or not REFERENCE.fullmatch(ident):
            raise ValueError("Missing call reference")
        base = ctx.settings.public_api_url.rstrip("/").replace("https://", "wss://", 1)
        if base.startswith("http://"):
            base = "ws://" + base[len("http://"):]
        proof = digest(ctx, "stream", ident)
        url = escape(f"{base}{PREFIX}/stream/{ident}?sig={proof}")
        return (f'<Response><Stream bidirectional="true" keepCallAlive="true" '
                f'contentType="audio/x-mulaw;rate=8000" streamTimeout="{call_limit(ctx)}">'
                f'{url}</Stream><Hangup/></Response>')

    def webhook_ok(self, ctx, *, call_id: str | None, token: str | None) -> bool:
        secret = ctx.settings.vobiz_webhook_token
        return bool(secret and token and len(token) <= 128 and hmac.compare_digest(secret.encode(), token.encode()))

    def parse_frame(self, raw: str) -> StreamEvent | None:
        try:
            message = json.loads(raw)
        except ValueError:
            return None
        if not isinstance(message, dict):
            return None
        event = message.get("event")
        if event == "stop":
            return StreamEvent("closed")
        body = message.get(event) if isinstance(event, str) else None
        if not isinstance(body, dict):
            return None
        if event == "start":
            media = body.get("mediaFormat")
            stream_id = body.get("streamId") or message.get("streamId")
            ref = body.get("callId")
            if not isinstance(ref, str) or not isinstance(stream_id, str) or not stream_id:
                return None
            rate = media.get("sampleRate") if isinstance(media, dict) else None
            encoding = media.get("encoding") if isinstance(media, dict) else None
            if rate not in (None, 8000, "8000") or encoding not in (None, "audio/x-mulaw", "PCMU"):
                return StreamEvent("closed")
            return StreamEvent("start", call_ref=ref, stream_id=stream_id, sample_rate=8000)
        if event == "dtmf":
            digit = body.get("digit")
            if isinstance(digit, str) and len(digit) == 1 and digit in DIGITS:
                sequence = message.get("sequenceNumber")
                return StreamEvent("dtmf", digit=digit, stream_id=message.get("streamId"),
                                   sequence=sequence if isinstance(sequence, int) else None)
        if event == "media":
            payload = body.get("payload")
            if (isinstance(payload, str) and len(payload) <= 16384 and len(payload) % 4 == 0
                    and re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", payload)):
                return StreamEvent("media", audio_b64=payload)
        return None

    def play_frame(self, ulaw: bytes, *, stream_id: str | None) -> str:
        return json.dumps({"event": "playAudio", "streamId": stream_id, "media": {
            "contentType": "audio/x-mulaw", "sampleRate": 8000, "payload": base64.b64encode(ulaw).decode()}})

    def clear_frame(self, *, stream_id: str | None) -> str | None:
        return json.dumps({"event": "clearAudio", "streamId": stream_id}) if stream_id else None
