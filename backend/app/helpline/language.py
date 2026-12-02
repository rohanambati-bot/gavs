"""Choosing a language at the start of a call: four spoken options, and a key (1-4) or the spoken name of a
language picks one. No answer for 8 s repeats the options once, then falls back to the karigar's saved language.

Used by the keypad helpline (inside HelplineSession) and by outbound agent calls (inside the Bridge)."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from datetime import datetime

from app.helpline.ports import Say

LANGS = ("en", "hi", "te", "kn")
KEY_OF = {"1": "en", "2": "hi", "3": "te", "4": "kn"}
IDLE_SECONDS = 8
OPTIONS = [Say("lang_option", lang=lang) for lang in LANGS]  # each said in its own language

# Spoken names of each language as speech-to-text writes them (English, Devanagari, Telugu, Kannada script).
_NAMES = {
    "en": ("english", "inglish", "इंग्लिश", "अंग्रेजी", "अंग्रेज़ी", "ఇంగ్లీష్", "ఆంగ్లం", "ಇಂಗ್ಲಿಷ್", "ಆಂಗ್ಲ"),
    "hi": ("hindi", "हिंदी", "हिन्दी", "హిందీ", "ಹಿಂದಿ"),
    "te": ("telugu", "తెలుగు", "तेलुगु", "तेलुगू", "ತೆಲುಗು"),
    "kn": ("kannada", "kanada", "ಕನ್ನಡ", "कन्नड़", "कन्नड", "కన్నడ"),
}
# "one, two, three, four" said instead of pressing a key
_NUMBERS = {
    "en": ("one", "1", "एक", "ఒకటి", "ಒಂದು"),
    "hi": ("two", "2", "दो", "రెండు", "ಎರಡು"),
    "te": ("three", "3", "तीन", "మూడు", "ಮೂರು"),
    "kn": ("four", "4", "चार", "నాలుగు", "ನಾಲ್ಕು"),
}


def _fold(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").casefold()


def match_spoken(text: str) -> str | None:
    """The language named (or numbered) in what the caller said; the earliest mention wins."""
    t = _fold(text)
    best: tuple[int, str] | None = None
    for lang, names in _NAMES.items():
        for name in names:
            i = t.find(_fold(name))
            if i >= 0 and (best is None or i < best[0]):
                best = (i, lang)
    if best:
        return best[1]
    for lang, words in _NUMBERS.items():
        for w in words:
            if re.search(rf"(?<!\w){re.escape(_fold(w))}(?!\w)", t):
                return lang
    return None


class LanguagePicker:
    def __init__(self, now: Callable[[], datetime], default: str):
        self.now, self.default = now, default
        self.chosen: str | None = None
        self.timed_out = False  # true when nobody answered and the saved language was used
        self._rounds = 1
        self._last = now()

    def start(self, greeting: Say | None = None) -> list[Say]:
        self._last = self.now()
        return [*([greeting] if greeting else []), *OPTIONS]

    def reopen(self) -> list[Say]:
        """Show the menu again (mid-call switch)."""
        self.chosen, self.timed_out, self._rounds = None, False, 1
        return self.start()

    def on_digit(self, digit: str) -> bool:
        if digit in KEY_OF:
            self.chosen = KEY_OF[digit]
        return self.chosen is not None

    def on_speech(self, text: str) -> bool:
        lang = match_spoken(text)
        if lang:
            self.chosen = lang
        return self.chosen is not None

    def prompt_done(self) -> None:
        """The options have finished playing: the 8 s start now."""
        self._last = self.now()

    def on_idle(self) -> list[Say]:
        if self.chosen or (self.now() - self._last).total_seconds() < IDLE_SECONDS:
            return []
        self._last = self.now()
        if self._rounds >= 2:
            self.chosen, self.timed_out = self.default, True
            return []
        self._rounds += 1
        return list(OPTIONS)
