"""The keypad helpline state machine (PLAN section 2.2). Pure logic: I/O only through the backend,
time only through `now`. Digits live in `_buf`/`_pin1` and go nowhere except to the backend calls
that check them: never into a log line, a Say.vars, or any stored value."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Literal

from app.helpline.language import LanguagePicker
from app.helpline.ports import HandOff, Hangup, HelplineBackend, JobInfo, KarigarInfo, Out, Say, Verified
from app.helpline.prompts import norm_lang

IDLE_SECONDS = 10
MAX_REPROMPTS = 2
MAX_INVALID = 3
MAX_MISMATCH = 3
MAX_PIN_TRIES = 3
JOB_DIGITS = 4


class HelplineSession:
    mode: Literal["keypad", "ai"]

    def __init__(self, backend: HelplineBackend, *, from_phone: str, call_ref: str, now: Callable[[], datetime],
                 outbound: bool = False, karigar: KarigarInfo | None = None):
        """outbound=True: we called him. Same language menu, identity and PIN (same attempt counter and lockout),
        but a right PIN ends in `Verified` (the agent then speaks the job details) instead of the menu, and a
        karigar with no PIN yet gets "the shop will help you", a callback request for the owner, and a hang-up."""
        self.b, self.phone, self.call_ref, self.now = backend, from_phone, call_ref, now
        self.outbound, self._given = outbound, karigar
        self.mode = "keypad"
        self.lang = "hi"  # the bridge renders each Say with this
        self.k: KarigarInfo | None = None
        self.state = "new"
        self._buf = ""
        self._pin1 = ""
        self._first_time = False
        self._wrong = self._mismatch = self._invalid = self._reprompts = 0
        self._kind: Literal["ready", "parchi"] = "ready"
        self._job: JobInfo | None = None
        self._last = now()
        self.picker: LanguagePicker | None = None  # alive while the language menu is open
        self._name_cache: dict[str, tuple[str, str]] = {}

    # ------------------------------------------------------------------ entry points

    def on_start(self) -> list[Out]:
        self.k = self._given or self.b.find_karigar(self.phone)
        if self.k is None:
            return self._end("unknown_caller", "unknown_caller")
        self.lang = norm_lang(self.k.language)
        if self.b.pin_state(self.k.id) == "locked":
            return self._end("locked", "locked")
        self._last = self.now()
        if self.k.language_chosen:  # he picked a language before: no menu, just a hint that 9 changes it
            self.state = "identity"
            return [self._greeting(self.lang), Say("lang_hint"), self._prompt()]
        # first greeting is in the shop's default language, then the four language options
        self.picker = LanguagePicker(self.now, default=self.lang)
        self.state = "lang"
        return self.picker.start(self._greeting(norm_lang(self.k.shop_language)))

    @property
    def wants_speech(self) -> bool:
        """True only while the language menu is open: then a spoken language name is listened for."""
        return self.state == "lang"

    def on_speech(self, text: str) -> list[Out]:
        if self.state != "lang" or self.picker is None:
            return []
        return self._picked(self.picker.on_speech(text))

    def on_digit(self, digit: str) -> list[Out]:
        if self.mode == "ai" or self.state in ("new", "closed") or self.k is None:
            return []
        self._last, self._reprompts = self.now(), 0
        handler = getattr(self, f"_in_{self.state}")
        return handler(digit)

    def prompt_done(self) -> None:
        """The bridge says the last prompt has finished playing: the silence timer starts now."""
        if self.state == "lang" and self.picker:
            self.picker.prompt_done()
        elif self.mode != "ai" and self.state not in ("new", "closed"):
            self._last = self.now()

    def on_idle(self) -> list[Out]:
        if self.mode == "ai" or self.state in ("new", "closed"):
            return []
        if self.state == "lang" and self.picker:  # 8 s, repeat once, then his saved language
            outs = self.picker.on_idle()
            return [*outs] if outs else self._picked(self.picker.chosen is not None)
        if (self.now() - self._last).total_seconds() < IDLE_SECONDS:
            return []
        self._last = self.now()
        if self._reprompts >= MAX_REPROMPTS:
            return self._end("goodbye", "idle")
        self._reprompts += 1
        return [self._prompt()]

    def on_hangup(self) -> None:
        self._clear()
        self.state = "closed"

    # ------------------------------------------------------------------ helpers

    def _clear(self) -> None:
        self._buf = self._pin1 = ""

    def _end(self, key: str, reason: str) -> list[Out]:
        self._clear()
        self.state = "closed"
        return [Say(key), Hangup(reason)]

    def _prompt(self) -> Say:
        """What to say again when the caller is idle or sent '*'."""
        if self.state == "readback":
            assert self._job is not None
            return Say(f"readback_{self._kind}", self._job_vars(self._job))
        if self.state == "identity":
            return Say("confirm_identity", {"name": self._names(self.lang)[0]})
        return Say({"setup_code": "setup_code", "new_pin": "new_pin", "repeat_pin": "repeat_pin",
                    "enter_pin": "enter_pin", "menu": "menu",
                    "pick": f"pick_{self._kind}"}[self.state])

    def _names(self, lang: str) -> tuple[str, str]:
        """(his name, the shop's name) written in `lang`'s script, so the voice reads them properly."""
        if lang not in self._name_cache:
            self._name_cache[lang] = self.b.names(self.k.id, lang)
        return self._name_cache[lang]

    def _greeting(self, lang: str) -> Say:
        return Say("lang_greet", {"shop": self._names(lang)[1]}, lang=lang)

    def _picked(self, done: bool) -> list[Out]:
        """A language was chosen (or the menu timed out): speak in it and confirm who is on the line."""
        if not done or self.picker is None or self.picker.chosen is None:
            return []
        lang, timed_out = self.picker.chosen, self.picker.timed_out
        self.picker = None
        if not timed_out:
            self.b.set_language(self.k.id, lang)  # saved: the menu is skipped next time
        self.lang, self.state = lang, "identity"
        self._last, self._reprompts = self.now(), 0
        return [self._prompt()]

    @staticmethod
    def _job_vars(j: JobInfo) -> dict:
        return {"job_no": j.job_no, "item": j.item, "weight": j.weight, "due": j.due_date}

    def _to_menu(self, *first: Say) -> list[Out]:
        self.state = "menu"
        self._clear()
        return [*first, Say("menu")]

    def _collect(self, digit: str, length: int) -> str | None:
        """Fixed-length entry: '*' clears, non-digits are ignored, returns the entry when full."""
        if digit == "*":
            self._buf = ""
        elif digit.isdigit():
            self._buf += digit
            if len(self._buf) == length:
                done, self._buf = self._buf, ""
                return done
        return None

    def _locked_out(self) -> list[Out]:
        return self._end("locked", "locked")

    # ------------------------------------------------------------------ language, then who is on the line

    def _in_lang(self, digit: str) -> list[Out]:
        return self._picked(self.picker.on_digit(digit)) if self.picker else []

    def _in_identity(self, digit: str) -> list[Out]:
        if digit == "2":
            return self._end("wrong_person", "wrong_person")
        if digit == "9":  # change language, even in the middle of the call (before the PIN)
            self.picker = LanguagePicker(self.now, default=self.lang)
            self.state = "lang"
            return self.picker.reopen()
        if digit != "1":
            return []
        if self.b.pin_state(self.k.id) == "locked":
            return self._locked_out()
        if self.b.pin_state(self.k.id) == "unset":
            if self.outbound:  # he cannot be verified: nothing is said about his jobs
                self.b.request_callback(self.k.id, self.call_ref)
                return self._end("pin_not_set", "pin_not_set")
            self._first_time, self.state = True, "setup_code"
        else:
            self.state = "enter_pin"
        return [self._prompt()]

    # ------------------------------------------------------------------ sign-in and setup

    def _in_setup_code(self, digit: str) -> list[Out]:
        code = self._collect(digit, 6)
        if code is None:
            return []
        res = self.b.redeem_setup_code(self.k.id, code, self.call_ref)
        if res == "locked":
            return self._locked_out()
        if res == "wrong":
            return [Say("wrong_code"), self._prompt()]
        self.state = "new_pin"
        return [Say("new_pin")]

    def _in_new_pin(self, digit: str) -> list[Out]:
        pin = self._collect(digit, 4)
        if pin is None:
            return []
        self._pin1, self.state = pin, "repeat_pin"
        return [Say("repeat_pin")]

    def _in_repeat_pin(self, digit: str) -> list[Out]:
        pin = self._collect(digit, 4)
        if pin is None:
            return []
        if pin != self._pin1:
            self._pin1 = ""
            self._mismatch += 1
            if self._mismatch >= MAX_MISMATCH:
                return self._end("goodbye", "pin_mismatch")
            self.state = "new_pin"
            return [Say("pin_mismatch"), Say("new_pin")]
        self.b.set_pin(self.k.id, pin, self.call_ref)
        self.b.record_signin(self.k.id, self.call_ref, True)
        return self._to_menu(Say("pin_saved"))

    def _in_enter_pin(self, digit: str) -> list[Out]:
        pin = self._collect(digit, 4)
        if pin is None:
            return []
        res = self.b.check_pin(self.k.id, pin, self.call_ref)
        if res == "locked":
            return self._locked_out()
        if res == "wrong":
            self._wrong += 1
            return [Say("wrong_pin", {"left": max(MAX_PIN_TRIES - self._wrong, 1)}), self._prompt()]
        self.b.record_signin(self.k.id, self.call_ref, False)
        if self.outbound:
            self.mode, self.state = "ai", "ai"
            return [Verified()]
        return self._to_menu(Say("welcome", {"name": self._names(self.lang)[0]}))

    # ------------------------------------------------------------------ menu

    def _invalid_key(self, key: str = "invalid") -> list[Out]:
        self._invalid += 1
        if self._invalid >= MAX_INVALID:
            return self._end("goodbye", "too_many_invalid")
        return self._to_menu(Say(key))

    def _in_menu(self, digit: str) -> list[Out]:
        k = self.k
        if digit == "1":
            jobs = self.b.open_jobs(k.id)
            if not jobs:
                return self._valid(Say("jobs_none"))
            return self._valid(Say("jobs_count", {"count": len(jobs)}),
                               *(Say("job_line", self._job_vars(j)) for j in jobs))
        if digit == "2":
            d = self.b.dues(k.id)
            if d.total_paise <= 0 and not d.lines:
                return self._valid(Say("dues_none"))
            return self._valid(Say("dues_total", {"total_paise": d.total_paise}),
                               *(Say("dues_job", {"job_no": n, "owed_paise": p}) for n, p in d.lines))
        if digit in ("3", "4"):
            self._kind = "ready" if digit == "3" else "parchi"
            if not self.b.pickable(k.id, self._kind):
                return self._valid(Say(f"none_{self._kind}"))
            self._invalid = 0
            self.state = "pick"
            return [self._prompt()]
        if digit == "9":
            call_id = self.b.start_ai_call(k.id, self.phone)
            self.mode, self.state = "ai", "ai"
            self._clear()
            return [HandOff(call_id)]
        if digit == "0":
            return self._valid()
        return self._invalid_key()

    def _valid(self, *says: Say) -> list[Out]:
        self._invalid = 0
        return self._to_menu(*says)

    # ------------------------------------------------------------------ pick a job, read back, confirm

    def _in_pick(self, digit: str) -> list[Out]:
        if digit == "*":
            self._buf = ""
            return [self._prompt()]
        if digit.isdigit():
            if len(self._buf) < JOB_DIGITS:
                self._buf += digit
            return []
        if digit != "#":
            return []
        job_no, self._buf = (int(self._buf) if self._buf else None), ""
        job = next((j for j in self.b.pickable(self.k.id, self._kind) if j.job_no == job_no), None)
        if job is None:
            return self._invalid_key("job_not_found")
        self._job, self.state = job, "readback"
        return [self._prompt()]

    def _in_readback(self, digit: str) -> list[Out]:
        job = self._job
        assert job is not None
        if digit == "2":
            return self._valid(Say("cancelled"))
        if digit != "1":
            return [self._prompt()]
        act = self.b.mark_ready if self._kind == "ready" else self.b.confirm_parchi
        res = act(self.k.id, job.job_no, job.version_seq, self.call_ref)
        if res == "stale":
            fresh = next((j for j in self.b.pickable(self.k.id, self._kind) if j.job_no == job.job_no), None)
            if fresh is None:
                return self._valid(Say("changed"), Say("not_eligible"))
            self._job = fresh
            return [Say("changed"), self._prompt()]
        key = {"done": f"done_{self._kind}", "already": "already_done"}.get(res, "not_eligible")
        return self._valid(Say(key, {"job_no": job.job_no}))
