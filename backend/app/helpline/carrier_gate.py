"""Workspace PIN gate for an outbound practice call."""

from __future__ import annotations

import hmac
from time import monotonic

from app.agent.calls import hang_up, start_inbound
from app.helpline.ports import HandOff, Hangup, Say
from app.telephony.vobiz_state import link_agent_call, workspace_pin


class CarrierGate:
    wants_speech = False

    def __init__(self, ctx, ident: str, row: dict):
        self.ctx = ctx
        self.ident = ident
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
                call_id = call["call_id"]
                if call_id and link_agent_call(self.ctx, self.ident, call_id):
                    return [HandOff(call_id)]
                if call_id:
                    hang_up(self.ctx, call_id)
                return [Hangup("workspace_unavailable")]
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
