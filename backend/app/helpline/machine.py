"""The keypad helpline state machine (PLAN section 2.2). Pure logic: I/O only through the backend,
time only through `now`. Digits live in `_buf`/`_pin1` and go nowhere except to the backend calls
that check them: never into a log line, a Say.vars, or any stored value."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Literal

from app.helpline.language import LanguagePicker
from app.helpline.ports import ActionKind, HandOff, Hangup, HelplineBackend, JobInfo, KarigarInfo, Out, Say, Verified
from app.helpline.prompts import norm_lang

IDLE_SECONDS = 10
MAX_REPROMPTS = 2
ENTRY_IDLE_SECONDS = 8  # silence while a PIN or setup code is being typed: repeat the prompt once, then goodbye
ENTRY_REPROMPTS = 1
ENTRY_PAUSE_SECONDS = 3  # the right number of digits and then this much quiet = submitted, like pressing #
ENTRY_MAX_DIGITS = 12  # more than this is ignored (the attempt is already wrong)
ENTRY_LENGTH = {"setup_code": 6, "new_pin": 4, "repeat_pin": 4, "enter_pin": 4}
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
        self.lang = "en"  # the bridge renders each Say with this
        self.k: KarigarInfo | None = None
        self.state = "new"
        self._verified = False
        self._chosen_lang: str | None = None
        self._buf = ""
        self._pin1 = ""
        self._first_time = False
        self._wrong = self._mismatch = self._invalid = self._reprompts = 0
        self._kind: ActionKind = "ready"
        self._job: JobInfo | None = None
        self._last = now()
        self.picker: LanguagePicker | None = None  # alive while the language menu is open
        self._name_cache: dict[str, tuple[str, str]] = {}
        self._digit_at = now()  # when the last digit of the current entry was pressed
        self.notes: list[tuple[str, dict]] = []  # for the call trace: results only, never a digit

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
        entering = self.state in ENTRY_LENGTH
        if entering and len(self._buf) >= ENTRY_LENGTH[self.state] and \
                (self.now() - self._digit_at).total_seconds() >= ENTRY_PAUSE_SECONDS:
            return self._submit(self._take())  # enough digits and a pause: the same as pressing #
        limit, most = (ENTRY_IDLE_SECONDS, ENTRY_REPROMPTS) if entering else (IDLE_SECONDS, MAX_REPROMPTS)
        if (self.now() - self._last).total_seconds() < limit:
            return []
        self._last = self.now()
        if entering:
            self._buf = ""  # what was half typed is dropped: the next attempt starts empty
            self._note("pin", what=self.state, result="silence")  # silence is never a wrong attempt
        if self._reprompts >= most:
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
            job = self._job
            values = self._job_vars(job)
            if self._kind in ("settlement", "payment"):
                values.update(owed_paise=job.amount_paise, detail=job.detail)
            if job.terms_change:
                return Say("readback_terms", values)
            return Say(f"readback_{self._kind}", values)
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
            self._chosen_lang = lang
        self.lang = lang
        if self._verified:
            self._save_language()
            return self._valid()
        self.state = "identity"
        self._last, self._reprompts = self.now(), 0
        return [self._prompt()]

    def _save_language(self) -> None:
        if self._chosen_lang:
            self.b.set_language(self.k.id, self._chosen_lang)
            self._chosen_lang = None

    @staticmethod
    def _job_vars(j: JobInfo) -> dict:
        return {"job_no": j.job_no, "item": j.item, "weight": j.weight, "due": j.due_date}

    def _to_menu(self, *first: Say) -> list[Out]:
        self.state = "menu"
        self._clear()
        return [*first, Say("menu")]

    def _note(self, kind: str, **data) -> None:
        self.notes.append((kind, data))

    def _take(self) -> str:
        typed, self._buf = self._buf, ""
        return typed

    def _entry(self, digit: str) -> str | list[Out] | None:
        """One PIN or setup-code entry. Digits collect (nothing is judged until the end); `#` submits; `*` throws the
        entry away and asks again without counting a try. Returns the typed text when submitted, the prompt for `*`,
        None while he is still typing."""
        if digit == "*":
            self._clear()
            self._note("pin", what=self.state, result="cleared")
            return [self._prompt()]
        if digit == "#":
            return self._take()
        if digit.isdigit() and len(self._buf) < ENTRY_MAX_DIGITS:
            self._buf += digit
            self._digit_at = self.now()
        return None

    def _submit(self, typed: str) -> list[Out]:
        return getattr(self, f"_typed_{self.state}")(typed)

    def _in_entry(self, digit: str) -> list[Out]:
        got = self._entry(digit)
        if got is None:
            return []
        return got if isinstance(got, list) else self._submit(got)

    def _wrong_say(self, base: str, what: str) -> Say:
        """"That is wrong, N tries left": N comes from the persisted counter (2 or 1; 0 would have been a lockout)."""
        left = min(max(self.b.pin_tries_left(self.k.id), 1), 2)
        self._note("pin", what=what, result="wrong", tries_left=left)
        return Say(f"{base}_{left}")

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
        self._clear()
        return [self._prompt()]

    # ------------------------------------------------------------------ sign-in and setup

    _in_setup_code = _in_new_pin = _in_repeat_pin = _in_enter_pin = _in_entry

    def _bad_length(self, typed: str, n: int) -> bool:
        return len(typed) != n or not typed.isdigit()

    def _typed_setup_code(self, code: str) -> list[Out]:
        res = self.b.redeem_setup_code(self.k.id, code, self.call_ref)  # a wrong length counts as a wrong try there
        if res == "locked":
            self._note("pin", what="setup_code", result=res)
            return self._locked_out()
        if res == "wrong":
            return [self._wrong_say("wrong_code", "setup_code"), self._prompt()]
        self._note("pin", what="setup_code", result=res)
        self.state = "new_pin"
        self._clear()
        return [Say("new_pin")]

    def _typed_new_pin(self, pin: str) -> list[Out]:
        if self._bad_length(pin, 4):  # choosing a PIN has no tries to lose: just ask again
            self._note("pin", what="new_pin", result="short" if len(pin) < 4 else "long")
            return [Say("pin_length"), self._prompt()]
        self._pin1, self.state = pin, "repeat_pin"
        return [Say("repeat_pin")]  # the buffer was emptied by _take: the second entry starts empty

    def _typed_repeat_pin(self, pin: str) -> list[Out]:
        if self._bad_length(pin, 4) or pin != self._pin1:
            self._pin1 = ""
            self._mismatch += 1
            self._note("pin", what="repeat_pin", result="mismatch")
            if self._mismatch >= MAX_MISMATCH:
                return self._end("goodbye", "pin_mismatch")
            self.state = "new_pin"
            self._clear()
            return [Say("pin_mismatch"), Say("new_pin")]
        self.b.set_pin(self.k.id, pin, self.call_ref)
        self.b.record_signin(self.k.id, self.call_ref, True)
        self._verified = True
        self._save_language()
        self._note("pin", what="repeat_pin", result="saved")
        return self._to_menu(Say("pin_saved"))

    def _typed_enter_pin(self, pin: str) -> list[Out]:
        res = self.b.check_pin(self.k.id, pin, self.call_ref)  # a wrong length counts as a wrong try there
        if res == "locked":
            self._note("pin", what="enter_pin", result=res)
            return self._locked_out()
        if res == "wrong":
            return [self._wrong_say("wrong_pin", "enter_pin"), self._prompt()]
        self._note("pin", what="enter_pin", result=res)
        self.b.record_signin(self.k.id, self.call_ref, False)
        self._verified = True
        self._save_language()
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
        if digit in ("3", "4", "5", "7"):
            self._kind = {"3": "ready", "4": "parchi", "5": "settlement", "7": "payment"}[digit]
            if not self.b.pickable(k.id, self._kind):
                return self._valid(Say(f"none_{self._kind}"))
            self._invalid = 0
            self.state = "pick"
            return [self._prompt()]
        if digit == "6":
            self.b.ask_shop_to_call(k.id)
            return self._end("callback_saved", "callback_requested")
        if digit == "8":
            self.picker = LanguagePicker(self.now, default=self.lang)
            self.state = "lang"
            return self.picker.reopen()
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
        if self._kind in ("settlement", "payment") and digit in ("1", "3"):
            res = self.b.respond(self.k.id, job, self._kind, digit == "1")
        elif self._kind in ("ready", "parchi") and digit == "1":
            act = self.b.mark_ready if self._kind == "ready" else self.b.confirm_parchi
            res = act(self.k.id, job.job_no, job.version_seq, self.call_ref)
        else:
            return [self._prompt()]
        if res == "stale":
            fresh = next((j for j in self.b.pickable(self.k.id, self._kind) if j.job_no == job.job_no), None)
            if fresh is None:
                return self._valid(Say("changed"), Say("not_eligible"))
            self._job = fresh
            return [Say("changed"), self._prompt()]
        keys = {"done": f"done_{self._kind}", "already": "already_done", "review": "review_saved"}
        key = keys.get(res, "not_eligible")
        if job.terms_change and res == "done":
            key = "done_terms"
        return self._valid(Say(key, {"job_no": job.job_no}))
