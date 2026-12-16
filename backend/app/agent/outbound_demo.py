"""Scripted carrier demo. All job data and writes go through the worker's existing tools."""

import re
from datetime import date, timedelta

from app.agent import script as S
from app.agent.policy import Facts, Reply, _item
from app.agent.tools import ToolBox, ToolError
from app.domain.hinglish import parse_extra_days
from app.domain.job import TransitionError
from app.domain.units import format_mg, format_paise
from app.i18n import fmt_date
from app.services.jobs import CommandError

LANGS = ("en", "hi", "kn", "te")
COPY = {
    "intro": (
        "Hello. This is the Har Gram Hisab automated practice call. Here are your open jobs.",
        "नमस्ते। यह हर ग्राम हिसाब की स्वचालित अभ्यास कॉल है। आपके चालू काम ये हैं।",
        "ನಮಸ್ಕಾರ. ಇದು ಹರ್ ಗ್ರಾಮ್ ಹಿಸಾಬ್‌ನ ಸ್ವಯಂಚಾಲಿತ ಅಭ್ಯಾಸ ಕರೆ. ನಿಮ್ಮ ಚಾಲ್ತಿಯ ಕೆಲಸಗಳು ಇಲ್ಲಿವೆ.",
        "నమస్కారం. ఇది హర్ గ్రామ్ హిసాబ్ స్వయంచాలక అభ్యాస కాల్. ఇవి మీ ప్రస్తుత పనులు.",
    ),
    "ready": (
        "Will the {item} be ready by {due}?",
        "क्या {item} {due} तक तैयार हो जाएगा?",
        "{item} {due} ಒಳಗೆ ಸಿದ್ಧವಾಗುತ್ತದೆಯೇ?",
        "{item} {due} నాటికి సిద్ధమవుతుందా?",
    ),
    "days": (
        "How many more days do you need? For this demo, try saying two more days.",
        "आपको कितने दिन और चाहिए? अभ्यास के लिए बोलिए, दो दिन और।",
        "ನಿಮಗೆ ಇನ್ನೂ ಎಷ್ಟು ದಿನ ಬೇಕು? ಅಭ್ಯಾಸಕ್ಕಾಗಿ, ಇನ್ನೂ ಎರಡು ದಿನ ಎಂದು ಹೇಳಿ.",
        "మీకు ఇంకా ఎన్ని రోజులు కావాలి? అభ్యాసం కోసం, ఇంకా రెండు రోజులు అని చెప్పండి.",
    ),
    "two_days": (
        "Do you want to request two more days?",
        "क्या आप दो दिन और माँगना चाहते हैं?",
        "ನೀವು ಇನ್ನೂ ಎರಡು ದಿನ ಕೇಳಲು ಬಯಸುವಿರಾ?",
        "మీరు ఇంకా రెండు రోజులు అడగాలనుకుంటున్నారా?",
    ),
    "labour": (
        "Your agreed labour charge is {amount}. Is that correct?",
        "आपकी तय मज़दूरी {amount} है। क्या यह सही है?",
        "ಒಪ್ಪಿದ ನಿಮ್ಮ ಕೂಲಿ {amount}. ಇದು ಸರಿಯೇ?",
        "మీరు అంగీకరించిన కూలి {amount}. ఇది సరైనదేనా?",
    ),
    "keypad": (
        "I couldn't understand. Please press 1 for yes or 2 for no.",
        "मैं समझ नहीं पाया। हाँ के लिए 1 और नहीं के लिए 2 दबाइए।",
        "ನನಗೆ ಅರ್ಥವಾಗಲಿಲ್ಲ. ಹೌದು ಎಂದರೆ 1, ಇಲ್ಲ ಎಂದರೆ 2 ಒತ್ತಿ.",
        "నాకు అర్థం కాలేదు. అవునంటే 1, కాదంటే 2 నొక్కండి.",
    ),
    "proposed": (
        "I sent your proposed date to the owner for approval.",
        "मैंने आपकी नई तारीख मंज़ूरी के लिए मालिक को भेज दी है।",
        "ನಿಮ್ಮ ಹೊಸ ದಿನಾಂಕವನ್ನು ಒಪ್ಪಿಗೆಗಾಗಿ ಮಾಲೀಕರಿಗೆ ಕಳುಹಿಸಿದ್ದೇನೆ.",
        "మీ కొత్త తేదీని ఆమోదం కోసం యజమానికి పంపాను.",
    ),
    "read_gold": (
        "You currently hold {weight} of gold for this job.",
        "इस काम का {weight} सोना अभी आपके पास है।",
        "ಈ ಕೆಲಸಕ್ಕೆ ಈಗ ನಿಮ್ಮ ಬಳಿ {weight} ಚಿನ್ನವಿದೆ.",
        "ఈ పనికి సంబంధించిన {weight} బంగారం ఇప్పుడు మీ వద్ద ఉంది.",
    ),
    "read_owed": (
        "The record shows {amount} outstanding for this job.",
        "रिकॉर्ड में इस काम के लिए {amount} बाकी है।",
        "ದಾಖಲೆಯ ಪ್ರಕಾರ ಈ ಕೆಲಸಕ್ಕೆ {amount} ಬಾಕಿಯಿದೆ.",
        "రికార్డు ప్రకారం ఈ పనికి {amount} బాకీ ఉంది.",
    ),
    "unsettled": (
        "This job has no payable balance until settlement.",
        "हिसाब तय होने तक इस काम की देय राशि तय नहीं है।",
        "ಲೆಕ್ಕ ಇತ್ಯರ್ಥವಾಗುವವರೆಗೆ ಈ ಕೆಲಸಕ್ಕೆ ಪಾವತಿಸಬೇಕಾದ ಮೊತ್ತ ನಿಗದಿಯಾಗಿಲ್ಲ.",
        "లెక్క తేలే వరకు ఈ పనికి చెల్లించాల్సిన మొత్తం నిర్ణయించలేదు.",
    ),
    "unavailable": (
        "I couldn't save that update. Please check the job with the owner.",
        "मैं यह बात दर्ज नहीं कर पाया। कृपया मालिक से बात कीजिए।",
        "ಈ ಬದಲಾವಣೆಯನ್ನು ಉಳಿಸಲಾಗಲಿಲ್ಲ. ದಯವಿಟ್ಟು ಮಾಲೀಕರೊಂದಿಗೆ ಪರಿಶೀಲಿಸಿ.",
        "ఈ మార్పును నమోదు చేయలేకపోయాను. దయచేసి యజమానితో మాట్లాడండి.",
    ),
}


# Ambiguous utterances must be repeated or resolved by keypad before any job write.
YES = {
    "yes", "yes it will", "yes it is", "yes that is right", "yes that's right", "yes that's correct", "yes correct",
    "haan", "haan ji", "हाँ", "हां", "हाँ जी", "हाँ सही है", "हाँ तैयार हो जाएगा",
    "ಹೌದು", "ಸರಿ", "ಹೌದು ಸರಿ", "ಹೌದು ಸಿದ್ಧವಾಗುತ್ತದೆ",
    "అవును", "ఔను", "సరే", "అవును సరే", "అవును సిద్ధమవుతుంది", "అవును సరైనదే",
}
NO = {
    "no", "no it won't", "no it is not", "no it's not ready", "no that's not right", "no that's incorrect",
    "nahi", "nahin", "नहीं", "नहीं जी", "नहीं सही नहीं है", "नहीं तैयार नहीं होगा",
    "ಇಲ್ಲ", "ಅಲ್ಲ", "ಇಲ್ಲ ಸಿದ್ಧವಾಗುವುದಿಲ್ಲ", "ಇಲ್ಲ ಅದು ಸರಿಯಲ್ಲ",
    "కాదు", "లేదు", "కాదు సిద్ధం కాదు", "కాదు అది సరైంది కాదు",
}
# One clear yes or no word in a longer answer ("ಇಲ್ಲ. Hello.", "yes, it's fine"): only when the other kind is absent.
YES_WORDS = {"yes", "yeah", "ok", "okay", "sari", "sare", "haan", "ha", "han", "avunu", "houdu",
             "हाँ", "हां", "हा", "ठीक", "ಹೌದು", "ಸರಿ", "ಓಕೆ", "అవును", "ఔను", "సరే", "ఓకే"}
NO_WORDS = {"no", "nope", "nahi", "nahin", "illa", "ledu", "kaadu", "नहीं", "नही", "ना", "ಇಲ್ಲ", "ಇಲ್ಲಾ", "ಅಲ್ಲ", "కాదు",
            "లేదు"}


def yes_no(choice: str) -> tuple[bool, bool]:
    if choice in YES or choice in NO:
        return choice in YES, choice in NO
    words = set(re.findall(r"[\w\u0900-\u0DFF]+", choice))
    yes, no = bool(words & YES_WORDS), bool(words & NO_WORDS)
    return yes and not no, no and not yes


def phrase(f: Facts, key: str, **values) -> tuple[str, str]:
    lines = COPY[key]
    localized = {name: content[0] if isinstance(content, tuple) else content for name, content in values.items()}
    english = {name: content[1] if isinstance(content, tuple) else content for name, content in values.items()}
    return lines[LANGS.index(f.lang)].format(**localized), lines[0].format(**english)


def prompt(f: Facts, key: str, **values) -> tuple[str, str]:
    localized = {name: content[0] if isinstance(content, tuple) else content for name, content in values.items()}
    english = {name: content[1] if isinstance(content, tuple) else content for name, content in values.items()}
    return S.line(f.lang, key, **localized), S.line("en", key, **english)


def reply(*lines: tuple[str, str], understood=None, question=False, end=None) -> Reply:
    spoken, english = zip(*lines, strict=True)
    return Reply(list(spoken), end, list(english), understood, question)


def due_words(f: Facts, due: str) -> tuple[str, str]:
    return fmt_date(due, f.lang), fmt_date(due, "en")


class OutboundDemoPolicy:
    def opening(self, st: dict, f: Facts, tools: ToolBox) -> Reply:
        jobs = tools.list_open_jobs()["open_jobs"][:3]
        intro = phrase(f, "intro")
        if not jobs:
            return reply(intro, prompt(f, "in_jobs_none"), end=("on_track", "No open practice jobs."))
        job = jobs[0]
        st.update(step="ready", demo_job=job["job_no"], demo_due=job["due_date"])
        lines = [prompt(f, "in_job_line", item=(_item(j["item"], f.lang), _item(j["item"], "en")),
                        weight=j["gold_held"].removesuffix(" g"), due=due_words(f, j["due_date"])) for j in jobs]
        return reply(intro, *lines, self._question(st, f, tools), question=True)

    def _question(self, st: dict, f: Facts, tools: ToolBox) -> tuple[str, str]:
        step = st["step"]
        if step == "ready":
            job = tools.get_job(st["demo_job"])
            return phrase(f, "ready", item=(_item(job["item"], f.lang), _item(job["item"], "en")),
                          due=due_words(f, st["demo_due"]))
        if step == "confirm_date":
            return prompt(f, "confirm_date", new_date=due_words(f, st["pending_date"]))
        if step == "labour":
            return phrase(f, "labour", amount=format_paise(st["labour_paise"]))
        return phrase(f, "days" if step == "days" else "two_days")

    def _unclear(self, st: dict, f: Facts, tools: ToolBox) -> Reply:
        st["misses"] = st.get("misses", 0) + 1
        if st["misses"] < 2:
            return reply(self._question(st, f, tools), question=True)
        st["demo_keypad"] = True
        if st["step"] == "days":
            st["step"] = "keypad_days"
        return reply(self._question(st, f, tools), phrase(f, "keypad"), question=True)

    def _labour(self, st: dict, f: Facts, tools: ToolBox, understood: str, *prefix) -> Reply:
        st["step"] = "labour"
        # The agreed labour value is read once for the question and rechecked before recording an answer.
        st["labour_paise"] = tools.get_job(st["demo_job"])["labour_paise"]
        return reply(*prefix, self._question(st, f, tools), understood=understood, question=True)

    def _confirm(self, st: dict, f: Facts, tools: ToolBox, days: int) -> Reply:
        baseline = max(f.today, date.fromisoformat(st["demo_due"]))
        st.update(step="confirm_date", pending_date=(baseline + timedelta(days=days)).isoformat(), requested_days=days)
        return reply(self._question(st, f, tools), understood=f"Requested {days} more days.", question=True)

    def respond(self, st: dict, f: Facts, text: str, tools: ToolBox, *, keypad=False) -> Reply:
        step, job_no = st["step"], st["demo_job"]
        choice = " ".join(text.casefold().replace("’", "'").strip(" .?!,।").split())
        yes, no = yes_no(choice)
        answer = ("Yes" if yes else "No") + (" (keypad)" if keypad else "") + "."
        if step == "days":
            days = None if no else parse_extra_days(text)
            if not days:
                return self._unclear(st, f, tools)
            st.update(misses=0, demo_keypad=False)
            return self._confirm(st, f, tools, days)
        if yes == no:
            return self._unclear(st, f, tools)
        st.update(misses=0, demo_keypad=False)
        if step == "ready":
            if yes:
                tools.log_note(job_no=job_no, text="Karigar said the job is on track during the demo call.")
                return self._labour(st, f, tools, answer)
            st["step"] = "days"
            return reply(self._question(st, f, tools), understood=answer, question=True)
        if step == "keypad_days":
            return self._confirm(st, f, tools, 2) if yes else self._labour(st, f, tools, answer)
        if step == "confirm_date":
            if not yes:
                st["step"] = "days"
                return reply(self._question(st, f, tools), understood=answer, question=True)
            try:
                unchanged = tools.get_job(job_no)["due_date"] == st["demo_due"]
                saved = unchanged and tools.propose_due_date(
                    job_no=job_no, date=st["pending_date"],
                    reason=f"Karigar requested {st['requested_days']} more days on the demo call.",
                ).get("saved")
            except (ToolError, TransitionError, CommandError):
                saved = False
            return self._labour(st, f, tools, answer, phrase(f, "proposed" if saved else "unavailable"))

        job = tools.get_job(job_no)
        if job["labour_paise"] != st["labour_paise"]:
            return self._labour(st, f, tools, answer, phrase(f, "unavailable"))
        if yes:
            tools.log_note(job_no=job_no, text="Karigar confirmed the labour amount discussed during the demo call.")
        else:
            tools.report_problem(job_no=job_no, kind="other", text="Karigar objects to the agreed labour amount.")
        owed = (phrase(f, "unsettled") if job["owed_paise"] is None
                else phrase(f, "read_owed", amount=format_paise(job["owed_paise"])))
        return reply(phrase(f, "read_gold", weight=format_mg(job["gold_held_mg"])), owed, prompt(f, "bye"),
                     understood=answer, end=("on_track", "Demo call complete. Job updates are listed below."))
