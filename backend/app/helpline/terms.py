"""Exact amendment read-backs for PIN-authenticated keypad decisions."""

from app.domain.units import format_mg, format_paise
from app.i18n import item_name
from app.services.views import _term_change_view

FIELDS = ("gross_mg", "piece_mg", "stones_mg", "scrap_mg", "dust_mg", "dust_recovered_fine_mg",
          "labour_paise", "wastage_bp", "karat", "fineness", "item", "due_date")
LINES = {
    "en": {
        "fields": ("Issued gold", "Piece", "Stones", "Scrap", "Dust", "Recovered fine gold", "Labour",
                   "Wastage", "Karat", "Fineness", "Item", "Due date"),
        "types": {"correction": "Correction", "top_up": "Additional gold handover", "due_date": "Deadline change"},
        "pair": "{field}. Existing: {old}. Proposed: {new}.",
        "gram": "grams", "rupee": "rupees", "null": "not yet refined", "none": "none",
        "total": "Total issued gold",
    },
    "hi": {
        "fields": ("दिया सोना", "गहना", "पत्थर", "कतरन", "धूल", "धूल से निकला शुद्ध सोना", "मज़दूरी",
                   "वेस्टेज", "कैरेट", "शुद्धता", "चीज़", "तारीख़"),
        "types": {"correction": "सुधार", "top_up": "अतिरिक्त सोने की सुपुर्दगी", "due_date": "तारीख़ में बदलाव"},
        "pair": "{field}। अभी: {old}। प्रस्ताव: {new}।",
        "gram": "ग्राम", "rupee": "रुपये", "null": "अभी शोधन नहीं हुआ", "none": "कोई नहीं",
        "total": "कुल दिया सोना",
    },
    "kn": {
        "fields": ("ಕೊಟ್ಟ ಚಿನ್ನ", "ಆಭರಣ", "ಕಲ್ಲು", "ತುಣುಕು", "ಧೂಳು", "ಮರಳಿ ಪಡೆದ ಶುದ್ಧ ಚಿನ್ನ", "ಕೂಲಿ",
                   "ವೇಸ್ಟೇಜ್", "ಕ್ಯಾರೆಟ್", "ಶುದ್ಧತೆ", "ವಸ್ತು", "ಗಡುವು"),
        "types": {"correction": "ತಿದ್ದುಪಡಿ", "top_up": "ಹೆಚ್ಚುವರಿ ಚಿನ್ನದ ಹಸ್ತಾಂತರ", "due_date": "ಗಡುವು ಬದಲಾವಣೆ"},
        "pair": "{field}. ಈಗ: {old}. ಪ್ರಸ್ತಾವಿತ: {new}.",
        "gram": "ಗ್ರಾಂ", "rupee": "ರೂಪಾಯಿ", "null": "ಇನ್ನೂ ಶುದ್ಧೀಕರಿಸಿಲ್ಲ", "none": "ಯಾವುದೂ ಇಲ್ಲ",
        "total": "ಒಟ್ಟು ಕೊಟ್ಟ ಚಿನ್ನ",
    },
    "te": {
        "fields": ("ఇచ్చిన బంగారం", "నగ", "రాళ్లు", "తునకలు", "ధూళి", "తిరిగి వచ్చిన శుద్ధ బంగారం", "కూలి",
                   "వేస్టేజ్", "క్యారెట్", "శుద్ధత", "వస్తువు", "గడువు"),
        "types": {"correction": "సవరణ", "top_up": "అదనపు బంగారం అప్పగింత", "due_date": "గడువు మార్పు"},
        "pair": "{field}. ప్రస్తుతం: {old}. ప్రతిపాదన: {new}.",
        "gram": "గ్రాములు", "rupee": "రూపాయలు", "null": "ఇంకా శుద్ధి చేయలేదు", "none": "ఏమీ లేదు",
        "total": "మొత్తం ఇచ్చిన బంగారం",
    },
}


def terms_readback(change: dict, lang: str) -> str | None:
    """Incomplete or unknown replacement terms cannot become an approval prompt."""
    lang = lang if lang in LINES else "en"
    words = LINES[lang]
    labels = dict(zip(FIELDS, words["fields"], strict=True))
    payload, kind = change["payload"], change["kind"]

    def value(field, number):
        if number is None:
            return words["null"] if field == "dust_recovered_fine_mg" else words["none"]
        if field.endswith("_mg"):
            return f"{format_mg(number, unit=False)} {words['gram']}"
        if field == "labour_paise":
            return f"{format_paise(number, exact=True)} {words['rupee']}"
        if field == "wastage_bp":
            return f"{number // 100}.{number % 100:02d}%"
        if field == "item":
            return item_name(number, lang)
        return str(number) + ("‰" if field == "fineness" else "")

    if kind == "correction":
        before = _term_change_view(change)["before"]
        changes = payload.get("changes", {})
        if not changes or any(key not in before or key not in labels for key in changes):
            return None
        pairs = [(labels[key], key, before[key], new) for key, new in changes.items()]
    elif kind == "due_date":
        pairs = [(labels["due_date"], "due_date", payload["old_date"], payload["new_date"])]
    elif kind == "top_up":
        total = sum(row["gross_mg"] for row in change["basis"]["issues"])
        pairs = [(labels["gross_mg"], "gross_mg", 0, payload["gross_mg"]),
                 (words["total"], "gross_mg", total, total + payload["gross_mg"]),
                 (labels["fineness"], "fineness", None, payload["fineness"])]
    else:
        return None
    return words["types"][kind] + ". " + " ".join(
        words["pair"].format(field=label, old=value(field, old), new=value(field, new))
        for label, field, old, new in pairs)
