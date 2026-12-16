"""Words the karigar and the owner read or hear, per language.

Language is a setting on each person, so adding Bengali or Kannada means adding a block here,
not new code. Every Hindi line must be checked by a native speaker before a pilot.
"""

from __future__ import annotations

from datetime import date

from app.domain.units import format_mg, format_paise
from app.i18n_indic_messages import KN, OWNER_KN, OWNER_TE, TE

SUPPORTED = ("en", "hi", "kn", "te")
FALLBACK = "en"

MONTHS = {
    "hi": ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"],
    "en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
    "te": ["జనవరి", "ఫిబ్రవరి", "మార్చి", "ఏప్రిల్", "మే", "జూన్", "జూలై", "ఆగస్టు", "సెప్టెంబర్", "అక్టోబర్", "నవంబర్", "డిసెంబర్"],
    "kn": ["ಜನವರಿ", "ಫೆಬ್ರವರಿ", "ಮಾರ್ಚ್", "ಏಪ್ರಿಲ್", "ಮೇ", "ಜೂನ್", "ಜುಲೈ", "ಆಗಸ್ಟ್", "ಸೆಪ್ಟೆಂಬರ್", "ಅಕ್ಟೋಬರ್", "ನವೆಂಬರ್", "ಡಿಸೆಂಬರ್"],
}

ITEM_NAMES = {
    "hi": {
        "haar": "हार",
        "kangan": "कंगन",
        "jhumka": "झुमका",
        "anguthi": "अंगूठी",
        "chain": "चेन",
        "mangalsutra": "मंगलसूत्र",
        "payal": "पायल",
        "pendant": "पेंडेंट",
        "bracelet": "ब्रेसलेट",
        "nath": "नथ",
        "tops": "टॉप्स",
    },
    "en": {
        "haar": "Necklace (haar)",
        "kangan": "Bangle (kangan)",
        "jhumka": "Earrings (jhumka)",
        "anguthi": "Ring (anguthi)",
        "chain": "Chain",
        "mangalsutra": "Mangalsutra",
        "payal": "Anklet (payal)",
        "pendant": "Pendant",
        "bracelet": "Bracelet",
        "nath": "Nose ring (nath)",
        "tops": "Tops",
    },
    "te": {
        "haar": "హారం",
        "kangan": "గాజులు",
        "jhumka": "జూకాలు",
        "anguthi": "ఉంగరం",
        "chain": "చైన్",
        "mangalsutra": "మంగళసూత్రం",
        "payal": "పట్టీలు",
        "pendant": "పెండెంట్",
        "bracelet": "బ్రేస్‌లెట్",
        "nath": "ముక్కుపుడక",
        "tops": "కమ్మలు",
    },
    "kn": {
        "haar": "ಹಾರ",
        "kangan": "ಬಳೆ",
        "jhumka": "ಜುಮುಕಿ",
        "anguthi": "ಉಂಗುರ",
        "chain": "ಚೈನ್",
        "mangalsutra": "ಮಂಗಳಸೂತ್ರ",
        "payal": "ಕಾಲುಗೆಜ್ಜೆ",
        "pendant": "ಪೆಂಡೆಂಟ್",
        "bracelet": "ಬ್ರೇಸ್ಲೆಟ್",
        "nath": "ಮೂಗುತಿ",
        "tops": "ಓಲೆ",
    },
}

T: dict[str, dict[str, str]] = {
    "hi": {
        "parchi_title": "🧾 डिजिटल पर्ची · {shop}",
        "parchi_title_corrected": "🧾 सुधरी हुई पर्ची · {shop}",
        "parchi_title_top_up": "🧾 और सोना दिया · {shop}",
        "parchi_body": (
            "जॉब #{job_no} · {item}\n"
            "सोना: {gross} · {karat}K ({fineness})\n"
            "शुद्ध सोना: {fine}\n"
            "वेस्टेज: {wastage}% (ज़्यादा से ज़्यादा {wastage_mg})\n"
            "मज़दूरी: {labour}\n"
            "वापसी की तारीख: {due}"
        ),
        "parchi_top_up_line": "इस बार दिया: {gross} · कुल: {total}",
        "parchi_footer": "पर्ची देखें: {link}\nरसीद कोड: {code}",
        "btn_confirm": "✅ सही है",
        "btn_dispute": "⚠️ कुछ गलत है",
        "confirm_ack": "✅ पक्का हो गया। जॉब #{job_no} अब आपके और {shop} दोनों के रिकॉर्ड में है।\nरसीद कोड: {code}",
        "already_confirmed": "यह पर्ची पहले ही पक्की हो चुकी है। रसीद कोड: {code}",
        "stale_parchi": "यह पर्ची बदल चुकी है। नई पर्ची देखें: {link}",
        "dispute_prompt": "बताइए क्या गलत है। एक वॉइस नोट भेजिए या लिखकर भेजिए।",
        "dispute_ack": "आपकी बात मालिक तक पहुँच गई: “{text}”\nसुधार होते ही नई पर्ची आएगी।\nरसीद कोड: {code}",
        "reminder_unconfirmed": "याद दिला रहे हैं: जॉब #{job_no} ({item}, {gross}) की पर्ची अभी पक्की नहीं हुई है।",
        "settlement_title": "🧮 हिसाब · जॉब #{job_no}",
        "settlement_body": (
            "दिया: {issued} · वापस आया: {returned}\n"
            "तय वेस्टेज: {agreed} · असली कमी: {actual}\n"
            "{excess_line}\n"
            "फ़ैसला: {decision}\n"
            "आपकी मज़दूरी: {owed}\n"
            "सोने का भाव: ₹{rate}/g ({rate_source}, {rate_date})"
        ),
        "excess_line_red": "तय से ज़्यादा कमी: {excess} ({value})",
        "excess_line_ok": "कमी तय वेस्टेज के अंदर है ✅",
        "btn_approve": "✅ मंज़ूर है",
        "btn_disagree": "⚠️ सहमत नहीं",
        "decision_absorb": "फ़र्क दुकान उठाएगी",
        "decision_gold_back": "आप {gold} सोना वापस देंगे",
        "decision_adjust_pay": "मज़दूरी में से {amount} कटेगा",
        "settlement_ack": "✅ हिसाब पक्का हो गया। आपको {owed} मिलना है।\nरसीद कोड: {code}",
        "settlement_dispute_prompt": "बताइए हिसाब में क्या गलत लगा। वॉइस नोट या लिखकर भेजिए।",
        "settlement_dispute_ack": "आपकी बात मालिक तक पहुँच गई: “{text}”\nरसीद कोड: {code}",
        "payment_receipt": "💸 भुगतान दर्ज हुआ: {amount} ({method}), {date}\nअब बाकी: {owed}\nरसीद कोड: {code}",
        "btn_not_received": "⚠️ नहीं मिला",
        "payment_dispute_ack": "आपकी बात दर्ज हो गई। मालिक को बता दिया है।\nरसीद कोड: {code}",
        "due_changed": "📅 जॉब #{job_no} की नई वापसी तारीख: {due}\nरसीद कोड: {code}",
        "cmd_jobs_none": "अभी आपके पास कोई खुला काम नहीं है।",
        "cmd_jobs_head": "आपके खुले काम:",
        "cmd_jobs_line": "• #{job_no} {item}: {held} आपके पास, वापसी {due}",
        "cmd_dues_none": "अभी आपका कोई पैसा बाकी नहीं है।",
        "cmd_dues": "आपका बाकी पैसा: {total}\n{lines}",
        "cmd_dues_line": "• #{job_no}: {owed}",
        "cmd_record": "आपका काम का रिकॉर्ड (7 दिन तक खुलेगा): {link}\nबंद करने के लिए “record band” लिखें।",
        "cmd_record_off": "आपके रिकॉर्ड के सारे लिंक बंद कर दिए गए।",
        "help": "नमस्ते {name} जी 🙏\n“काम” लिखें — आपके खुले काम\n“बाकी” लिखें — आपका बाकी पैसा\n“रिकॉर्ड” लिखें — काम का रिकॉर्ड",
        "fingerprint": "🔐 आज का हिसाब-फ़िंगरप्रिंट: {code} (एंट्री {seq})\nइसे संभाल कर रखें। यही आपका सबूत है।",
        "method_cash": "नकद",
        "method_upi": "UPI",
        "method_bank": "बैंक",
        "method_other": "अन्य",
        "demo_tag": "डेमो · नकली डेटा",
        "unknown_number": "माफ़ कीजिए, यह नंबर हमारे रिकॉर्ड में नहीं है।",
    },
    "en": {
        "parchi_title": "🧾 Digital parchi · {shop}",
        "parchi_title_corrected": "🧾 Corrected parchi · {shop}",
        "parchi_title_top_up": "🧾 More gold issued · {shop}",
        "parchi_body": (
            "Job #{job_no} · {item}\n"
            "Gold: {gross} · {karat}K ({fineness})\n"
            "Fine gold: {fine}\n"
            "Wastage: {wastage}% (up to {wastage_mg})\n"
            "Labour: {labour}\n"
            "Due back: {due}"
        ),
        "parchi_top_up_line": "Issued now: {gross} · total: {total}",
        "parchi_footer": "View parchi: {link}\nReceipt code: {code}",
        "btn_confirm": "✅ Correct",
        "btn_dispute": "⚠️ Something's wrong",
        "confirm_ack": "✅ Confirmed. Job #{job_no} is now on record for you and {shop}.\nReceipt code: {code}",
        "already_confirmed": "This parchi is already confirmed. Receipt code: {code}",
        "stale_parchi": "This parchi has changed. See the latest: {link}",
        "dispute_prompt": "Tell us what is wrong. Send a voice note or type it.",
        "dispute_ack": "Your words reached the owner: “{text}”\nA corrected parchi will follow.\nReceipt code: {code}",
        "reminder_unconfirmed": "Reminder: the parchi for job #{job_no} ({item}, {gross}) is not confirmed yet.",
        "settlement_title": "🧮 Settlement · job #{job_no}",
        "settlement_body": (
            "Issued: {issued} · came back: {returned}\n"
            "Agreed wastage: {agreed} · actual loss: {actual}\n"
            "{excess_line}\n"
            "Decision: {decision}\n"
            "Your labour: {owed}\n"
            "Gold rate: ₹{rate}/g ({rate_source}, {rate_date})"
        ),
        "excess_line_red": "Loss above agreed: {excess} ({value})",
        "excess_line_ok": "Loss is within the agreed wastage ✅",
        "btn_approve": "✅ Approve",
        "btn_disagree": "⚠️ Disagree",
        "decision_absorb": "Shop absorbs the difference",
        "decision_gold_back": "You return {gold} of gold",
        "decision_adjust_pay": "{amount} adjusted against labour",
        "settlement_ack": "✅ Settled. You are owed {owed}.\nReceipt code: {code}",
        "settlement_dispute_prompt": "Tell us what looks wrong in the settlement. Voice note or text.",
        "settlement_dispute_ack": "Your words reached the owner: “{text}”\nReceipt code: {code}",
        "payment_receipt": "💸 Payment recorded: {amount} ({method}), {date}\nStill owed: {owed}\nReceipt code: {code}",
        "btn_not_received": "⚠️ Not received",
        "payment_dispute_ack": "Noted, and the owner has been told.\nReceipt code: {code}",
        "due_changed": "📅 New due date for job #{job_no}: {due}\nReceipt code: {code}",
        "cmd_jobs_none": "You have no open jobs right now.",
        "cmd_jobs_head": "Your open jobs:",
        "cmd_jobs_line": "• #{job_no} {item}: {held} with you, due {due}",
        "cmd_dues_none": "Nothing is owed to you right now.",
        "cmd_dues": "Owed to you: {total}\n{lines}",
        "cmd_dues_line": "• #{job_no}: {owed}",
        "cmd_record": "Your work record (opens for 7 days): {link}\nReply “record off” to switch it off.",
        "cmd_record_off": "All links to your record are switched off.",
        "help": "Namaste {name} 🙏\nReply “kaam” for your open jobs\n“baaki” for what you are owed\n“record” for your work record",
        "fingerprint": "🔐 Today's ledger fingerprint: {code} (entry {seq})\nKeep it. It is your proof.",
        "method_cash": "cash",
        "method_upi": "UPI",
        "method_bank": "bank",
        "method_other": "other",
        "demo_tag": "Demo · simulated data",
        "unknown_number": "Sorry, this number is not in our records.",
    },
}

OWNER_T: dict[str, dict[str, str]] = {
    "en": {
        "nudge_unpaid": "💸 {karigar}'s pay of {owed} for job #{job_no} is pending for {days} days.",
        "btn_mark_paid": "Mark paid",
        "problem": "⚠️ {karigar} reported a problem on job #{job_no}: “{text}”",
        "callback": "📞 {karigar} asked for a call back about job #{job_no}.",
        "ready": "✅ {karigar} says job #{job_no} is ready.",
        "date_request": "📅 {karigar} asked to move job #{job_no} from {old} to {new}: “{reason}”.{risk}",
        "risk": " Risk: {occasion} on {occasion_date}.",
        "dispute": "⚠️ {karigar} disputed the parchi for job #{job_no}: “{text}”",
        "settlement_dispute": "⚠️ {karigar} disagreed with the settlement for job #{job_no}: “{text}”",
        "payment_dispute": "⚠️ {karigar} says payment #{payment_no} for job #{job_no} was not received.",
        "marked_paid": "Recorded {amount} paid to {karigar} for job #{job_no}.",
        "fingerprint": "🔐 Today's ledger fingerprint: {code} (entry {seq}).",
    },
    "hi": {
        "nudge_unpaid": "💸 {karigar} की जॉब #{job_no} की मज़दूरी {owed} {days} दिन से बाकी है।",
        "btn_mark_paid": "भुगतान हो गया",
        "problem": "⚠️ {karigar} ने जॉब #{job_no} में दिक्कत बताई: “{text}”",
        "callback": "📞 {karigar} जॉब #{job_no} के बारे में आपसे बात करना चाहते हैं।",
        "ready": "✅ {karigar} ने बताया कि जॉब #{job_no} तैयार है।",
        "date_request": "📅 {karigar} जॉब #{job_no} की तारीख {old} से {new} करना चाहते हैं: “{reason}”।{risk}",
        "risk": " जोखिम: {occasion_date} को {occasion} है।",
        "dispute": "⚠️ {karigar} ने जॉब #{job_no} की पर्ची पर आपत्ति की: “{text}”",
        "settlement_dispute": "⚠️ {karigar} जॉब #{job_no} के हिसाब से सहमत नहीं: “{text}”",
        "payment_dispute": "⚠️ {karigar} कहते हैं जॉब #{job_no} का भुगतान #{payment_no} नहीं मिला।",
        "marked_paid": "{karigar} को जॉब #{job_no} के लिए {amount} दिया गया, दर्ज कर लिया।",
        "fingerprint": "🔐 आज का हिसाब-फ़िंगरप्रिंट: {code} (एंट्री {seq})।",
    },
}


T["en"].update(
    {
        "language_saved": "New messages will be in English.",
        "btn_received": "✅ I received it",
        "payment_confirm_ack": "Payment receipt confirmed.\nReceipt code: {code}",
        "due_requested": "Your request to move job #{job_no} to {due} reached the shop.",
        "due_rejected": "The shop did not approve the date change for job #{job_no}. It is still due {due}.",
        "keypad_review": "Requested a review by phone.",
    }
)
T["hi"].update(
    {
        "language_saved": "अब संदेश हिंदी में आएँगे।",
        "btn_received": "✅ पैसे मिले",
        "payment_confirm_ack": "पैसे मिलने की पुष्टि दर्ज हुई।\nरसीद कोड: {code}",
        "due_requested": "जॉब #{job_no} की तारीख {due} करने की आपकी बात दुकान तक पहुँच गई।",
        "due_rejected": "दुकान ने जॉब #{job_no} की तारीख बदलने की मंज़ूरी नहीं दी। वापसी की तारीख {due} है।",
        "keypad_review": "फ़ोन से दोबारा जाँचने को कहा।",
    }
)
T["en"].update(
    ready_ack="Job #{job_no} was marked ready.\nReceipt code: {code}",
    return_logged="Return on job #{job_no} recorded. Gold in piece {piece}, scrap {scrap}, dust {dust}.\nReceipt code: {code}",
    return_corrected="The shop corrected the return for job #{job_no} and recalculated the loss.\nReceipt code: {code}",
)
T["hi"].update(
    ready_ack="जॉब #{job_no} तैयार है, दर्ज हुआ।\nरसीद कोड: {code}",
    return_logged="जॉब #{job_no} की वापसी दर्ज हुई। गहने में सोना {piece}, बचा सोना {scrap}, धूल {dust}।\nरसीद कोड: {code}",
    return_corrected="दुकान ने जॉब #{job_no} की वापसी सुधारी और कमी फिर निकाली।\nरसीद कोड: {code}",
)
T.update(kn=KN, te=TE)
OWNER_T.update(kn=OWNER_KN, te=OWNER_TE)


def lang_of(value: str | None) -> str:
    return value if value in SUPPORTED else FALLBACK


def t(lang: str | None, key: str, **kw) -> str:
    table = T.get(lang_of(lang), T[FALLBACK])
    template = table.get(key) or T[FALLBACK][key]
    return template.format(**kw)


def owner_t(lang: str | None, key: str, **kw) -> str:
    table = OWNER_T.get(lang_of(lang), OWNER_T[FALLBACK])
    return (table.get(key) or OWNER_T[FALLBACK][key]).format(**kw)


def fmt_date(value: str | date, lang: str | None) -> str:
    d = date.fromisoformat(value) if isinstance(value, str) else value
    return f"{d.day} {MONTHS[lang if lang in MONTHS else lang_of(lang)][d.month - 1]}"


def item_name(item: str | None, lang: str | None) -> str:
    if not item:
        return "—"
    return ITEM_NAMES[lang if lang in ITEM_NAMES else lang_of(lang)].get(item, item)


def rate_rupees(paise_per_g: int) -> str:
    return format_paise(paise_per_g, exact=paise_per_g % 100 != 0).removeprefix("₹")


__all__ = ["fmt_date", "format_mg", "format_paise", "item_name", "lang_of", "owner_t", "rate_rupees", "t"]
