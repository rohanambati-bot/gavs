"""Voice entry for the owner and photo reading of the scale.

Voice path: browser audio -> Sarvam speech-to-text (code-mixed) -> Gemini strict JSON -> the
rule-based parser fills any gap -> karigar fuzzy-matched -> form pre-filled. Voice only
pre-fills; it never issues a job on its own.
"""

from __future__ import annotations

import logging
import re
from dataclasses import asdict
from datetime import date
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


def parse_job(ctx: AppContext, text: str, karigars: list[dict], today: date) -> dict[str, Any]:
    rules = parse_job_text(text, today, karigars)
    result = rules
    if ctx.gemini.enabled:
        try:
            data = ctx.gemini.generate_json(
                f"Today is {today.isoformat()}. Known karigars: {[k['name'] for k in karigars]}.\nSaid: {text}",
                JOB_SCHEMA, system=EXTRACT_SYSTEM, model=ctx.settings.gemini_fast_model)
            result = _merge(data, rules, karigars, today)
        except LLMUnavailable as exc:
            log.info("job extraction fell back to rules: %s", exc)
    out = asdict(result)
    out["readback"] = readback(out, karigars)
    return out


def _merge(data: dict, rules: ParsedJob, karigars: list[dict], today: date) -> ParsedJob:
    """The model's answer, checked field by field; anything invalid falls back to the rule parser."""
    out = ParsedJob(source="llm")
    name = data.get("karigar_name") or rules.karigar_name
    hit = match_karigar(name or "", karigars) if name else None
    out.karigar_name = hit["name"] if hit else (name or None)
    out.karigar_id = hit["id"] if hit else rules.karigar_id
    w = data.get("weight_g")
    try:
        out.weight_g = w if w and grams_to_mg(str(w)) > 0 else rules.weight_g
    except UnitError:
        out.weight_g = rules.weight_g
    k = data.get("karat")
    out.karat = k if k in KARAT_FINENESS else rules.karat
    wp = data.get("wastage_pct")
    out.wastage_pct = wp if wp and re.fullmatch(r"\d{1,2}(\.\d{1,2})?", str(wp)) else rules.wastage_pct
    d = data.get("due_date")
    try:
        out.due_date = d if d and date.fromisoformat(d) >= today else rules.due_date
    except ValueError:
        out.due_date = rules.due_date
    item = (data.get("item") or "").lower()
    out.item = item if item in ("haar", "kangan", "jhumka", "anguthi", "chain", "mangalsutra", "payal", "pendant",
                                "bracelet", "nath", "tops") else rules.item
    lr = data.get("labour_rupees")
    out.labour_rupees = lr if lr and re.fullmatch(r"\d{1,8}", str(lr)) else rules.labour_rupees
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
        "with all decimals. If it is not in grams, say the unit. If you cannot read it, return null.",
        SCALE_SCHEMA, images=[(image, content_type)])
    grams = data.get("grams")
    try:
        mg = grams_to_mg(str(grams)) if grams else None
    except UnitError:
        mg = None
    unit = (data.get("unit") or "g").lower()
    if unit not in ("g", "gm", "gram", "grams"):
        mg = None
    return {"grams": f"{mg // 1000}.{mg % 1000:03d}" if mg is not None else None,
            "confidence": data.get("confidence", "low"), "stable": data.get("stable")}
