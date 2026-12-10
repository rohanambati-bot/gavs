from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.helpline.machine import ENTRY_LENGTH, HelplineSession
from app.helpline.ports import DuesInfo, HandOff, Hangup, JobInfo, KarigarInfo, Say

PIN, CODE = "4827", "193746"


class Clock:
    def __init__(self):
        self.t = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)

    def __call__(self):
        return self.t

    def tick(self, s: float):
        self.t += timedelta(seconds=s)


class FakeBackend:
    def __init__(self, *, karigar=KarigarInfo("k1", "hi", "Ramesh", language_chosen=True), state="set"):
        self.karigar, self.state = karigar, state
        self.wrong_left = 3  # the real backend counts across calls; here the 3rd wrong try locks
        self.jobs = [JobInfo(7, "ring", "12.5", "2026-12-05", 11), JobInfo(8, "chain", "30", "2026-12-09", 12)]
        self.dues_ = DuesInfo(150000, [(7, 100000), (8, 50000)])
        self.calls: list[tuple] = []
        self.result = "done"
        self.pickable_ = {"ready": list(self.jobs), "parchi": list(self.jobs)}

    def find_karigar(self, phone):
        return self.karigar

    def request_callback(self, k, call_ref):
        self.calls.append(("callback",))

    def ask_shop_to_call(self, k):
        self.calls.append(("keypad_callback", k))

    def set_language(self, k, lang):
        self.calls.append(("set_language", lang))
        self.saved_language = lang

    def names(self, k, lang):
        return f"Ramesh-{lang}", f"Shop-{lang}"

    def pin_state(self, k):
        return self.state

    def pin_tries_left(self, k):
        return self.wrong_left

    def redeem_setup_code(self, k, code, call_ref):
        self.calls.append(("redeem",))
        if code == CODE:
            return "ok"
        self.wrong_left -= 1
        return "locked" if self.wrong_left == 0 else "wrong"

    def set_pin(self, k, pin, call_ref):
        self.calls.append(("set_pin",))
        self.pin = pin

    def check_pin(self, k, pin, call_ref):
        self.calls.append(("check_pin",))
        if pin == PIN:
            return "ok"
        self.wrong_left -= 1
        return "locked" if self.wrong_left == 0 else "wrong"

    def record_signin(self, k, call_ref, first_time):
        self.calls.append(("signin", first_time))

    def open_jobs(self, k):
        return self.jobs

    def dues(self, k):
        return self.dues_

    def pickable(self, k, kind):
        return self.pickable_[kind]

    def mark_ready(self, k, job_no, version_seq, call_ref):
        self.calls.append(("mark_ready", job_no, version_seq))
        return self.result

    def confirm_parchi(self, k, job_no, version_seq, call_ref):
        self.calls.append(("confirm", job_no, version_seq))
        return self.result

    def start_ai_call(self, k, phone):
        self.calls.append(("ai",))
        return "call_x"

    def writes(self):
        return [c for c in self.calls if c[0] in ("set_pin", "signin", "mark_ready", "confirm", "ai")]


class Driver:
    def __init__(self, backend=None, *, identity=True, **kw):
        """identity=True answers "yes, that is me" so tests start at the PIN (or the setup code)."""
        self.b = backend or FakeBackend(**kw)
        self.clock = Clock()
        self.s = HelplineSession(self.b, from_phone="+910000000000", call_ref="c1", now=self.clock)
        self.out: list = []
        self.out += self.s.on_start()
        if identity and self.s.state == "identity":
            self.out = list(self.s.on_digit("1"))

    def press(self, digits: str):
        """Digits typed on the keypad. A PIN or setup code is ended with # (what the prompt asks for)."""
        got = []
        ending = self.s.state in ENTRY_LENGTH and digits.isdigit()
        for d in digits + ("#" if ending else ""):
            got += self.s.on_digit(d)
        self.out += got
        return got

    def keys(self, outs=None):
        return [o.key if isinstance(o, Say) else type(o).__name__ for o in (self.out if outs is None else outs)]


@pytest.fixture
def drive():
    return Driver


@pytest.fixture
def menu_driver():
    d = Driver()
    d.press(PIN)
    d.out.clear()
    return d


__all__ = ["CODE", "PIN", "Driver", "FakeBackend", "HandOff", "Hangup", "Say"]
