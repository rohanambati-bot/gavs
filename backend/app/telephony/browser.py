"""The browser phone's keypad helpline: the Vobiz frame shapes over our own WebSocket, so the very same
Bridge, HelplineSession and prompt audio run. Frames to the page also carry a caption (the prompt's text),
and when there is no audio the page speaks that text itself."""

from __future__ import annotations

import json

from app.telephony.base import NotSupported
from app.telephony.vobiz import VobizProvider


class BrowserProvider(VobizProvider):
    name = "browser"
    chunk = None  # the page decodes a whole clip at once

    def hangup(self, ctx, provider_call_id: str) -> None:
        return None  # the route returns and the socket closes, which ends the call on the page

    def speak_text(self, ctx, provider_call_id: str, text: str, lang: str) -> None:
        raise NotSupported("the page speaks captions itself")

    def caption_frame(self, key: str, text: str, audio: bool) -> str:
        return json.dumps({"event": "caption", "key": key, "text": text, "audio": audio})
