"""Workspace PIN gate for an outbound practice call."""

from __future__ import annotations

import hmac
from time import monotonic

from app.agent.calls import hang_up, start_inbound
from app.helpline.language import LANGS, LanguagePicker
from app.helpline.ports import HandOff, Hangup, Say
from app.telephony.vobiz_state import link_agent_call, set_phase, workspace_pin

# Each option in its own language, like the karigar helpline: "For English press 1. हिंदी के लिए 2 दबाएँ. …"
MENU = [Say("menu_option", lang=lang) for lang in LANGS]


class CarrierGate:
    """Language menu (key 1-4 or the spoken name; 8 s, once more, then English), then the workspace PIN."""

    def __init__(self, ctx, ident: str, row: dict):
        self.ctx = ctx
        self.ident = ident
        self.shop = row["shop"]
        self.worker = row["worker"]
        self.lang = "en"
        self.picker = LanguagePicker(ctx.clock.now, default="en")
        self.buffer = ""
        self.listening = False
        self.last = monotonic()
        self.tries = 3
        self.state = "language"

    @property
    def wants_speech(self):
        return self.state == "language"

    @property
    def accepts_digit(self):
        return self.listening

    def on_start(self):
        set_phase(self.ctx, self.ident, "language")
        self.picker.start()
        return [Say("menu_greet", lang="en"), *MENU]

    def _chosen(self):
        self.lang, self.state, self.listening = self.picker.chosen or "en", "enter_pin", False
        set_phase(self.ctx, self.ident, "pin", self.lang)
        return [Say("lang_chosen", lang=self.lang), Say("enter_pin", lang=self.lang)]

    def on_speech(self, text: str):
        if self.state == "language" and self.picker.on_speech(text):
            return self._chosen()
        return []

    def prompt_done(self):
        self.listening = True
        self.last = monotonic()
        if self.state == "language":
            self.picker.prompt_done()

    def on_digit(self, digit: str):
        if not self.listening:
            return []
        if self.state == "language":
            return self._chosen() if self.picker.on_digit(digit) else []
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
        if self.state == "language":
            again = self.picker.on_idle()
            return self._chosen() if self.picker.chosen else (list(MENU) if again else [])
        if monotonic() - self.last >= 20:
            return [Say("goodbye"), Hangup("practice_pin_idle")]
        return []

    def on_hangup(self):
        self.buffer = ""
