# ruff: noqa: E501
"""What the helpline says. One catalogue {lang: {key: template}}; numbers are spoken with the same
helpers the AI agent uses. Audio is 8 kHz mu-law, cached on disk by sha256(lang|text)."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from string import Formatter

from app.agent.audio import pcm16_to_ulaw, resample, wav_unwrap
from app.agent.script import spoken_rupees
from app.helpline.prompts_actions import ACTION_LINES
from app.helpline.prompts_indic import KN, LANGUAGE_LINES, TE
from app.i18n import fmt_date, rate_rupees
from app.integrations.sarvam import SpeechUnavailable

log = logging.getLogger("helpline.prompts")

PROMPTS: dict[str, dict[str, str]] = {
    "hi": {
        "unknown_caller": "माफ़ कीजिए, यह नंबर हमारे रिकॉर्ड में नहीं है। नमस्ते।",
        "locked": "बहुत ग़लत कोशिशें हो गई हैं। हेल्पलाइन पंद्रह मिनट के लिए बंद है। दुकान वाले आपकी मदद कर सकते हैं। नमस्ते।",
        "setup_code": "नमस्ते। मालिक से मिला छह अंक का सेटअप कोड डालिए, फिर हैश दबाइए।",
        "wrong_code_2": "यह कोड सही नहीं है, दोबारा कोशिश कीजिए। आपके पास दो कोशिशें बाकी हैं।",
        "wrong_code_1": "यह कोड सही नहीं है, दोबारा कोशिश कीजिए। आपके पास एक कोशिश बाकी है।",
        "new_pin": "अब अपने लिए चार अंक का नया पिन डालिए, फिर हैश दबाइए।",
        "repeat_pin": "वही चार अंक का पिन एक बार फिर डालिए, फिर हैश दबाइए।",
        "pin_mismatch": "दोनों पिन एक जैसे नहीं थे।",
        "pin_length": "पिन चार अंक का होना चाहिए।",
        "pin_saved": "आपका पिन बन गया है।",
        "enter_pin": "अपना चार अंक का पिन डालिए, फिर हैश दबाइए।",
        "wrong_pin_2": "यह पिन सही नहीं है, दोबारा कोशिश कीजिए। आपके पास दो कोशिशें बाकी हैं।",
        "wrong_pin_1": "यह पिन सही नहीं है, दोबारा कोशिश कीजिए। आपके पास एक कोशिश बाकी है।",
        "welcome": "नमस्ते {name} जी।",
        "callback_saved": "दुकान से आपको फ़ोन करने का अनुरोध दर्ज हो गया है।",
        "menu": "दुकान से फ़ोन चाहते हैं तो छह दबाइए। खुले काम सुनने के लिए एक दबाइए। बाकी पैसा सुनने के लिए दो। काम तैयार है बताने के लिए तीन। पर्ची पक्की करने के लिए चार। मदद के लिए नौ। फिर से सुनने के लिए शून्य।",
        "jobs_none": "अभी आपके पास कोई खुला काम नहीं है।",
        "jobs_count": "आपके पास {count} काम खुले हैं।",
        "job_line": "जॉब {job_no}, {item}, {weight} ग्राम, तारीख {due}।",
        "dues_none": "अभी आपका कोई पैसा बाकी नहीं है।",
        "dues_total": "आपका कुल {total} रुपये बाकी है।",
        "dues_job": "जॉब {job_no} का {owed} रुपये।",
        "none_ready": "अभी कोई ऐसा काम नहीं है जिसे तैयार बताया जा सके।",
        "none_parchi": "अभी कोई पर्ची पक्की करने के लिए बाकी नहीं है।",
        "pick_ready": "जिस काम का नंबर बताना है, वह नंबर दबाकर हैश दबाइए। मिटाने के लिए स्टार दबाइए।",
        "pick_parchi": "जिस पर्ची का नंबर पक्का करना है, वह नंबर दबाकर हैश दबाइए। मिटाने के लिए स्टार दबाइए।",
        "job_not_found": "यह जॉब नंबर सही नहीं है।",
        "readback_ready": "जॉब {job_no}, {item}, {weight} ग्राम। तैयार बताने के लिए एक दबाइए, रद्द करने के लिए दो।",
        "readback_parchi": "जॉब {job_no}, {item}, {weight} ग्राम सोना। पर्ची पक्की करने के लिए एक दबाइए, रद्द करने के लिए दो।",
        "done_ready": "जॉब {job_no} तैयार लिख लिया, मालिक को बता दिया।",
        "done_parchi": "जॉब {job_no} की पर्ची पक्की हो गई। धन्यवाद।",
        "already_done": "यह पहले ही हो चुका है।",
        "not_eligible": "अभी यह नहीं हो सकता।",
        "changed": "पर्ची बदल गई है। कृपया फिर से सुनिए।",
        "cancelled": "ठीक है, रद्द किया।",
        "invalid": "यह बटन सही नहीं है।",
        "goodbye": "कोई जवाब नहीं मिला। धन्यवाद, नमस्ते।",
    },
    "en": {
        "carrier_code": "Enter the four digit call code from the practice page, then press hash.",
        "carrier_code_accepted": "Call code accepted. Wait for the separate PIN instructions.",
        "carrier_code_denied": "The call code could not be verified. Goodbye.",
        "carrier_callback": "This is your requested practice callback. Wait for the PIN instructions.",
        "unknown_caller": "Sorry, this number is not in our records. Goodbye.",
        "locked": "There have been too many wrong tries. The helpline is closed for fifteen minutes. The shop can help you. Goodbye.",
        "setup_code": "Hello. Please press the six digit setup code the owner gave you, then the hash key.",
        "wrong_code_2": "That code is not right, please try again. You have two tries left.",
        "wrong_code_1": "That code is not right, please try again. You have one try left.",
        "new_pin": "Now press a new four digit PIN for yourself, then the hash key.",
        "repeat_pin": "Press the same four digit PIN once more, then the hash key.",
        "pin_mismatch": "The two PINs did not match.",
        "pin_length": "The PIN must be four digits.",
        "pin_saved": "Your PIN is set.",
        "enter_pin": "Please press your four digit PIN, then the hash key.",
        "wrong_pin_2": "That PIN is not right, please try again. You have two tries left.",
        "wrong_pin_1": "That PIN is not right, please try again. You have one try left.",
        "welcome": "Namaste {name} ji.",
        "callback_saved": "Your request for a call back from the shop has been recorded.",
        "menu": "For a call back from the shop, press 6. For open jobs, press 1. For dues, press 2. To mark a job ready, press 3. To confirm a parchi, press 4. For the assistant, press 9. To repeat, press 0.",
        "jobs_none": "You have no open jobs right now.",
        "jobs_count": "You have {count} open jobs.",
        "job_line": "Job {job_no}, {item}, {weight} grams, due {due}.",
        "dues_none": "Nothing is owed to you right now.",
        "dues_total": "In total, {total} rupees is owed to you.",
        "dues_job": "Job {job_no}: {owed} rupees.",
        "none_ready": "There is no job you can mark ready right now.",
        "none_parchi": "There is no parchi waiting for your confirmation.",
        "pick_ready": "Press the job number, then the hash key. Press star to clear.",
        "pick_parchi": "Press the number of the parchi, then the hash key. Press star to clear.",
        "job_not_found": "That job number is not right.",
        "readback_ready": "Job {job_no}, {item}, {weight} grams. Press 1 to mark it ready, 2 to cancel.",
        "readback_parchi": "Job {job_no}, {item}, {weight} grams of gold. Press 1 to confirm the parchi, 2 to cancel.",
        "done_ready": "Job {job_no} is marked ready. The owner has been told.",
        "done_parchi": "The parchi for job {job_no} is confirmed. Thank you.",
        "already_done": "That was already done.",
        "not_eligible": "That cannot be done right now.",
        "changed": "The parchi has changed. Please hear it again.",
        "cancelled": "Alright, cancelled.",
        "invalid": "That key is not valid.",
        "goodbye": "We did not hear from you. Thank you, goodbye.",
    },
}


# Telugu and Kannada, plus the language-menu lines for all four languages.
PROMPTS["te"], PROMPTS["kn"] = TE, KN
for _lang, _lines in LANGUAGE_LINES.items():
    PROMPTS[_lang].update(_lines)
    PROMPTS[_lang].update(ACTION_LINES[_lang])

PROMPTS["hi"].update({
    "carrier_code": "अभ्यास पेज का चार अंकों का कॉल कोड डालें, फिर हैश दबाएँ।",
    "carrier_code_accepted": "कॉल कोड स्वीकार हुआ। अलग पिन के निर्देश का इंतज़ार करें।",
    "carrier_code_denied": "कॉल कोड की पुष्टि नहीं हुई। नमस्ते।",
    "carrier_callback": "यह आपके अनुरोध पर अभ्यास कॉल है। पिन के निर्देश का इंतज़ार करें।",
})
PROMPTS["kn"].update({
    "carrier_code": "ಅಭ್ಯಾಸ ಪುಟದಲ್ಲಿರುವ ನಾಲ್ಕು ಅಂಕಿಯ ಕರೆ ಕೋಡ್ ನಮೂದಿಸಿ, ನಂತರ ಹ್ಯಾಶ್ ಒತ್ತಿ।",
    "carrier_code_accepted": "ಕರೆ ಕೋಡ್ ಸ್ವೀಕರಿಸಲಾಗಿದೆ. ಪ್ರತ್ಯೇಕ ಪಿನ್ ಸೂಚನೆಗಾಗಿ ಕಾಯಿರಿ।",
    "carrier_code_denied": "ಕರೆ ಕೋಡ್ ಪರಿಶೀಲಿಸಲು ಸಾಧ್ಯವಾಗಲಿಲ್ಲ. ನಮಸ್ಕಾರ।",
    "carrier_callback": "ಇದು ನೀವು ಕೋರಿದ ಅಭ್ಯಾಸ ಕರೆ. ಪಿನ್ ಸೂಚನೆಗಾಗಿ ಕಾಯಿರಿ।",
})
PROMPTS["te"].update({
    "carrier_code": "సాధన పేజీలోని నాలుగు అంకెల కాల్ కోడ్ నమోదు చేసి హ్యాష్ నొక్కండి.",
    "carrier_code_accepted": "కాల్ కోడ్ స్వీకరించాం. వేరుగా ఇచ్చే పిన్ సూచన కోసం వేచి ఉండండి.",
    "carrier_code_denied": "కాల్ కోడ్ ధృవీకరించలేకపోయాం. నమస్కారం.",
    "carrier_callback": "ఇది మీరు కోరిన సాధన కాల్. పిన్ సూచన కోసం వేచి ఉండండి.",
})


def norm_lang(lang: str | None) -> str:
    return lang if lang in PROMPTS else "en"


def _fields(template: str) -> set[str]:
    return {f for _, f, _, _ in Formatter().parse(template) if f}


def render(key: str, vars: dict | None, lang: str | None) -> str:
    lang = norm_lang(lang)
    v = dict(vars or {})
    if "due" in v:
        v["due"] = fmt_date(v["due"], lang)
    if "total_paise" in v:
        v["total"] = spoken_rupees(v["total_paise"])
    if "owed_paise" in v:
        v["owed"] = rate_rupees(v["owed_paise"])
    return PROMPTS[lang][key].format(**v)


class Audio(bytes):
    """Prompt audio that remembers where it came from ("cached" or "live_sarvam"), for the call trace."""

    source: str = "cached"

    def __new__(cls, data: bytes, source: str):
        obj = super().__new__(cls, data)
        obj.source = source
        return obj


def _path(ctx, text: str, lang: str, cache_dir: Path | None) -> Path:
    base = cache_dir or Path(ctx.settings.storage_dir) / "helpline_prompts"
    return base / (hashlib.sha256(f"{lang}|{text}".encode()).hexdigest() + ".ulaw")


def get_audio(ctx, key: str, vars: dict | None, lang: str | None, *, cache_dir: Path | None = None) -> bytes | None:
    """8 kHz mu-law for one prompt, from the cache or from Sarvam; None when speech is unavailable."""
    lang = norm_lang(lang)
    text = render(key, vars, lang)
    path = _path(ctx, text, lang, cache_dir)
    try:
        return Audio(path.read_bytes(), "cached")
    except OSError:
        pass
    try:
        pcm, rate = wav_unwrap(ctx.sarvam.synthesize(text, language=lang, sample_rate=8000))
    except (SpeechUnavailable, ValueError, EOFError) as exc:
        log.warning("prompt audio unavailable: %s", exc.__class__.__name__)
        return None
    audio = pcm16_to_ulaw(resample(pcm, rate, 8000))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(audio)
    return Audio(audio, "live_sarvam")


def static_keys(lang: str) -> list[str]:
    """Prompts with no placeholders: safe to pre-generate."""
    return [k for k, tpl in PROMPTS[lang].items() if not _fields(tpl)]
