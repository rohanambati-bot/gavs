"""The outbound practice call: the model UNDERSTANDS, the code SPEAKS.

Lyzr or Gemini only classifies what the caller said into one intent (+ days, date or language). Every spoken line
is a fixed, reviewed template from TEMPLATES (docs/CALL_TEMPLATES.md) filled with values read from the job record.
No model text is ever spoken. Call order: opening (job read) -> on-time question -> date flow if needed -> labour
question -> closing. The call never ends before the labour question unless the caller hangs up.
If every model fails a turn, keyword rules (yes/no words, "2 days") classify it instead (via "script")."""

from __future__ import annotations

import logging
import time
import unicodedata
from datetime import date, timedelta
from typing import Any

from app.agent.demo_brain import LyzrJson, language_request, weight_objection
from app.agent.outbound_demo import yes_no
from app.agent.policy import LANG_NAMES, Facts, Reply
from app.agent.tools import MAX_PROPOSAL_DAYS, ToolBox, ToolError
from app.domain.hinglish import parse_extra_days
from app.domain.job import TransitionError
from app.domain.units import format_mg, format_paise
from app.i18n import ITEM_NAMES, fmt_date
from app.services.jobs import CommandError

log = logging.getLogger(__name__)
LANGS = ("en", "hi", "te", "kn")

# (en, hi, te, kn). Reviewed text only: docs/CALL_TEMPLATES.md lists every line with its English meaning.
TEMPLATES: dict[str, tuple[str, str, str, str]] = {
    "intro": (
        "Hello. This is the Har Gram Hisab practice call about your job.",
        "नमस्ते। यह हर ग्राम हिसाब की अभ्यास कॉल है, आपके काम के बारे में।",
        "నమస్కారం. ఇది హర్ గ్రామ్ హిసాబ్ నుంచి మీ పని గురించి అభ్యాస కాల్.",
        "ನಮಸ್ಕಾರ. ಇದು ಹರ್ ಗ್ರಾಮ್ ಹಿಸಾಬ್‌ನಿಂದ ನಿಮ್ಮ ಕೆಲಸದ ಬಗ್ಗೆ ಅಭ್ಯಾಸ ಕರೆ.",
    ),
    "job": (
        "Your job: {item}. Gold given: {weight} grams of {karat} carat. Due date: {due}.",
        "आपका काम: {item}। दिया गया सोना: {weight} ग्राम, {karat} कैरेट। तारीख: {due}।",
        "మీ పని: {item}. ఇచ్చిన బంగారం: {weight} గ్రాములు, {karat} క్యారెట్. ఇవ్వాల్సిన తేదీ: {due}.",
        "ನಿಮ್ಮ ಕೆಲಸ: {item}. ಕೊಟ್ಟ ಚಿನ್ನ: {weight} ಗ್ರಾಂ, {karat} ಕ್ಯಾರೆಟ್. ಕೊಡಬೇಕಾದ ದಿನಾಂಕ: {due}.",
    ),
    "ask_ready": (
        "Will the work be ready by {due}?",
        "क्या काम {due} तक पूरा हो जाएगा?",
        "పని {due} లోపు అయిపోతుందా?",
        "ಕೆಲಸ {due} ಒಳಗೆ ಮುಗಿಯುತ್ತಾ?",
    ),
    "ask_days": (
        "How many more days do you need?",
        "आपको और कितने दिन चाहिए?",
        "ఇంకా ఎన్ని రోజులు కావాలి?",
        "ಇನ್ನೂ ಎಷ್ಟು ದಿನ ಬೇಕು?",
    ),
    "ask_confirm_date": (
        "So the new date is {date}. Shall I send it to the owner?",
        "तो नई तारीख {date}। मालिक को भेज दूँ?",
        "అయితే కొత్త తేదీ {date}. యజమానికి పంపమంటారా?",
        "ಹಾಗಾದ್ರೆ ಹೊಸ ದಿನಾಂಕ {date}. ಮಾಲೀಕರಿಗೆ ಕಳಿಸಲಾ?",
    ),
    "ask_labour": (
        "Your labour charge for this job is {amount}. Is that right?",
        "इस काम की आपकी मज़दूरी {amount} है। ठीक है?",
        "ఈ పనికి మీ కూలి {amount}. సరేనా?",
        "ಈ ಕೆಲಸಕ್ಕೆ ನಿಮ್ಮ ಕೂಲಿ {amount}. ಸರಿನಾ?",
    ),
    "date_sent": (
        "Sent. The new date needs the owner's approval.",
        "भेज दिया। नई तारीख पर मालिक की मंज़ूरी बाकी है।",
        "పంపాను. కొత్త తేదీకి యజమాని ఒప్పుకోవాలి.",
        "ಕಳಿಸಿದ್ದೇನೆ. ಹೊಸ ದಿನಾಂಕಕ್ಕೆ ಮಾಲೀಕರು ಒಪ್ಪಿಗೆ ಕೊಡಬೇಕು.",
    ),
    "not_saved": (
        "I couldn't save that. The owner will check it.",
        "यह दर्ज नहीं हो पाया। मालिक देख लेंगे।",
        "అది నమోదు చేయలేకపోయాను. యజమాని చూస్తారు.",
        "ಅದನ್ನು ದಾಖಲಿಸಲು ಆಗಲಿಲ್ಲ. ಮಾಲೀಕರು ನೋಡ್ತಾರೆ.",
    ),
    "read_weight": (
        "Gold given for this job: {weight} grams.",
        "इस काम के लिए दिया गया सोना: {weight} ग्राम।",
        "ఈ పనికి ఇచ్చిన బంగారం: {weight} గ్రాములు.",
        "ಈ ಕೆಲಸಕ್ಕೆ ಕೊಟ್ಟ ಚಿನ್ನ: {weight} ಗ್ರಾಂ.",
    ),
    "read_fine_gold": (
        "Fine gold in it: {fine} grams.",
        "इसमें शुद्ध सोना: {fine} ग्राम।",
        "అందులో మేలిమి బంగారం: {fine} గ్రాములు.",
        "ಅದರಲ್ಲಿ ಶುದ್ಧ ಚಿನ್ನ: {fine} ಗ್ರಾಂ.",
    ),
    "read_due": (
        "The due date is {due}.",
        "काम देने की तारीख {due} है।",
        "ఇవ్వాల్సిన తేదీ {due}.",
        "ಕೊಡಬೇಕಾದ ದಿನಾಂಕ {due}.",
    ),
    "read_labour": (
        "Your labour charge for this job is {amount}.",
        "इस काम की आपकी मज़दूरी {amount} है।",
        "ఈ పనికి మీ కూలి {amount}.",
        "ಈ ಕೆಲಸಕ್ಕೆ ನಿಮ್ಮ ಕೂಲಿ {amount}.",
    ),
    "read_gold_held": (
        "Gold with you now for this job: {weight} grams.",
        "इस काम का {weight} ग्राम सोना अभी आपके पास है।",
        "ఈ పనికి సంబంధించి ఇప్పుడు మీ దగ్గర {weight} గ్రాముల బంగారం ఉంది.",
        "ಈ ಕೆಲಸದ {weight} ಗ್ರಾಂ ಚಿನ್ನ ಈಗ ನಿಮ್ಮ ಹತ್ತಿರ ಇದೆ.",
    ),
    "read_owed": (
        "The record shows {amount} outstanding for this job.",
        "रिकॉर्ड में इस काम का {amount} बाकी है।",
        "రికార్డు ప్రకారం ఈ పనికి {amount} బాకీ ఉంది.",
        "ದಾಖಲೆ ಪ್ರಕಾರ ಈ ಕೆಲಸಕ್ಕೆ {amount} ಬಾಕಿ ಇದೆ.",
    ),
    "read_unsettled": (
        "The amount is fixed only at settlement.",
        "रकम हिसाब होने पर ही तय होगी।",
        "లెక్క తేలాకే మొత్తం ఖరారవుతుంది.",
        "ಲೆಕ್ಕ ಮುಗಿದ ಮೇಲೆಯೇ ಮೊತ್ತ ಗೊತ್ತಾಗುತ್ತೆ.",
    ),
    "grams_noted": (
        "I've noted that you say the grams are wrong. The owner will check.",
        "आपने कहा ग्राम गलत हैं, यह दर्ज कर लिया। मालिक देख लेंगे।",
        "గ్రాములు తప్పు అని మీరు చెప్పింది నమోదు చేశాను. యజమాని చూస్తారు.",
        "ಗ್ರಾಂ ತಪ್ಪು ಅಂತ ನೀವು ಹೇಳಿದ್ದನ್ನು ಬರೆದುಕೊಂಡಿದ್ದೇನೆ. ಮಾಲೀಕರು ನೋಡ್ತಾರೆ.",
    ),
    "labour_noted": (
        "I've noted that you say the labour charge is wrong. The owner will check.",
        "आपने कहा मज़दूरी गलत है, यह दर्ज कर लिया। मालिक देख लेंगे।",
        "కూలి తప్పు అని మీరు చెప్పింది నమోదు చేశాను. యజమాని చూస్తారు.",
        "ಕೂಲಿ ತಪ್ಪು ಅಂತ ನೀವು ಹೇಳಿದ್ದನ್ನು ಬರೆದುಕೊಂಡಿದ್ದೇನೆ. ಮಾಲೀಕರು ನೋಡ್ತಾರೆ.",
    ),
    "sorry": (
        "Sorry, I didn't catch that. Please say it again.",
        "माफ़ कीजिए, मैं सुन नहीं पाया। फिर से बोलिए।",
        "క్షమించండి, నాకు అర్థం కాలేదు. మళ్ళీ చెప్పండి.",
        "ಕ್ಷಮಿಸಿ, ನನಗೆ ಅರ್ಥ ಆಗಲಿಲ್ಲ. ಮತ್ತೊಮ್ಮೆ ಹೇಳಿ.",
    ),
    "keypad": (
        "Or press 1 for yes, 2 for no.",
        "या हाँ के लिए 1, नहीं के लिए 2 दबाइए।",
        "లేదా అవునంటే 1, కాదంటే 2 నొక్కండి.",
        "ಅಥವಾ ಹೌದು ಅಂದ್ರೆ 1, ಇಲ್ಲ ಅಂದ್ರೆ 2 ಒತ್ತಿ.",
    ),
    "lang_changed": (
        "Okay, I'll speak English from now on.",
        "ठीक है, अब से हिंदी में बात करूँगा।",
        "సరే, ఇకపై తెలుగులో మాట్లాడతాను.",
        "ಸರಿ, ಇನ್ನು ಮುಂದೆ ಕನ್ನಡದಲ್ಲಿ ಮಾತಾಡ್ತೀನಿ.",
    ),
    "closing": (
        "Thank you. I've noted it; the owner will confirm.",
        "धन्यवाद। मैंने दर्ज कर लिया है; मालिक पक्का करेंगे।",
        "ధన్యవాదాలు. నమోదు చేశాను; యజమాని ఖరారు చేస్తారు.",
        "ಧನ್ಯವಾದಗಳು. ಬರೆದುಕೊಂಡಿದ್ದೇನೆ; ಮಾಲೀಕರು ಖಚಿತಪಡಿಸ್ತಾರೆ.",
    ),
    "no_jobs": (
        "You have no open jobs right now. Thank you.",
        "अभी आपके पास कोई चालू काम नहीं है। धन्यवाद।",
        "ఇప్పుడు మీ దగ్గర నడుస్తున్న పని ఏదీ లేదు. ధన్యవాదాలు.",
        "ಈಗ ನಿಮ್ಮ ಹತ್ರ ನಡೀತಿರೋ ಕೆಲಸ ಯಾವುದೂ ಇಲ್ಲ. ಧನ್ಯವಾದಗಳು.",
    ),
}
# An item the shop typed in free text has no translation: say the generic word instead of English letters.
ORNAMENT = {"en": "ornament", "hi": "गहना", "te": "నగ", "kn": "ಆಭರಣ"}

INTENTS = ("repeat", "read_weight", "read_fine_gold", "read_due", "read_labour", "read_gold_held", "read_money_owed",
           "on_track", "need_more_time", "confirm_yes", "confirm_no", "grams_wrong", "labour_wrong",
           "change_language", "unclear")
SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "intent": {"type": "STRING", "enum": list(INTENTS)},
        "days": {"type": "INTEGER", "nullable": True},
        "date": {"type": "STRING", "nullable": True},
        "lang": {"type": "STRING", "nullable": True},
    },
    "required": ["intent"],
}
SYSTEM = """You classify ONE thing a gold worker (karigar) said on a phone call. You never write a reply.
The call is in {language}. Today is {today}. The question he was just asked: "{question}"
Return JSON {{"intent": ..., "days": int|null, "date": "YYYY-MM-DD"|null, "lang": "en"|"hi"|"te"|"kn"|null}}.
Intents:
- repeat: asks to hear it again / repeat the order or the job.
- read_weight: asks how many grams of gold were given (gross weight).
- read_fine_gold: asks about fine gold / pure gold / "fine gold ఎంత".
- read_due: asks the due date. read_labour: asks the labour charge (kooli, majdoori).
- read_gold_held: asks how much gold he holds now. read_money_owed: asks how much money is due to him.
- on_track: says the work will be ready / is going fine / the order is good.
- need_more_time: needs more time; put the number of extra days in days, or an exact date in date.
- confirm_yes / confirm_no: a plain yes / no (or okay, correct / not right) to the question asked.
- grams_wrong: says the weight or grams are wrong. labour_wrong: says the labour charge is wrong.
- change_language: asks to speak another language; put its code in lang.
- unclear: anything else, or you are not sure.
He may speak Telugu, Kannada, Hindi, English or a mix, in any script. Answer with the JSON only."""


def line(lang: str, key: str, **values: Any) -> str:
    return TEMPLATES[key][LANGS.index(lang)].format(**values)


# Letters each language may speak. Digits must be ASCII; punctuation and ₹ are not letters.
SCRIPTS = {"en": ((0x41, 0x5A), (0x61, 0x7A)), "hi": ((0x0900, 0x097F),), "te": ((0x0C00, 0x0C7F),),
           "kn": ((0x0C80, 0x0CFF),)}


def clean(text: str, lang: str) -> bool:
    for ch in text:
        cat = unicodedata.category(ch)
        if cat == "Nd" and not ch.isascii():
            return False
        if cat[0] in "LM" and not any(a <= ord(ch) <= b for a, b in SCRIPTS[lang]):
            return False
    return True


def guard(reply: Reply, lang: str, call_id: str) -> Reply:
    """Safety net: a line with letters outside the call language's script is replaced by the 'sorry' template."""
    for i, text in enumerate(reply.lines):
        if not clean(text, lang):
            log.warning("call %s: spoken line outside the %s script replaced by the template", call_id, lang)
            reply.lines[i] = line(lang, "sorry")
            if i < len(reply.english):
                reply.english[i] = TEMPLATES["sorry"][0]
    return reply


def _grams(mg: int) -> str:
    return format_mg(mg, unit=False)


class Classifier:
    """Lyzr / Gemini in CALL_BRAIN order; each returns only an intent. Keyword rules if all of them fail."""

    def __init__(self, brains: list[tuple[str, Any]], model: str | None = None):
        self.brains, self.model = brains, model

    @property
    def name(self) -> str:
        return self.brains[0][0] if self.brains else "script"

    def __call__(self, st: dict, f: Facts, lang: str, text: str) -> tuple[dict, str, list[str]]:
        system = SYSTEM.format(language=LANG_NAMES[lang], today=f.today.isoformat(), question=st.get("asked_en", ""))
        errors = []
        for name, client in self.brains:
            try:
                raw = client.generate_json(f"He said: {text}", SCHEMA, system=system, model=self.model)
                return check(raw, f.today), name, errors
            except Exception as exc:  # any model failure goes to the next brain; logged, never spoken
                errors.append(f"{name}: {str(exc)[:60]}")
                log.warning("call intent via %s failed (%s); next", name, str(exc)[:40])
        return keywords(st, text), "script", errors


def check(raw: Any, today: date) -> dict:
    if not isinstance(raw, dict) or raw.get("intent") not in INTENTS:
        raise ValueError("no valid intent")
    out: dict[str, Any] = {"intent": raw["intent"]}
    days = raw.get("days")
    if isinstance(days, int) and 1 <= days <= MAX_PROPOSAL_DAYS:
        out["days"] = days
    when = raw.get("date")
    if isinstance(when, str):
        try:
            d = date.fromisoformat(when[:10])
            if today < d <= today + timedelta(days=MAX_PROPOSAL_DAYS):
                out["days"] = out.get("days") or (d - today).days
                out["date"] = d.isoformat()
        except ValueError:
            pass
    if raw.get("lang") in LANGS:
        out["lang"] = raw["lang"]
    if out["intent"] == "change_language" and "lang" not in out:
        out["intent"] = "unclear"
    return out


def keywords(st: dict, text: str) -> dict:
    """No model answered: the plain yes/no and 'N days' rules of the scripted demo."""
    choice = " ".join(text.casefold().strip(" .?!,।").split())
    days = parse_extra_days(text)
    if days and 1 <= days <= MAX_PROPOSAL_DAYS:
        return {"intent": "need_more_time", "days": days}
    yes, no = yes_no(choice)
    return {"intent": "confirm_yes" if yes else "confirm_no" if no else "unclear"}


class CallFlow:
    """The practice call's turns. State in st: step (ready | days | confirm_date | labour), demo_job, asked."""

    def __init__(self, classify: Classifier):
        self.classify = classify
        self.name = classify.name

    # ---- speaking: every line is (spoken, English caption), both from TEMPLATES
    def _say(self, lang: str, key: str, **values: Any) -> tuple[str, str]:
        local = {k: v[0] if isinstance(v, tuple) else v for k, v in values.items()}
        english = {k: v[1] if isinstance(v, tuple) else v for k, v in values.items()}
        return line(lang, key, **local), line("en", key, **english)

    def _job(self, st: dict, tools: ToolBox) -> dict:
        return tools.get_job(st["demo_job"])

    def _item(self, item: str, lang: str) -> str:
        return ITEM_NAMES.get(lang, {}).get(item) or (item if lang == "en" else ORNAMENT[lang])

    def _date(self, iso: str, lang: str) -> tuple[str, str]:
        return fmt_date(iso, lang), fmt_date(iso, "en")

    def _question(self, st: dict, lang: str, tools: ToolBox) -> tuple[str, str]:
        step = st["step"]
        if step == "ready":
            return self._say(lang, "ask_ready", due=self._date(st["demo_due"], lang))
        if step == "days":
            return self._say(lang, "ask_days")
        if step == "confirm_date":
            return self._say(lang, "ask_confirm_date", date=self._date(st["pending_date"], lang))
        st["labour_paise"] = self._job(st, tools)["labour_paise"]
        return self._say(lang, "ask_labour", amount=format_paise(st["labour_paise"]))

    def _reply(self, st: dict, lang: str, tools: ToolBox, *lines: tuple[str, str], understood: str | None = None,
               ask: bool = True, end: tuple[str, str] | None = None, switch: str | None = None) -> Reply:
        lines = (*lines, self._question(st, lang, tools)) if ask else lines
        if ask:
            st["asked_en"] = lines[-1][1]
        spoken, english = zip(*lines, strict=True)
        return Reply(list(spoken), end, list(english), understood, ask, switch)

    def _read_job(self, st: dict, lang: str, tools: ToolBox) -> tuple[str, str]:
        job = self._job(st, tools)
        return self._say(lang, "job", item=(self._item(job["item"], lang), self._item(job["item"], "en")),
                         weight=_grams(job["issued_mg"]), karat=str(job["karat"]),
                         due=self._date(job["due_date"], lang))

    def opening(self, st: dict, f: Facts, tools: ToolBox) -> Reply:
        lang = st.get("voice_language") or f.lang
        jobs = tools.list_open_jobs()["open_jobs"]
        if not jobs:
            return self._reply(st, lang, tools, self._say(lang, "intro"), self._say(lang, "no_jobs"), ask=False,
                               end=("on_track", "No open practice jobs."))
        st.update(step="ready", demo_job=jobs[0]["job_no"], demo_due=jobs[0]["due_date"], purpose="outbound_demo",
                  policy="call_flow", history=[])
        return self._reply(st, lang, tools, self._say(lang, "intro"), self._read_job(st, lang, tools))

    # ---- understanding
    def respond(self, st: dict, f: Facts, text: str, tools: ToolBox, *, keypad: bool = False) -> Reply:
        started = time.monotonic()
        lang = st.get("voice_language") or f.lang
        errors: list[str] = []
        if keypad:
            slots, via = {"intent": "confirm_yes" if text == "yes" else "confirm_no"}, "keypad"
        elif not text.strip():
            slots, via = {"intent": "unclear"}, "script"
        elif asked := language_request(text, lang):  # spoken language names are matched in code, any script
            slots, via = {"intent": "change_language", "lang": asked}, "language"
        elif weight_objection(text):
            slots, via = {"intent": "grams_wrong"}, "objection"
        else:
            slots, via, errors = self.classify(st, f, lang, text)
        st["turn_info"] = {"via": via, "ms": int((time.monotonic() - started) * 1000), "errors": errors,
                           "intent": slots["intent"]}
        log.warning("call %s intent=%s via=%s", tools.call_id, slots["intent"], via)
        return self.act(st, f, lang, slots, text, tools)

    # ---- acting: fixed order, values from the record
    def act(self, st: dict, f: Facts, lang: str, slots: dict, text: str, tools: ToolBox) -> Reply:
        intent, step, job_no = slots["intent"], st["step"], st["demo_job"]
        if intent != "unclear":
            st["misses"] = 0
        if intent == "change_language":
            new = slots["lang"]
            st["voice_language"] = new
            return self._reply(st, new, tools, self._say(new, "lang_changed"),
                               understood=f"Asked to speak {LANG_NAMES[new]}.", switch=new)
        if intent == "repeat":
            return self._reply(st, lang, tools, self._read_job(st, lang, tools), understood="Asked to repeat.")
        if intent.startswith("read_"):
            return self._reply(st, lang, tools, self._read(st, lang, intent, tools),
                               understood=f"Asked: {intent.removeprefix('read_').replace('_', ' ')}.")
        if intent == "grams_wrong":
            tools.report_problem(job_no=job_no, kind="other", text=f"Karigar says the weight is wrong: {text}"[:300])
            return self._reply(st, lang, tools, self._say(lang, "grams_noted"), understood="Says the grams are wrong.")
        if intent == "labour_wrong" or (intent == "confirm_no" and step == "labour"):
            tools.report_problem(job_no=job_no, kind="other",
                                 text=f"Karigar objects to the agreed labour amount: {text}"[:300])
            if step == "labour":
                return self._close(st, lang, tools, "Says the labour charge is wrong.",
                                   self._say(lang, "labour_noted"))
            return self._reply(st, lang, tools, self._say(lang, "labour_noted"),
                               understood="Says the labour charge is wrong.")
        if intent == "need_more_time" and step != "labour":
            if slots.get("days"):
                return self._propose(st, f, lang, tools, slots["days"])
            st["step"] = "days"
            return self._reply(st, lang, tools, understood="Needs more time.")
        if step == "ready" and intent in ("on_track", "confirm_yes"):
            tools.log_note(job_no=job_no, text="Karigar said the job is on track during the practice call.")
            st["step"] = "labour"
            return self._reply(st, lang, tools, understood="Says the work is on time.")
        if step == "ready" and intent == "confirm_no":
            st["step"] = "days"
            return self._reply(st, lang, tools, understood="Not on time.")
        if step == "confirm_date" and intent == "confirm_no":
            st["step"] = "days"
            return self._reply(st, lang, tools, understood="No, not that date.")
        if step == "confirm_date" and intent == "confirm_yes":
            return self._send_date(st, lang, tools)
        if step == "labour" and intent in ("confirm_yes", "on_track"):
            tools.log_note(job_no=job_no, text="Karigar confirmed the labour charge on the practice call.")
            return self._close(st, lang, tools, "Labour charge is right.")
        return self._unclear(st, lang, tools)

    def _read(self, st: dict, lang: str, intent: str, tools: ToolBox) -> tuple[str, str]:
        job = self._job(st, tools)
        if intent == "read_weight":
            return self._say(lang, "read_weight", weight=_grams(job["issued_mg"]))
        if intent == "read_fine_gold":
            return self._say(lang, "read_fine_gold", fine=_grams(job["fine_mg"]))
        if intent == "read_due":
            return self._say(lang, "read_due", due=self._date(job["due_date"], lang))
        if intent == "read_labour":
            return self._say(lang, "read_labour", amount=format_paise(job["labour_paise"]))
        if intent == "read_gold_held":
            return self._say(lang, "read_gold_held", weight=_grams(job["gold_held_mg"]))
        if job["owed_paise"] is None:
            return self._say(lang, "read_unsettled")
        return self._say(lang, "read_owed", amount=format_paise(job["owed_paise"]))

    def _propose(self, st: dict, f: Facts, lang: str, tools: ToolBox, days: int) -> Reply:
        baseline = max(f.today, date.fromisoformat(st["demo_due"]))
        st.update(step="confirm_date", pending_date=(baseline + timedelta(days=days)).isoformat(), requested_days=days)
        return self._reply(st, lang, tools, understood=f"Needs {days} more days.")

    def _send_date(self, st: dict, lang: str, tools: ToolBox) -> Reply:
        # Agreement is the classifier's confirm_yes to our own read-back question (the tool still checks the read-back).
        tools.heard = "yes"
        try:
            unchanged = self._job(st, tools)["due_date"] == st["demo_due"]
            saved = unchanged and tools.propose_due_date(
                job_no=st["demo_job"], date=st["pending_date"],
                reason=f"Karigar asked for {st['requested_days']} more days on the practice call.").get("saved")
        except (ToolError, TransitionError, CommandError):
            saved = False
        st["step"] = "labour"
        return self._reply(st, lang, tools, self._say(lang, "date_sent" if saved else "not_saved"),
                           understood="Yes, send the new date.")

    def _close(self, st: dict, lang: str, tools: ToolBox, understood: str, *lines: tuple[str, str]) -> Reply:
        st["step"] = "done"
        return self._reply(st, lang, tools, *lines, self._say(lang, "closing"), understood=understood, ask=False,
                           end=("on_track", "Practice call complete. Job updates are listed below."))

    def _unclear(self, st: dict, lang: str, tools: ToolBox) -> Reply:
        st["misses"] = st.get("misses", 0) + 1
        lines = [self._say(lang, "sorry")]
        reply = self._reply(st, lang, tools, *lines)
        if st["misses"] >= 2 and not st.get("keypad_offered"):  # said once; the keys keep working afterwards
            st["keypad_offered"] = st["demo_keypad"] = True
            spoken, english = self._say(lang, "keypad")
            reply.lines.append(spoken)
            reply.english.append(english)
        return reply


def call_policy(ctx, order: str) -> CallFlow:
    """CALL_BRAIN orders the classifiers: lyzr (default) then gemini, or gemini then lyzr; keywords last."""
    lyzr = LyzrJson(ctx.lyzr)
    found = {"lyzr": lyzr if lyzr.enabled else None, "gemini": ctx.gemini if ctx.gemini.enabled else None}
    names = ["gemini", "lyzr"] if order == "gemini" else ["lyzr", "gemini"]
    brains = [(n, found[n]) for n in names if found[n]]
    return CallFlow(Classifier(brains, model=ctx.settings.gemini_fast_model))

