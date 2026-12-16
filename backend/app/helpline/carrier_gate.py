"""The carrier's one-time workspace code gate, before the standard helpline PIN."""

from __future__ import annotations

from time import monotonic

from app.helpline.ports import Hangup, Say
from app.helpline.service import make_carrier_session
from app.telephony import vobiz_state as store


class CarrierGate:
    # Carrier language selection is keypad-only. Speech starts only after the verified handoff.
    wants_speech = False

    def __init__(self, ctx, ident: str, provider_ref: str, row: dict):
        self.ctx, self.ident, self.provider_ref = ctx, ident, provider_ref
        self.row = row
        self.inner = None
        self.buffer = ""
        self.listening = False
        self.pause_until = 0.0
        self.last = monotonic()
        self.state = "workspace_code"

    @property
    def lang(self):
        return self.inner.lang if self.inner else "en"

    @property
    def notes(self):
        return self.inner.notes if self.inner else []

    @property
    def accepts_digit(self):
        if self.inner:
            return self.listening
        return self.state == "workspace_code" and self.listening

    def _arm(self):
        self.state = "workspace_pause"
        self.pause_until = monotonic() + 1.5
        store.announce(self.ctx, self.row["shop"], "connected")

    def on_start(self):
        if self.row["direction"] == "outbound":
            self._arm()
            return [Say("carrier_callback")]
        return [Say("carrier_code")]

    def prompt_done(self):
        if self.inner:
            self.inner.prompt_done()
            self.listening = True
        else:
            self.listening = True
            self.last = monotonic()

    def on_digit(self, digit: str):
        if self.inner:
            return self.inner.on_digit(digit)
        if self.state != "workspace_code" or not self.listening:
            return []
        self.last = monotonic()
        if digit == "*":
            self.buffer = ""
        elif digit != "#":
            if len(self.buffer) < 5:
                self.buffer += digit
        else:
            bound, tries = store.redeem(self.ctx, self.ident, self.buffer)
            self.buffer, self.listening = "", False
            if bound:
                self.row = bound
                self._arm()
                return [Say("carrier_code_accepted")]
            if tries == 0:
                return [Say("carrier_code_denied"), Hangup("workspace_code")]
            return [Say(f"wrong_code_{tries}"), Say("carrier_code")]
        return []

    def on_idle(self):
        if self.inner:
            return self.inner.on_idle()
        if self.state == "workspace_pause" and monotonic() >= self.pause_until:
            self.listening = False
            self.inner = make_carrier_session(self.ctx, self.row["shop"], self.row["worker"], self.provider_ref)
            return self.inner.on_start()
        if self.state == "workspace_code" and monotonic() - self.last >= 20:
            return [Say("goodbye"), Hangup("workspace_code_idle")]
        return []

    def on_hangup(self):
        self.buffer = ""
        if self.inner:
            self.inner.on_hangup()
