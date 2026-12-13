"""Voice entry for the owner and photo reading of the scale.

Voice path: browser audio -> Sarvam speech-to-text (code-mixed) -> Lyzr (or Gemini) JSON -> every
field checked against the rule-based parser -> karigar fuzzy-matched -> form pre-filled. Where the
AI and the rules disagree the field is left blank for the owner; where only the AI heard it, it is
marked "please check". Voice only pre-fills; it never issues a job on its own.
"""

from __future__ import annotations

import logging
import re
from dataclasses import asdict
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from app.context import AppContext
from app.domain.hinglish import ParsedJob, match_karigar, parse_job_text
from app.domain.units import KARAT_FINENESS, UnitError, grams_to_mg
from app.i18n import fmt_date, item_name
from app.integrations.gemini import LLMUnavailable

log = logging.getLogger(__name__)

JOB_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "karigar_name": {"type": "STRING", "nullable": True},
        "item": {"type": "STRING", "nullable": True,
                 "description": "one of haar, kangan, jhumka, anguthi, chain, mangalsutra, payal, pendant, bracelet, "
                                "nath, tops"},
        "weight_g": {"type": "STRING", "nullable": True, "description": "grams as spoken, e.g. 62.4"},
        "karat": {"type": "INTEGER", "nullable": True},
        "wastage_pct": {"type": "STRING", "nullable": True},
        "due_date": {"type": "STRING", "nullable": True, "description": "YYYY-MM-DD"},
        "labour_rupees": {"type": "STRING", "nullable": True},
    },
}

EXTRACT_SYSTEM = (
    "Extract a jewellery job-work handover from what a shop owner said at the counter, often in Hinglish. "
    "Return only what was said; use null for anything not said. 'tareekh' means day of month: resolve it to the "
    "next such date on or after today. Weights are grams; keep them exactly as said."
)

SCALE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "grams": {"type": "STRING", "nullable": True, "description": "the number on the display, as shown"},
        "unit": {"type": "STRING", "nullable": True},
        "confidence": {"type": "STRING", "enum": ["high", "medium", "low"]},
        "stable": {"type": "BOOLEAN", "nullable": True},
    },
    "required": ["confidence"],
}


ITEMS = ("haar", "kangan", "jhumka", "anguthi", "chain", "mangalsutra", "payal", "pendant", "bracelet", "nath", "tops")


def parse_job(ctx: AppContext, text: str, karigars: list[dict], today: date) -> dict[str, Any]:
    rules = parse_job_text(text, today, karigars)
    result = rules
    if ctx.ai.available("extract"):
        try:
            data = ctx.ai.generate_json(
                "extract",
                f"Today is {today.isoformat()}. Known karigars: {[k['name'] for k in karigars]}.\nSaid: {text}",
                JOB_SCHEMA, system=EXTRACT_SYSTEM, model=ctx.settings.gemini_fast_model)
            result = _merge(data, rules, karigars, today)
            result.source = ctx.ai.last_provider or "llm"
        except LLMUnavailable as exc:
            log.info("job extraction fell back to rules: %s", exc)
    out = asdict(result)
    out["readback"] = readback(out, karigars)
    return out


def _grams(v: Any) -> int | None:
    try:
        mg = grams_to_mg(str(v).strip())
    except (UnitError, ValueError):
        return None
    return mg if mg > 0 else None


def _pct(v: Any) -> Decimal | None:
    if v is None or not re.fullmatch(r"\d{1,2}(\.\d{1,2})?", str(v).strip()):
        return None
    try:
        return Decimal(str(v).strip())
    except InvalidOperation:
        return None


def _date(v: Any, today: date) -> str | None:
    try:
        d = date.fromisoformat(str(v)[:10])
    except (TypeError, ValueError):
        return None
    return d.isoformat() if today <= d <= date(today.year + 2, today.month, 1) else None


def _merge(data: dict, rules: ParsedJob, karigars: list[dict], today: date) -> ParsedJob:
    """The model's answer, checked field by field against the rule parser.

    * the model's value is invalid -> the rule parser's value;
    * both have a value and they differ -> blank, listed in `conflicts` (the owner decides);
    * only the model has a value -> kept, listed in `check`.
    """
    out = ParsedJob(source="llm")

    def pick(field_name: str, ai_val: Any, rule_val: Any, same) -> Any:
        if ai_val is None:
            return rule_val
        if rule_val is None:
            out.check.append(field_name)
            return ai_val
        if same(ai_val, rule_val):
            return rule_val
        out.conflicts.append(field_name)
        return None

    name = data.get("karigar_name")
    hit = match_karigar(str(name), karigars) if name else None
    rule_hit = rules.karigar_id
    kid = pick("karigar", hit["id"] if hit else None, rule_hit, lambda a, b: a == b)
    k = next((x for x in karigars if x["id"] == kid), None)
    out.karigar_id = kid
    if k:
        out.karigar_name = k["name"]
    elif "karigar" not in out.conflicts:
        out.karigar_name = rules.karigar_name or (str(name) if name else None)

    w = data.get("weight_g")
    out.weight_g = pick("weight", str(w).strip() if _grams(w) else None, rules.weight_g,
                        lambda a, b: _grams(a) == _grams(b))
    kt = data.get("karat")
    out.karat = pick("karat", kt if kt in KARAT_FINENESS else None, rules.karat, lambda a, b: a == b)
    wp = data.get("wastage_pct")
    out.wastage_pct = pick("wastage", str(wp).strip() if _pct(wp) is not None else None, rules.wastage_pct,
                           lambda a, b: _pct(a) == _pct(b))
    out.due_date = pick("due_date", _date(data.get("due_date"), today), rules.due_date, lambda a, b: a == b)
    item = str(data.get("item") or "").lower().strip()
    out.item = pick("item", item if item in ITEMS else None, rules.item, lambda a, b: a == b)
    lr = data.get("labour_rupees")
    out.labour_rupees = pick("labour", str(lr).strip() if lr and re.fullmatch(r"\d{1,8}", str(lr).strip()) else None,
                             rules.labour_rupees, lambda a, b: int(a) == int(b))
    out.missing = [n for n, v in (("karigar", out.karigar_id or out.karigar_name), ("weight", out.weight_g),
                                  ("karat", out.karat), ("wastage", out.wastage_pct), ("due_date", out.due_date))
                   if not v]
    return out


def readback(p: dict, karigars: list[dict]) -> str:
    """The sentence read aloud before the owner taps Issue."""
    k = next((x for x in karigars if x["id"] == p.get("karigar_id")), None)
    name = (k.get("name_local") or k["name"]).split()[0] if k else (p.get("karigar_name") or "कारीगर")
    parts = [f"{name} जी को"]
    if p.get("weight_g"):
        parts.append(f"{p['weight_g']} ग्राम")
    if p.get("karat"):
        parts.append(f"{p['karat']} कैरेट")
    if p.get("item"):
        parts.append(f"{item_name(p['item'], 'hi')} के लिए")
    sentence = ", ".join(parts)
    if p.get("wastage_pct"):
        sentence += f"। वेस्टेज {p['wastage_pct']} प्रतिशत"
    if p.get("due_date"):
        sentence += f"। वापसी {fmt_date(p['due_date'], 'hi')} तक"
    return sentence + "। सही है?"


def read_scale(ctx: AppContext, image: bytes, content_type: str) -> dict[str, Any]:
    if not ctx.gemini.enabled:
        raise LLMUnavailable("photo reading needs Gemini; type the weight")
    data = ctx.gemini.generate_json(
        "This is a photo of a jewellery weighing scale display. Read the weight exactly as displayed, "
        "with all decimals. Give the unit printed on the display. Use null for any unreadable value or unit.",
        SCALE_SCHEMA, images=[(image, content_type)])
    grams = str(data.get("grams", "")).strip()
    unit = str(data.get("unit") or "").strip().lower()
    try:
        mg = grams_to_mg(grams) if re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,3})?", grams) else None
    except UnitError:
        mg = None
    if unit not in ("g", "gm", "gram", "grams") or data.get("stable") is False:
        mg = None
    return {"grams": f"{mg // 1000}.{mg % 1000:03d}" if mg is not None else None,
            "confidence": data.get("confidence", "low"), "stable": data.get("stable")}
