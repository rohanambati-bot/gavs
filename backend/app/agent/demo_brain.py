"""The outbound practice call, driven by the Gemini brain.

The opening (intro, open jobs, first question) is the fixed script, so the caller hears "hello" with no model round
trip. After that every turn goes to Gemini with the whole job record in DATA, so free questions ("how many grams",
"repeat that") are answered without tool rounds. Writes stay the validated tools of the karigar's own ToolBox. If
Gemini fails a turn, that turn goes to the scripted demo (OutboundDemoPolicy)."""

from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, ClassVar

from app.agent import script as S
from app.agent.brain import OUT_SCHEMA, TOOLS, BadOutput, BrainPolicy, build_context
from app.agent.outbound_demo import OutboundDemoPolicy
from app.agent.policy import LANG_NAMES, Facts, Reply, _item
from app.agent.tools import MAX_PROPOSAL_DAYS, ToolBox
from app.domain.grounding import grounded
from app.domain.units import format_mg, format_paise
from app.i18n import fmt_date

LANGS = ("en", "hi", "kn", "te")
LANG_CODES = {"en": "en", "english": "en", "hi": "hi", "hindi": "hi", "te": "te", "telugu": "te",
              "kn": "kn", "kannada": "kn"}
COPY = {
    "sorry": (
        "Sorry, I didn't hear you. Please say that again.",
        "माफ़ कीजिए, मैं सुन नहीं पाया। कृपया फिर से बोलिए।",
        "ಕ್ಷಮಿಸಿ, ನನಗೆ ಕೇಳಿಸಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮತ್ತೊಮ್ಮೆ ಹೇಳಿ.",
        "క్షమించండి, నాకు వినిపించలేదు. దయచేసి మళ్ళీ చెప్పండి.",
    ),
    "keypad_or": (
        "Or press 1 for yes, 2 for no.",
        "या हाँ के लिए 1 और नहीं के लिए 2 दबाइए।",
        "ಅಥವಾ ಹೌದು ಎಂದರೆ 1, ಇಲ್ಲ ಎಂದರೆ 2 ಒತ್ತಿ.",
        "లేదా అవునంటే 1, కాదంటే 2 నొక్కండి.",
    ),
}
CHANGE_LANGUAGE = {
    "name": "change_language",
    "description": "Switch the call to the language he asks for (en, hi, te or kn); then answer in that language.",
    "parameters": {"type": "OBJECT", "properties": {"lang": {"type": "STRING", "enum": ["en", "hi", "te", "kn"]}},
                   "required": ["lang"]},
}
SCHEMA = copy.deepcopy(OUT_SCHEMA)
SCHEMA["properties"]["args"]["properties"]["lang"] = {"type": "STRING", "nullable": True}
SCHEMA["properties"].update({
    "english": {"type": "STRING", "nullable": True},  # `say` in English, for the owner's live captions
    "heard": {"type": "STRING", "nullable": True},  # what the caller said or wants, in a few English words
    "unclear": {"type": "BOOLEAN", "nullable": True},  # true only when the caller could not be understood
})
_INDIC = re.compile("[ऀ-ൿ]")
# An amount said in words escapes the digits-only grounding check (caught live: ₹12,000 spoken as "ten thousand").
NUMBER_WORDS = re.compile(r"(?i)\b(?:hundred|thousand|lakh|lakhs|crore)\b|हज़ार|हजार|लाख|करोड़|వేల|వేయి|వెయ్యి|లక్ష|"
                          r"కోటి|ಸಾವಿರ|ನೂರು|ಲಕ್ಷ|ಕೋಟಿ")
WRITES = ("log_note", "propose_due_date", "report_problem", "request_callback")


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
NOTED = {"en": "Noted. I have told the owner that the grams are wrong.",
         "hi": "ठीक है, मैंने मालिक को बता दिया कि ग्राम गलत हैं।",
         "te": "సరే, గ్రాములు తప్పు అని యజమానికి చెప్పాను.",
         "kn": "ಸರಿ, ಗ್ರಾಂ ತಪ್ಪು ಅಂತ ಮಾಲೀಕರಿಗೆ ಹೇಳಿದ್ದೇನೆ."}


def weight_objection(text: str) -> bool:
    return bool(WEIGHT.search(text or "") and WRONG.search(text or ""))


def objection_reply(st: dict, lang: str, said: str, tools: ToolBox) -> Reply:
    """Records his words as a problem on the job, says so, and asks the open question again."""
    tools.call("report_problem", {"kind": "other", "text": f"Karigar says the weight is wrong: {said}"[:300]})
    history = st.setdefault("history", [])
    last = next((h["text"] for h in reversed(history) if h["who"] == "agent"), "")
    asks = re.findall(r"[^.?!।]*\?", last)
    lines = [NOTED.get(lang, NOTED["en"])] + ([asks[-1].strip()] if asks else [])
    history += [{"who": "karigar", "text": said}, {"who": "agent", "text": " ".join(lines)}]
    st["turn_info"] = {"via": "objection", "ms": 0, "errors": []}
    return Reply(lines, english=[NOTED["en"]] + ([""] if asks else []), understood="Says the grams are wrong.",
                 question=bool(asks))


UNITS = {"kn": "ಗ್ರಾಂ", "te": "గ్రాములు", "hi": "ग्राम"}


def spoken_units(line: str, lang: str) -> str:
    """'10.000 grams' or 'ಗ್ರಾಮ್' inside an Indian-language line: the word his language uses."""
    unit = UNITS.get(lang)
    return re.sub(r"\b(?:grams?|gms?|g)\b|ಗ್ರಾಮ್‌?|ಗ್ರಾಮುಗಳು|గ్రాముల(?!ు)", unit, line, flags=re.I) if unit else line


def switch_reply(st: dict, lang: str) -> Reply:
    st["voice_language"] = lang
    if isinstance(st.get("brain_context"), dict):
        st["brain_context"].update(language=lang, language_name=LANG_NAMES[lang])
    spoken = S.line(lang, "lang_changed")
    st.setdefault("history", []).append({"who": "agent", "text": spoken})
    st["turn_info"] = {"via": "language", "ms": 0, "errors": []}
    english = f"Alright, from now on I will speak {LANG_NAMES[lang]}. Please say your answer again."
    return Reply([spoken], english=[english], understood=f"Asked to speak {LANG_NAMES[lang]}.",
                 question=True, lang=lang)


def copy_line(lang: str, key: str) -> tuple[str, str]:
    return COPY[key][LANGS.index(lang)], COPY[key][0]


def demo_context(tools: ToolBox, f: Facts) -> dict[str, Any]:
    """DATA for the model: the karigar's open jobs with every value the caller may ask about."""
    context = build_context(tools.ctx, tools.karigar_id, f)
    jobs = []
    for row in tools.list_open_jobs()["open_jobs"][:3]:
        job = tools.get_job(row["job_no"])
        owed = job["owed_paise"]
        jobs.append({
            "job_no": job["job_no"], "item": _item(job["item"], f.lang), "item_english": _item(job["item"], "en"),
            "purity_karat": job["karat"], "issued_weight": job["issued"], "gold_held": format_mg(job["gold_held_mg"]),
            "due_date": job["due_date"], "due_date_words": fmt_date(job["due_date"], f.lang),
            "agreed_labour": format_paise(job["labour_paise"]), "wastage_percent": job["wastage_percent"],
            "money_owed": format_paise(owed) if owed is not None else "not fixed until settlement",
            "date_change_waiting_for_owner": job["pending_date_change"],
        })
    context["open_jobs"] = jobs
    return context


def _caption(text: Any, corpus: str) -> str | None:
    """An English caption is display text only: dropped (never fails the turn) when it is not plain English."""
    if not isinstance(text, str) or not text.strip() or _INDIC.search(text) or len(text) > 300:
        return None
    return text.strip() if grounded(text, corpus) else None


class LyzrJson:
    """Lyzr behind the Gemini client's interface: the same master prompt, tools, JSON shape and checks apply.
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


def demo_policy(ctx, order: str):
    """The practice call's chain: the brain named by CALL_BRAIN, then the other one, then DemoFallback."""
    brains = {"gemini": ctx.gemini if ctx.gemini.enabled else None, "lyzr": LyzrJson(ctx.lyzr)}
    if not brains["lyzr"].enabled:
        brains["lyzr"] = None
    names = ["gemini", "lyzr"] if order == "gemini" else ["lyzr", "gemini"]
    policy: Any = DemoFallback()
    for name in reversed(names):
        if brains[name]:
            policy = DemoBrainPolicy(brains[name], fallback=policy, model=ctx.settings.gemini_fast_model, name=name)
    return policy if isinstance(policy, DemoBrainPolicy) else None


class DemoFallback:
    """A failed model turn. On the first answer the scripted demo carries on; later it cannot see what was agreed
    so far (a date just read back) and would misread a bare "yes", so the caller is asked to say it again."""

    script = OutboundDemoPolicy()

    def respond(self, st: dict, f: Facts, text: str, tools: ToolBox, *, keypad: bool = False) -> Reply:
        if not any(h["who"] == "karigar" for h in st.get("history", [])):
            return self.script.respond(st, f, text, tools, keypad=keypad)
        lang = st.get("voice_language") or f.lang
        spoken, english = copy_line(lang, "sorry")
        st["misses"] = st.get("misses", 0) + 1
        return Reply([spoken], english=[english], question=True)


@dataclass
class DemoBrainPolicy(BrainPolicy):
    schema = SCHEMA
    decls: ClassVar[list[dict]] = [*TOOLS, CHANGE_LANGUAGE]
    script = OutboundDemoPolicy()

    def opening(self, st: dict, f: Facts, tools: ToolBox) -> Reply:
        reply = self.script.opening(st, f, tools)
        context = demo_context(tools, f)
        st.update(brain_context=context, purpose="outbound_demo", policy="demo_brain",
                  corpus=json.dumps(context, ensure_ascii=False),
                  history=[{"who": "agent", "text": " ".join(reply.lines)}])
        return reply

    def _tool(self, st: dict, tools: ToolBox, out) -> dict:
        if out.tool != "change_language":
            return tools.call(out.tool, out.args)
        lang = LANG_CODES.get(out.args["lang"].strip().casefold())
        if not lang:
            return {"error": "lang must be en, hi, te or kn"}
        st["voice_language"] = st["switched_to"] = lang
        st["brain_context"]["language"], st["brain_context"]["language_name"] = lang, LANG_NAMES[lang]
        return {"changed": True, "now_speak": LANG_NAMES[lang]}

    def _speak_with_tool(self, out, result: dict) -> bool:
        return bool(out.say) and out.tool in WRITES and "error" not in result and result.get("saved") is not False

    def _repair(self, raw: Any, st: dict, f: Facts) -> Any:
        """A date proposal without its date: use the date the agent itself read back last (the tool still checks
        that it was read back and that the caller said yes)."""
        if not (isinstance(raw, dict) and raw.get("tool") == "propose_due_date" and isinstance(raw.get("args"), dict)
                and not raw["args"].get("date")):
            return raw
        said = next((h["text"] for h in reversed(st.get("history", [])) if h["who"] == "agent"), "")
        for ahead in range(1, MAX_PROPOSAL_DAYS + 1):
            day = f.today + timedelta(days=ahead)
            if any(re.search(rf"(?<!\d){re.escape(fmt_date(day, lang))}", said) for lang in LANGS):
                raw["args"] = {**raw["args"], "date": day.isoformat(),
                               "reason": raw["args"].get("reason") or "asked for more time on the call"}
                break
        return raw

    def _check(self, out) -> None:
        if NUMBER_WORDS.search(out.say):
            raise BadOutput("say every amount and weight in digits, never in words")

    def _offer_keypad(self, st: dict, lang: str, reply: Reply) -> Reply:
        st["misses"] = st.get("misses", 0) + 1
        if st["misses"] >= 2 and not st.get("keypad_offered"):
            st["keypad_offered"] = st["demo_keypad"] = True  # said once; the keys keep working afterwards
            spoken, english = copy_line(lang, "keypad_or")
            reply.lines.append(spoken)
            reply.english.append(english)
        return reply

    def respond(self, st: dict, f: Facts, text: str, tools: ToolBox, *, keypad: bool = False) -> Reply:
        lang = st.get("voice_language") or f.lang
        if not text.strip():  # the carrier heard sound but no words: no model round trip
            spoken, english = copy_line(lang, "sorry")
            return self._offer_keypad(st, lang, Reply([spoken], english=[english], question=True))
        self.last = None
        reply = super().respond(st, f, text, tools)
        if (st.get("turn_info") or {}).get("via") not in (self.name, "fallback_model") or self.last is None:
            return reply  # the scripted demo answered this turn: its reply already carries captions
        extra = self.last.extra or {}
        lang = st.get("voice_language") or f.lang
        corpus = st.get("corpus", "")
        reply.english = [line if lang == "en" else _caption(extra.get("english"), corpus) for line in reply.lines]
        reply.lines = [spoken_units(line, lang) for line in reply.lines]
        heard = extra.get("heard")
        reply.understood = heard.strip()[:120] if isinstance(heard, str) and heard.strip() \
            and not _INDIC.search(heard) else None
        reply.question = reply.end is None
        reply.lang = st.pop("switched_to", None)
        if extra.get("unclear") is True and reply.end is None:
            return self._offer_keypad(st, lang, reply)
        st["misses"] = 0
        return reply
