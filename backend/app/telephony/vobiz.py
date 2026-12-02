"""Vobiz (api.vobiz.ai): REST calls, answer XML and the Stream WebSocket protocol.

Facts and doc pages are in PLAN.md section 0.1. Vobiz signs nothing, so webhooks carry a secret
?k= token (VOBIZ_WEBHOOK_TOKEN) and each stream URL a per-call HMAC. Neither the token nor any URL
with a query string is ever logged or put in an exception message.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import re
from typing import TYPE_CHECKING
from xml.sax.saxutils import escape

import httpx
from sqlalchemy import delete, insert, select

from app.db import app_settings, write_begin
from app.telephony.base import StreamEvent

if TYPE_CHECKING:
    from app.context import AppContext

API = "https://api.vobiz.ai/api/v1/Account"
DIGITS = set("0123456789*#ABCD")
LANGS = {"hi": "hi-IN", "en": "en-IN"}


log = logging.getLogger(__name__)


def dial_allowed(settings, phone: str | None) -> bool:
    """Only numbers on VOBIZ_DIAL_ALLOWLIST (comma separated) may be rung: an empty list rings nobody."""
    want = re.sub(r"\D", "", phone or "")
    return bool(want) and want in {re.sub(r"\D", "", p) for p in (settings.vobiz_dial_allowlist or "").split(",")
                                    if re.sub(r"\D", "", p)}


def refuse_dial(settings, phone: str | None) -> None:
    """Log (last four digits only) and raise when a number is not on the allowlist."""
    if not dial_allowed(settings, phone):
        log.warning("vobiz call refused: number ending %s is not on VOBIZ_DIAL_ALLOWLIST", (phone or "")[-4:] or "none")
        raise DialRefused("this number is not on the dial allowlist")


class VobizError(RuntimeError):
    """A failed Vobiz request; the text never contains a URL, header or token."""


class DialRefused(VobizError):
    """The number is not on VOBIZ_DIAL_ALLOWLIST: nothing was dialled and nothing was counted against the cap."""


def callback_signature_ok(ctx: AppContext, path: str, headers) -> bool:
    """Vobiz signs the callback URL (query string stripped) with the account auth token and a nonce:
    v3 = base64(HMAC-SHA256(auth_token, base + "." + nonce)), v2 = the same with base + nonce.
    A callback without a valid signature is refused. Neither the signature nor the token is ever logged."""
    token = ctx.settings.vobiz_auth_token
    if not token:
        return False
    h = {k.lower(): v for k, v in headers.items()}
    base = ctx.settings.public_api_url.rstrip("/") + path
    for version, joiner in (("v3", "."), ("v2", "")):
        sig = h.get(f"x-vobiz-signature-{version}") or h.get(f"x-vobiz-signature-ma-{version}")
        if not sig:
            continue
        nonce = h.get(f"x-vobiz-signature-{version}-nonce")
        if not nonce:
            return False
        want = base64.b64encode(hmac.new(token.encode(), f"{base}{joiner}{nonce}".encode(),
                                         hashlib.sha256).digest()).decode()
        return hmac.compare_digest(want, sig)  # a bad v3 signature is not retried as v2
    return False


def reserve_call(ctx: AppContext, ident: str) -> None:
    """Count one call against VOBIZ_CALL_CAP before it connects. The same id counts once (webhook retries are free)."""
    cap = ctx.settings.vobiz_call_cap
    if cap is None:
        return
    with write_begin(ctx.engine) as conn:  # one writer at a time
        row = conn.execute(select(app_settings.c.value).where(app_settings.c.key == "vobiz_calls")).first()
        seen = list(row.value) if row else []
        if ident in seen:
            return
        if len(seen) >= cap:
            raise VobizError("the Vobiz call cap has been reached")
        conn.execute(delete(app_settings).where(app_settings.c.key == "vobiz_calls"))
        conn.execute(insert(app_settings).values(key="vobiz_calls", value=[*seen, ident]))


def record_hangup(ctx: AppContext, form: dict) -> None:
    """Keep what Vobiz says about a finished call (duration and billed seconds) so spend can be checked."""
    uuid = str(form.get("CallUUID") or "")
    if not uuid:
        return
    keep = {k: str(form[k])[:40] for k in ("Duration", "BillDuration", "HangupCause", "CallStatus", "Direction")
            if k in form}
    key = f"vobiz_call:{uuid}"
    with write_begin(ctx.engine) as conn:
        conn.execute(delete(app_settings).where(app_settings.c.key == key))
        conn.execute(insert(app_settings).values(key=key, value=keep))


def ref_sig(ctx: AppContext, kind: str, ident: str) -> str:
    return hmac.new(ctx.settings.secret_key.encode(), f"vobiz:{kind}:{ident}".encode(),
                    hashlib.sha256).hexdigest()[:32]


def make_ref(ctx: AppContext, kind: str, ident: str) -> str:
    """kind "o" = outbound (ident = our call id), "i" = inbound (ident = Vobiz CallUUID)."""
    return f"{kind}.{ident}.{ref_sig(ctx, kind, ident)}"


def parse_ref(ctx: AppContext, ref: str) -> tuple[str, str] | None:
    parts = ref.split(".")
    if len(parts) != 3 or parts[0] not in ("o", "i") or not parts[1]:
        return None
    return (parts[0], parts[1]) if hmac.compare_digest(ref_sig(ctx, parts[0], parts[1]), parts[2]) else None


class VobizProvider:
    name = "vobiz"
    chunk = 480  # 60 ms of 8 kHz mu-law; Vobiz recommends 20-60 ms frames

    def __init__(self, http: httpx.Client | None = None):
        self.http = http

    def _call(self, ctx: AppContext, method: str, path: str, ok: tuple[int, ...], **kw) -> dict:
        s = ctx.settings
        try:
            r = (self.http or httpx).request(
                method, f"{API}/{s.vobiz_auth_id}/Call/{path}", timeout=10, **kw,
                headers={"X-Auth-ID": s.vobiz_auth_id or "", "X-Auth-Token": s.vobiz_auth_token or ""})
        except httpx.HTTPError as exc:
            raise VobizError(f"vobiz network error ({exc.__class__.__name__})") from None
        if r.status_code not in ok:
            raise VobizError(f"vobiz refused the request (status {r.status_code})")
        try:
            return r.json() if r.content else {}
        except ValueError:
            return {}

    # REST side
    def place_call(self, ctx, *, call_id: str, to_phone: str) -> str | None:
        s = ctx.settings
        refuse_dial(s, to_phone)  # before anything is counted or sent
        base = s.public_api_url.rstrip("/")
        q = f"call_id={call_id}&k={s.vobiz_webhook_token}"
        reserve_call(ctx, call_id)
        limit = {"time_limit": s.call_max_seconds} if s.call_max_seconds else {}  # Vobiz hangs up after this long
        data = self._call(ctx, "POST", "", (200, 201, 202), json={**limit,
            "from": s.vobiz_number, "to": to_phone,
            "answer_url": f"{base}/api/telephony/vobiz/answer?{q}", "answer_method": "POST",
            "hangup_url": f"{base}/api/telephony/vobiz/hangup?{q}", "hangup_method": "POST",
            "ring_timeout": 45})
        return data.get("request_uuid")

    def hangup(self, ctx, provider_call_id: str) -> None:
        self._call(ctx, "DELETE", f"{provider_call_id}/", (200, 204))

    def speak_text(self, ctx, provider_call_id: str, text: str, lang: str) -> None:
        self._call(ctx, "POST", f"{provider_call_id}/Speak/", (200, 201, 202),
                   json={"text": text, "language": LANGS.get(lang, "hi-IN")})

    # webhook side
    def answer_xml(self, ctx, *, call_id: str | None, inbound: bool, call_ref: str | None = None) -> str:
        ident = call_ref if inbound else call_id
        if not ident:
            raise ValueError("a call id is needed")
        base = ctx.settings.public_api_url.rstrip("/").replace("https://", "wss://").replace("http://", "ws://")
        url = f"{base}/api/telephony/vobiz/stream/{make_ref(ctx, 'i' if inbound else 'o', ident)}"
        return ('<?xml version="1.0" encoding="UTF-8"?><Response>'
                '<Stream bidirectional="true" keepCallAlive="true" contentType="audio/x-mulaw;rate=8000">'
                f"{escape(url)}</Stream></Response>")

    @staticmethod
    def hangup_xml() -> str:
        # Without keepCallAlive the call ends when the XML ends (vobiz.ai/docs/xml/stream/initiate).
        return '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'

    def webhook_ok(self, ctx, *, call_id: str | None, token: str | None) -> bool:
        want = ctx.settings.vobiz_webhook_token
        return bool(want and token) and hmac.compare_digest(want.encode(), token.encode())

    # WebSocket side (no inbound "stop": the socket closing ends the call, the bridge maps that)
    def parse_frame(self, raw: str) -> StreamEvent | None:
        try:
            msg = json.loads(raw)
        except ValueError:
            return None
        if not isinstance(msg, dict):
            return None
        ev = msg.get("event")
        body = msg.get(ev) if isinstance(ev, str) else None
        if not isinstance(body, dict):
            return None
        if ev == "start":
            rate = (body.get("mediaFormat") or {}).get("sampleRate") if isinstance(body.get("mediaFormat"), dict) \
                else None
            return StreamEvent("start", call_ref=body.get("callId"), stream_id=body.get("streamId"),
                               sample_rate=rate if isinstance(rate, int) else None)
        if ev == "media":
            return StreamEvent("media", audio_b64=body.get("payload") or "")
        if ev == "dtmf" and isinstance(body.get("digit"), str) and body["digit"] in DIGITS:
            return StreamEvent("dtmf", digit=body["digit"])
        return None

    def play_frame(self, ulaw: bytes, *, stream_id: str | None) -> str:
        return json.dumps({"event": "playAudio", "streamId": stream_id, "media": {
            "contentType": "audio/x-mulaw", "sampleRate": 8000, "payload": base64.b64encode(ulaw).decode()}})

    def clear_frame(self, *, stream_id: str | None) -> str | None:
        return json.dumps({"event": "clearAudio", "streamId": stream_id})
