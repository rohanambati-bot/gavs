"""Rule-based reader for a job spoken at the counter.

"Ramesh ko 62.4 gram 22 carat diya, 8% wastage, 5 tareekh tak" -> karigar, weight, karat,
wastage, due date. It is the fallback when no LLM key is configured, and the safety net when
the LLM's JSON is missing a field. It handles Latin Hinglish and Devanagari, and Devanagari
digits. It only pre-fills the form; the owner always checks and taps Issue.
"""

from __future__ import annotations

import calendar
import difflib
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta

from .units import normalise_digits

ITEMS: dict[str, tuple[str, ...]] = {
    "haar": ("haar", "har", "necklace", "हार", "नेकलेस"),
    "kangan": ("kangan", "kada", "bangle", "bangles", "chudi", "कंगन", "कड़ा", "चूड़ी"),
    "jhumka": ("jhumka", "jhumki", "earring", "earrings", "झुमका", "झुमकी"),
    "anguthi": ("anguthi", "angoothi", "ring", "अंगूठी"),
    "chain": ("chain", "chen", "चेन"),
    "mangalsutra": ("mangalsutra", "मंगलसूत्र"),
    "payal": ("payal", "anklet", "पायल"),
    "pendant": ("pendant", "locket", "लॉकेट", "पेंडेंट"),
    "bracelet": ("bracelet", "ब्रेसलेट"),
    "nath": ("nath", "नथ"),
    "tops": ("tops", "टॉप्स"),
}

MONTHS = {
    "jan": 1, "january": 1, "जनवरी": 1, "feb": 2, "february": 2, "फरवरी": 2, "mar": 3, "march": 3,
    "मार्च": 3, "apr": 4, "april": 4, "अप्रैल": 4, "may": 5, "मई": 5, "jun": 6, "june": 6, "जून": 6,
    "jul": 7, "july": 7, "जुलाई": 7, "aug": 8, "august": 8, "अगस्त": 8, "sep": 9, "sept": 9,
    "september": 9, "सितंबर": 9, "oct": 10, "october": 10, "अक्टूबर": 10, "nov": 11, "november": 11,
    "नवंबर": 11, "dec": 12, "december": 12, "दिसंबर": 12,
}

NUMBER_WORDS = {
    "ek": 1, "एक": 1, "do": 2, "दो": 2, "teen": 3, "तीन": 3, "char": 4, "chaar": 4, "चार": 4,
    "paanch": 5, "panch": 5, "पांच": 5, "पाँच": 5, "chhe": 6, "che": 6, "छह": 6, "छः": 6, "saat": 7,
    "सात": 7, "aath": 8, "आठ": 8, "nau": 9, "नौ": 9, "das": 10, "दस": 10, "pandrah": 15, "पंद्रह": 15,
    "bees": 20, "बीस": 20,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "fifteen": 15, "twenty": 20,
    # Telugu and Kannada, enough for "two more days"
    "ఒకటి": 1, "రెండు": 2, "మూడు": 3, "నాలుగు": 4, "ఐదు": 5, "ఆరు": 6, "ఏడు": 7,
    "ಒಂದು": 1, "ಎರಡು": 2, "ಮೂರು": 3, "ನಾಲ್ಕು": 4, "ಐದು": 5, "ಆರು": 6, "ಏಳು": 7,
}

_NUM = r"(\d+(?:\.\d+)?)"
_WEIGHT_RE = re.compile(_NUM + r"\s*(?:grams?|gm|gms|g|ग्राम|ग्रा)\b", re.I)
_KARAT_RE = re.compile(r"(\d{2})\s*(?:k|kt|karat|carat|caret|ct|कैरेट|कैरट|केरेट)\b", re.I)
_WASTAGE_RE = re.compile(
    _NUM + r"\s*(?:%|percent|pratishat|प्रतिशत|टका|taka)?\s*(?:ka\s+|की\s+|ki\s+)?"
    r"(?:wastage|westage|wastej|ghat|ghatt|घट|वेस्टेज|वेस्टेज)", re.I)
_WASTAGE_AFTER_RE = re.compile(
    r"(?:wastage|westage|wastej|ghat|घट|वेस्टेज)\s*(?:of\s+|ka\s+|की\s+)?" + _NUM + r"\s*(?:%|percent|प्रतिशत)?",
    re.I)
_PERCENT_RE = re.compile(_NUM + r"\s*(?:%|percent|pratishat|प्रतिशत)", re.I)
_DAY_RE = re.compile(r"(\d{1,2})\s*(?:tareekh|tarikh|tarik|tareek|date|tarekh|तारीख|तारीक|ता\.?)\s*(?:tak|तक)?", re.I)
_DAY_MONTH_RE = re.compile(r"(\d{1,2})\s*(?:st|nd|rd|th)?\s+([a-zA-Zऀ-ॿ]+)", re.I)
_IN_DAYS_RE = re.compile(r"(\d+|[a-zA-Zऀ-ॿ]+)\s*(?:din|दिन|days?)\s*(?:mein|me|में|baad|बाद|tak|तक)?", re.I)
_HONORIFICS = (r"(?:ji|bhai|bhaiya|da|dada|sahab|saab|seth|kaka|chacha|"
               r"जी|भाई|भैया|दा|दादा|साहब|सेठ|काका|चाचा)")
_NAME_RE = re.compile(r"([A-Za-zऀ-ॿ]+)(?:\s+" + _HONORIFICS + r")?\s+(?:ko|को)(?![A-Za-zऀ-ॿ])", re.I)
_STOPWORDS = frozenset({"ko", "को", "ka", "ki", "ke", "diya", "dena", "gram", "carat", "tak", "aaj", "liye",
                        "wastage", "ji", "bhai", "da", "sahab", "seth", "tareekh", "din", "mein", "aur"})
_LABOUR_RE = re.compile(r"(?:majoori|majdoori|mazdoori|labour|labor|making|मजदूरी|मज़दूरी)\s*(?:₹|rs\.?|rupaye)?\s*"
                        + r"(\d[\d,]*)", re.I)


@dataclass
class ParsedJob:
    karigar_name: str | None = None
    karigar_id: str | None = None
    item: str | None = None
    weight_g: str | None = None  # kept as text so it converts to mg exactly
    karat: int | None = None
    wastage_pct: str | None = None
    due_date: str | None = None
    labour_rupees: str | None = None
    missing: list[str] = field(default_factory=list)
    source: str = "rules"
    # Fields the AI and the rule parser read differently: left blank for the owner to fill.
    conflicts: list[str] = field(default_factory=list)
    # Fields only the AI heard (the rules could not confirm them): shown with "please check".
    check: list[str] = field(default_factory=list)


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    return normalise_digits(text).lower()


def _next_day_of_month(day: int, today: date) -> date | None:
    """'5 tareekh' means the next 5th on or after today (this month, or next month)."""
    if not 1 <= day <= 31:
        return None
    y, m = today.year, today.month
    for _ in range(3):
        last = calendar.monthrange(y, m)[1]
        if day <= last:
            candidate = date(y, m, day)
            if candidate >= today:
                return candidate
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return None


def parse_due_date(text: str, today: date) -> date | None:
    t = _fold(text)
    if re.search(r"\b(kal|कल|tomorrow)\b", t) and not re.search(r"parson|परसों", t):
        return today + timedelta(days=1)
    if re.search(r"parson|परसों|day after tomorrow", t):
        return today + timedelta(days=2)
    m = _DAY_MONTH_RE.search(t)
    if m and m.group(2) in MONTHS:
        day, month = int(m.group(1)), MONTHS[m.group(2)]
        year = today.year if (month, day) >= (today.month, today.day) else today.year + 1
        try:
            return date(year, month, day)
        except ValueError:
            return None
    m = _DAY_RE.search(t)
    if m:
        return _next_day_of_month(int(m.group(1)), today)
    m = _IN_DAYS_RE.search(t)
    if m:
        raw = m.group(1)
        n = int(raw) if raw.isdigit() else NUMBER_WORDS.get(raw)
        if n:
            return today + timedelta(days=n)
    if re.search(r"(agle|अगले)\s*(hafte|हफ्ते|week)", t):
        return today + timedelta(days=7)
    return None


def parse_extra_days(text: str) -> int | None:
    """'do din aur lagenge' -> 2. Used by the call agent when a karigar asks for more time."""
    t = _fold(text)
    m = re.search(r"(\d+|[a-zA-Zऀ-ॿ\u0c00-\u0c7f\u0c80-\u0cff]+)\s*(?:more\s+|extra\s+)?"
                  r"(?:din|दिन|days?|రోజులు|రోజు|ದಿನಗಳು|ದಿನ)\s*(?:aur|और|more|extra|zyada|ज्यादा)?", t)
    if m:
        raw = m.group(1)
        n = int(raw) if raw.isdigit() else NUMBER_WORDS.get(raw)
        if n and 0 < n <= 60:
            return n
    if re.search(r"(ek|एक)?\s*(hafta|हफ्ता|week)", t):
        return 7
    return None


def match_karigar(spoken: str, karigars: list[dict]) -> dict | None:
    """Fuzzy match a spoken name against the shop's karigars (Latin and local-script names)."""
    if not spoken:
        return None
    s = _fold(spoken)
    best, best_score = None, 0.0
    for k in karigars:
        for candidate in filter(None, (k.get("name"), k.get("name_local"))):
            c = _fold(candidate)
            first = c.split()[0] if c.split() else c
            score = max(difflib.SequenceMatcher(None, s, c).ratio(),
                        difflib.SequenceMatcher(None, s, first).ratio())
            if score > best_score:
                best, best_score = k, score
    return best if best_score >= 0.72 else None


def parse_job_text(text: str, today: date, karigars: list[dict] | None = None) -> ParsedJob:
    t = _fold(text)
    out = ParsedJob()

    m = _NAME_RE.search(t)
    if m:
        out.karigar_name = m.group(1)
    if karigars:
        hit = match_karigar(out.karigar_name or "", karigars)
        if hit is None:  # a name said without "ko": try the remaining words, skipping filler words
            for word in re.findall(r"[a-zA-Zऀ-ॿ]+", t):
                if word in _STOPWORDS or len(word) < 3:
                    continue
                hit = match_karigar(word, karigars)
                if hit:
                    break
        if hit:
            out.karigar_id, out.karigar_name = hit["id"], hit["name"]

    m = _WEIGHT_RE.search(t)
    if m:
        out.weight_g = m.group(1)

    m = _KARAT_RE.search(t)
    if m:
        out.karat = int(m.group(1))

    m = _WASTAGE_RE.search(t) or _WASTAGE_AFTER_RE.search(t)
    if m:
        out.wastage_pct = m.group(1)
    else:
        m = _PERCENT_RE.search(t)
        if m:
            out.wastage_pct = m.group(1)

    m = _LABOUR_RE.search(t)
    if m:
        out.labour_rupees = m.group(1).replace(",", "")

    for item, words in ITEMS.items():
        if any(re.search(rf"(?<![\wऀ-ॿ]){re.escape(w)}(?![\wऀ-ॿ])", t) for w in words):
            out.item = item
            break

    d = parse_due_date(t, today)
    if d:
        out.due_date = d.isoformat()

    out.missing = [
        name for name, value in (
            ("karigar", out.karigar_id or out.karigar_name), ("weight", out.weight_g), ("karat", out.karat),
            ("wastage", out.wastage_pct), ("due_date", out.due_date),
        ) if not value
    ]
    return out
