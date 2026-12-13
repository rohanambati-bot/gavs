"""What the agent says, and how it reads what the karigar says.

Used directly when no LLM key is configured, and as the safety net when the LLM fails or says a
number that did not come from a tool. Every line is short: a long pause or a long sentence is
what makes a phone agent feel broken.
"""

from __future__ import annotations

import re

LINES: dict[str, dict[str, str]] = {
    "hi": {
        "greet": "नमस्ते {name} जी, मैं {shop} की तरफ़ से एक ऑटोमेटेड सहायक बोल रहा हूँ। क्या मेरी बात {name} जी से हो रही है?",
        "state_due_tomorrow": "आपके पास हमारा {item} है, {weight} ग्राम, और कल {due} की तारीख है। क्या कल तक तैयार हो जाएगा?",
        "state_overdue": "आपके पास हमारा {item} है, {weight} ग्राम। इसकी तारीख {due} थी। यह कब तक तैयार होगा?",
        "state_due_on": "आपके पास हमारा {item} है, {weight} ग्राम, और इसकी तारीख {due} है। क्या तब तक तैयार हो जाएगा?",
        "state_unconfirmed": "आज आपको {item} के लिए {weight} ग्राम सोना दिया गया था। क्या आपको मिल गया, और पर्ची सही है?",
        "on_track": "बहुत बढ़िया। तो {due} को {item} पक्का। धन्यवाद, नमस्ते।",
        "ask_days": "कोई बात नहीं। कितने दिन और लगेंगे?",
        "confirm_date": "ठीक है, तो नई तारीख {new_date}। क्या यह सही है?",
        "date_proposed": "मैंने मालिक को बता दिया है, वे पुष्टि करेंगे। धन्यवाद, नमस्ते।",
        "date_risk": "मैंने मालिक को बता दिया है। यह शादी के ऑर्डर का काम है, इसलिए वे खुद पुष्टि करेंगे। धन्यवाद, नमस्ते।",
        "ask_which_date": "तो कौन सी तारीख ठीक रहेगी?",
        "ask_problem": "क्या दिक्कत है, थोड़ा बताइए?",
        "problem_logged": "मैंने मालिक को बता दिया है। क्या आप चाहेंगे कि वे आपको फ़ोन करें?",
        "callback_yes": "ठीक है, मालिक आपको फ़ोन करेंगे। धन्यवाद, नमस्ते।",
        "callback_no": "ठीक है। धन्यवाद, नमस्ते।",
        "callback": "ठीक है, मैं मालिक को बोल देता हूँ, वे आपको फ़ोन करेंगे। धन्यवाद।",
        "unclear": "माफ़ कीजिए, मैं समझ नहीं पाया। कृपया हाँ या ना में बताइए।",
        "wrong_person": "माफ़ कीजिए, हम बाद में फ़ोन करेंगे। धन्यवाद।",
        "unconfirmed_yes": "धन्यवाद। कृपया WhatsApp पर “सही है” दबाकर पर्ची पक्की कर दीजिए। नमस्ते।",
        "unconfirmed_no": "ठीक है, मैंने आपकी बात लिख ली है और मालिक को बता दिया है। धन्यवाद।",
        "in_greet": "नमस्ते {name} जी, {shop} की हिसाब लाइन में स्वागत है। मैं एक ऑटोमेटेड सहायक हूँ। आप अपना काम, बाकी पैसा या अगली तारीख पूछ सकते हैं।",
        "in_dues": "आपका कुल {total} रुपये बाकी है।",
        "in_dues_none": "अभी आपका कोई पैसा बाकी नहीं है।",
        "in_dues_job": "जॉब {job_no} का {owed} रुपये।",
        "in_jobs": "आपके पास {count} काम खुले हैं।",
        "in_jobs_none": "अभी आपके पास कोई खुला काम नहीं है।",
        "in_job_line": "{item}, {weight} ग्राम, तारीख {due}।",
        "in_gold": "आपके पास अभी कुल {weight} ग्राम सोना है।",
        "in_next": "आपकी अगली तारीख {due} है, {item} की।",
        "in_note_ask": "बताइए, मालिक को क्या कहना है?",
        "in_note_saved": "मैंने लिख लिया: “{text}”। मालिक को दिख जाएगा।",
        "in_more": "और कुछ पूछना है?",
        "in_help": "आप पूछ सकते हैं: मेरा कितना पैसा बाकी है, मेरे पास कितना काम है, या अगली तारीख कब है।",
        "bye": "धन्यवाद, नमस्ते।",
        "unknown_caller": "माफ़ कीजिए, यह नंबर हमारे रिकॉर्ड में नहीं है। नमस्ते।",
    },
    "en": {
        "greet": "Namaste {name} ji, I am an automated assistant calling for {shop}. Am I speaking with {name} ji?",
        "state_due_tomorrow": "You have our {item}, {weight} grams, due tomorrow, {due}. Will it be ready by tomorrow?",
        "state_overdue": "You have our {item}, {weight} grams. It was due on {due}. When will it be ready?",
        "state_due_on": "You have our {item}, {weight} grams, due on {due}. Will it be ready by then?",
        "state_unconfirmed": "Today you were given {weight} grams of gold for the {item}. Did you get it, and is the parchi right?",
        "on_track": "Very good. So the {item} on {due}, confirmed. Thank you, namaste.",
        "ask_days": "No problem. How many more days will it take?",
        "confirm_date": "Alright, so the new date is {new_date}. Is that right?",
        "date_proposed": "I have told the owner; he will confirm. Thank you, namaste.",
        "date_risk": "I have told the owner. This is for a wedding order, so he will confirm himself. Thank you, namaste.",
        "ask_which_date": "Which date would work then?",
        "ask_problem": "What is the problem? Please tell me a little.",
        "problem_logged": "I have told the owner. Would you like him to call you back?",
        "callback_yes": "Alright, the owner will call you. Thank you, namaste.",
        "callback_no": "Alright. Thank you, namaste.",
        "callback": "Alright, I will ask the owner to call you back. Thank you.",
        "unclear": "Sorry, I did not catch that. Please say yes or no.",
        "wrong_person": "Sorry, we will call back later. Thank you.",
        "unconfirmed_yes": "Thank you. Please tap “Correct” on WhatsApp to confirm the parchi. Namaste.",
        "unconfirmed_no": "Alright, I have noted it and told the owner. Thank you.",
        "in_greet": "Namaste {name} ji, welcome to the {shop} ledger line. I am an automated assistant. You can ask about your jobs, your dues or your next date.",
        "in_dues": "In total, {total} rupees is owed to you.",
        "in_dues_none": "Nothing is owed to you right now.",
        "in_dues_job": "Job {job_no}: {owed} rupees.",
        "in_jobs": "You have {count} open jobs.",
        "in_jobs_none": "You have no open jobs right now.",
        "in_job_line": "{item}, {weight} grams, due {due}.",
        "in_gold": "You hold {weight} grams of gold in total.",
        "in_next": "Your next date is {due}, for the {item}.",
        "in_note_ask": "Tell me, what should I tell the owner?",
        "in_note_saved": "I have written it down: “{text}”. The owner will see it.",
        "in_more": "Anything else?",
        "in_help": "You can ask: how much is owed to me, how much work do I have, or when is my next date.",
        "bye": "Thank you, namaste.",
        "unknown_caller": "Sorry, this number is not in our records. Namaste.",
    },
}

from app.agent.script_indic import LANG_CHANGED, LINES_KN, LINES_TE  # noqa: E402

LINES["te"], LINES["kn"] = LINES_TE, LINES_KN
for _lang, _text in LANG_CHANGED.items():
    LINES[_lang]["lang_changed"] = _text

_LATIN = r"(?<![a-z])(?:{})(?![a-z])"


def _rx(latin: str, native: str) -> re.Pattern[str]:
    return re.compile(_LATIN.format(latin) + "|" + native, re.I)


YES = _rx(r"haan|haa|ha|han|hanji|ji|jee|yes|yeah|yep|ok|okay|theek|thik|bilkul|sahi|ho jayega|ho jaega|ready|"
          r"taiyar|taiyaar|done|sure|mil gaya|mila",
          r"हाँ|हां|हा|जी|ठीक|बिल्कुल|सही|हो जाएगा|हो जायेगा|तैयार|मिल गया|मिला|అవును|ఔను|సరే|సరైనద|అలాగే|ఓకే|కరెక్ట్|ఖచ్చితంగా|సిద్ధం|తయారు|ಹೌದು|ಸರಿ|ಆಯ್ತು|ಓಕೆ|ಖಂಡಿತ|ಸಿದ್ಧ")
NO = _rx(r"nahi|nahin|nai|na|no|nope|mushkil|galat", r"नहीं|नही|ना|मुश्किल|गलत|కాదు|లేదు|వద్దు|ಇಲ್ಲ|ಅಲ್ಲ|ಬೇಡ")
MORE_TIME = _rx(r"din aur|aur din|lagenge|lagega|lag jayenge|time|der|late|samay|hafta|week|days|more days",
                r"दिन और|और दिन|लगेंगे|लगेगा|देर|समय|हफ्ता|हफ़्ता|రోజులు|ఆలస్యం|సమయం|ದಿನ|ತಡ|ಸಮಯ")
PROBLEM = _rx(r"problem|dikkat|dikat|pareshani|pathar|patthar|stone|stones|nag|nagina|design|toot|tut|tuta|"
              r"kharab|broke|broken|missing",
              r"दिक्कत|परेशानी|पत्थर|नग|डिज़ाइन|डिजाइन|टूट|खराब|సమస్య|ఇబ్బంది|రాయి|విరిగ|డిజైన్|ಸಮಸ್ಯೆ|ತೊಂದರೆ|ಕಲ್ಲು|ಮುರಿದ|ವಿನ್ಯಾಸ")
# A complete incident can be two words in Kannada or Telugu.
SPECIFIC_PROBLEM = _rx(r"broke|broken|missing|unclear", r"విరిగ|అర్థం కాలేదు|ಮುರಿದ|ಅರ್ಥವಾಗಲಿಲ್ಲ")
PERSON = _rx(r"seth|seth ji|malik|maalik|owner|insaan|insan|baat karni|baat karna|baat karao|call back|callback",
             r"सेठ|मालिक|बात करनी|बात करना|बात कराओ|యజమాని|సేఠ్|ಮಾಲೀಕ|ಸೇಠ್")
BYE = _rx(r"bas|bye|dhanyavaad|dhanyawad|shukriya|thanks|thank you|nothing|kuch nahi",
          r"बस|धन्यवाद|शुक्रिया|कुछ नहीं|ధన్యవాద|చాలు|ಧನ್ಯವಾದ|ಸಾಕು")
DUES = _rx(r"paisa|paise|baaki|baki|kitna|payment|majoori|mazdoori|dues|owed|money",
           r"पैसा|पैसे|बाकी|बाक़ी|कितना|मज़दूरी|मजदूरी|भुगतान|డబ్బు|బాకీ|కూలి|ఎంత|ಹಣ|ಬಾಕಿ|ಕೂಲಿ|ಎಷ್ಟು")
JOBS = _rx(r"kaam|kam|jobs?|kitne|work", r"काम|जॉब|పని|జాబ్|ಕೆಲಸ|ಜಾಬ್")
GOLD = _rx(r"sona|gold", r"सोना|బంగార|ಚಿನ್ನ")
NEXT = _rx(r"tareekh|tarikh|date|kab|next|agli", r"तारीख|कब|अगली|తర్వాతి|తేదీ|ఎప్పుడు|ಮುಂದಿನ|ದಿನಾಂಕ|ಯಾವಾಗ")
NOTE = _rx(r"bol do|bol dena|keh do|kehna|bata do|batana|note|likh lo|likho|de dunga|de doonga|aa jaunga|message|"
           r"tell",
           r"बोल दो|बोल देना|कह दो|बता दो|लिख लो|दे दूँगा|दे दूंगा|आ जाऊँगा|संदेश|చెప్పండి|చెప్పు|ಹೇಳಿ|ತಿಳಿಸಿ")


def line(lang: str, key: str, **kw) -> str:
    table = LINES.get(lang, LINES["en"])
    return (table.get(key) or LINES["en"][key]).format(**kw)


def spoken_weight(mg: int) -> str:
    """Say 62400 mg as '62.4' (phone speech reads fewer trailing zeros more naturally)."""
    g, rem = divmod(mg, 1000)
    if rem == 0:
        return str(g)
    return f"{g}.{rem:03d}".rstrip("0")


def spoken_rupees(paise: int) -> str:
    from app.domain.units import format_paise

    return format_paise(paise).removeprefix("₹")
