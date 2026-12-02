"""Reads the intro lines from docs/INTRO_SCRIPT.md, the single source for the text, timings and marks."""
from __future__ import annotations

import re
from pathlib import Path

DOC = Path(__file__).resolve().parents[1] / "docs" / "INTRO_SCRIPT.md"
NAMES = {"en": "English", "kn": "Kannada", "hi": "Hindi", "te": "Telugu"}


def lines(lang: str, kind: str) -> list[dict]:
    """kind: 'Quick intro' or 'Full story'. Each: {n, start, end, text (with marks)}."""
    text = DOC.read_text(encoding="utf-8")
    m = re.search(rf"^## {NAMES[lang]}[^\n]*: {kind}\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    if not m:
        raise SystemExit(f"no {kind} section for {lang}")
    out = []
    for row in re.finditer(r"^(\d+)\. `(\d+)-(\d+) s` (.+)$", m.group(1), re.M):
        out.append({"n": int(row[1]), "start": int(row[2]), "end": int(row[3]), "text": row[4].strip()})
    return out


def spoken(marked: str) -> str:
    return re.sub(r"\s+", " ", marked.replace("[p]", "").replace("**", "")).strip()


def shown(marked: str) -> str:
    return spoken(marked)
