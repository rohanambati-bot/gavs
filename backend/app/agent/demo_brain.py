"""Code-level understanding shared by the practice call (app/agent/call_flow.py): spoken language requests,
"the grams are wrong", and Lyzr behind the Gemini client's generate_json interface."""

from __future__ import annotations

import re

# A spoken request for another language is handled by code, so it works with any brain or none (16 Dec 23:05 call:
# "Can you speak with me in English?" went to the script, which only knows yes and no).
# Stems, so inflected names match too: ತೆಲುಗಲ್ಲಿ, తెలుగులో, ಕನ್ನಡದಲ್ಲಿ, हिंदी में, ఇంగ్లీషులో.
LANG_WORDS = {
    "en": r"english|inglish|इंग्लिश|अंग्रेज़|अंग्रेज|ఇంగ్లీష|ఇంగ్లిష|ఆంగ్ల|ಇಂಗ್ಲೀಷ|ಇಂಗ್ಲಿಷ|ಇಂಗ್ಲಿಶ|ಆಂಗ್ಲ",
    "hi": r"hindi|हिंदी|हिन्दी|హిందీ|హింది|ಹಿಂದಿ|ಹಿಂದೀ",
    "te": r"telugu|तेलुगु|तेलुगू|తెలుగ|ತೆಲುಗ",
    "kn": r"kannada|कन्नड|కన్నడ|ಕನ್ನಡ",
}
LANG_NAME = re.compile("|".join(f"(?P<{code}>{words})" for code, words in LANG_WORDS.items()), re.I)
ASKS = re.compile(r"speak|talk|bol|baat|matlad|maatlad|matad|maatad|mataad|matnad|change|switch|please|mein|\blo\b|"
                  r"alli|बोल|बात|में|మాట్లాడ|మాటలాడ|లో|ಮಾತನಾಡ|ಮಾತಾಡ|ಮಾತ್ನಾಡ|ಲ್ಲಿ", re.I)


def language_request(text: str, current: str) -> str | None:
    """The language he asks for ("English please", "Hindi mein bolo", "Telugu lo matladu"): the last one named."""
    named = [m.lastgroup for m in LANG_NAME.finditer(text or "")]
    if not named or not ASKS.search(text):
        return None
    return named[-1]  # the current language too: he hears it confirmed, never "press 9"


# "The grams are wrong" is an objection to record, not a question to ask back (the model kept re-asking): code does it.
WEIGHT = re.compile(r"gram|weight|wajan|vazan|ग्राम|वज़न|वजन|తూకం|బరువు|గ్రామ|ತೂಕ|ಗ್ರಾಂ|ಗ್ರಾಮ", re.I)
WRONG = re.compile(r"wrong|not correct|incorrect|less|short|galat|kam\b|गलत|ग़लत|कम|సరిగా లేదు|సరి కాదు|తప్పు|తక్కువ|"
                   r"ತಪ್ಪು|ಸರಿ ಇಲ್ಲ|ಸರಿಯಿಲ್ಲ|ಕಮ್ಮಿ|ಕಡಿಮೆ", re.I)


def weight_objection(text: str) -> bool:
    return bool(WEIGHT.search(text or "") and WRONG.search(text or ""))


class LyzrJson:
    """Lyzr behind the Gemini client's interface: the same classifier prompt, JSON shape and checks apply.
    The Lyzr agent (VOBIZ_LYZR_AGENT_CALL, spec LIVE_CALL in lyzr_agents.py) holds no rules of its own."""

    def __init__(self, lyzr):
        self.lyzr = lyzr

    @property
    def enabled(self) -> bool:
        return self.lyzr.ready("call")

    def generate_json(self, prompt: str, schema: dict, *, system: str | None = None, model: str | None = None,
                      images=None) -> dict:
        keys = ", ".join(schema["properties"])
        return self.lyzr.chat_json("call", f"RULES:\n{system}\n\nINPUT:\n{prompt}\n\n"
                                           f"Reply with ONLY one JSON object with the keys {keys}.")


# "Labour is too high" is a complaint to record, not a question (17 Dec eval: Lyzr read "కూలి చాలా ఎక్కువ" as a question).
LABOUR = re.compile(r"labou?r|kooli|majdoori|मज़दूरी|मजदूरी|కూలి|ಕೂಲಿ", re.I)
TOO_HIGH = re.compile(r"too (?:high|much)|\bhigh\b|zyada|jyada|ज़्यादा|ज्यादा|ఎక్కువ|ಜಾಸ್ತಿ|ಹೆಚ್ಚು|ekkuva|jaasti|jasti",
                      re.I)


def labour_objection(text: str) -> bool:
    return bool(LABOUR.search(text or "") and (WRONG.search(text or "") or TOO_HIGH.search(text or "")))

