"""Workspace PIN gate for an outbound practice call."""

from __future__ import annotations

import hmac
from time import monotonic

from app.agent.calls import start_inbound
from app.helpline.ports import HandOff, Hangup, Say
from app.telephony.vobiz_state import workspace_pin


class CarrierGate:
    wants_speech = False

    def __init__(self, ctx, row: dict):
        self.ctx = ctx
        self.shop = row["shop"]
        self.worker = row["worker"]
        self.lang = row["language"]
        self.buffer = ""
        self.listening = False
        self.last = monotonic()
        self.tries = 3
        self.state = "enter_pin"

    @property
    def accepts_digit(self):
        return self.listening

    def on_start(self):
        return [Say("enter_pin")]

    def prompt_done(self):
        self.listening = True
        self.last = monotonic()

    def on_digit(self, digit: str):
        if not self.listening:
            return []
        self.last = monotonic()
        if digit == "*":
            self.buffer = ""
        elif digit != "#":
            if len(self.buffer) < 5:
                self.buffer += digit
        else:
            pin, self.buffer, self.listening = self.buffer, "", False
            if hmac.compare_digest(pin, workspace_pin(self.ctx, self.shop)):
                call = start_inbound(self.ctx, from_phone="", transport="vobiz", karigar_id=self.worker,
                                     practice_shop=self.shop, voice_language=self.lang)
                return [HandOff(call["call_id"])] if call["call_id"] else [Hangup("workspace_unavailable")]
            self.tries -= 1
            if not self.tries:
                return [Say("goodbye"), Hangup("practice_pin")]
            return [Say(f"wrong_pin_{self.tries}"), Say("enter_pin")]
        return []

    def on_idle(self):
        if monotonic() - self.last >= 20:
            return [Say("goodbye"), Hangup("practice_pin_idle")]
        return []

    def on_hangup(self):
        self.buffer = ""
