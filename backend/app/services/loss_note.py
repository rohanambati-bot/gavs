"""The short note on the loss card: the excess in plain words, this karigar's past average, and
one or two questions to ask. It suggests a question, never an accusation.

Two rules are enforced in code, not only in the prompt: if the model's note contains a blame word,
or any number that is not in the facts it was given, the note is thrown away and the neutral
template is used instead. The model never computes anything; the loss engine already did.
"""

from __future__ import annotations

import logging
import re

from sqlalchemy import Connection, select

from app.context import AppContext
from app.db import jobs
from app.domain.grounding import grounded
from app.domain.loss import LossResult
from app.domain.units import format_mg, format_paise
from app.integrations.gemini import LLMUnavailable

log = logging.getLogger(__name__)

BLAME_WORDS = re.compile(
    r"\b(theft|thief|steal|stole|stolen|cheat|cheated|cheating|fraud|liar|lying|dishonest|suspicious|"
    r"pilfer|chor|chori|chura|churaya|beimaan|beimani|dhokha|jhooth|jhootha)\b|चोर|चोरी|चुरा|बेईमान|धोखा|झूठ",
    re.I,
)

# A letter, not a card note: greetings, sign-offs, template placeholders.
NOT_A_NOTE = re.compile(r"[\[\]{}]|^\s*(dear|hi|hello|namaste)\b|thank you|regards|sincerely", re.I | re.M)

SYSTEM = (
    "You write a two or three sentence note for a jewellery shop owner about one job-work return. "
    "Be neutral and kind; the owner and the karigar have a long relationship built on trust. "
    "State the excess in grams in plain words, compare it with the karigar's past average if given, "
    "and suggest one or two polite questions the owner could ask (for example about dust not yet refined, "
    "solder, polishing loss, or stones). Never accuse, never mention theft or honesty, never suggest a "
    "deduction. Use only the numbers given. Write in {language}. Plain sentences only: no greeting, no "
    "sign-off, no placeholders in brackets, no line breaks."
)


def past_average_excess_bp(conn: Connection, karigar_id: str, exclude_job: str) -> tuple[int | None, int]:
    """Average excess as basis points of issued weight over this karigar's earlier checked jobs."""
    rows = conn.execute(select(jobs.c.state).where(jobs.c.karigar_id == karigar_id, jobs.c.id != exclude_job))
    ratios = []
    for (state,) in rows:
        loss = state.get("loss")
        if loss and loss.get("issued_mg"):
            ratios.append(loss["excess_mg"] * 10_000 // loss["issued_mg"])
    if not ratios:
        return None, 0
    return sum(ratios) // len(ratios), len(ratios)


def template_note(result: LossResult, avg_bp: int | None, n_jobs: int, lang: str = "en") -> str:
    if lang == "hi":
        if result.excess_mg <= 0:
            return "कमी तय वेस्टेज के अंदर है। इस काम पर कोई सवाल नहीं बनता।"
        parts = [f"तय वेस्टेज से {format_mg(result.excess_mg)} ज़्यादा कमी है ({format_paise(result.excess_value_paise)})।"]
        if avg_bp is not None and avg_bp <= 0:
            parts.append(f"पिछले {n_jobs} कामों में ये औसतन तय वेस्टेज के अंदर रहे हैं।")
        elif avg_bp is not None:
            parts.append(f"पिछले {n_jobs} कामों में औसत फ़र्क {avg_bp / 100:.2f}% रहा है।")
        q = "क्या धूल अभी रिफ़ाइन होनी बाकी है, या टांके/पॉलिश में ज़्यादा सोना गया?"
        if result.dust_unrefined:
            q = "धूल अभी रिफ़ाइन नहीं हुई है; रिफ़ाइनर की रिपोर्ट आने पर फिर से देखें। क्या टांके में ज़्यादा सोना लगा?"
        parts.append(f"पूछ सकते हैं: {q}")
        return " ".join(parts)
    if result.excess_mg <= 0:
        return "The loss is within the agreed wastage. Nothing to ask on this job."
    parts = [f"{format_mg(result.excess_mg)} more than the agreed wastage is unexplained "
             f"({format_paise(result.excess_value_paise)} at today's rate)."]
    if avg_bp is not None and avg_bp <= 0:
        parts.append(f"Across his last {n_jobs} jobs he stayed within the agreed wastage on average.")
    elif avg_bp is not None:
        parts.append(f"Across his last {n_jobs} jobs the average gap was {avg_bp / 100:.2f}% of issued gold.")
    if result.dust_unrefined:
        parts.append("The dust is not refined yet, so the refiner's report may close part of the gap. "
                     "You could ask whether more solder or polishing was needed on this design.")
    else:
        parts.append("You could ask whether any sweepings are still to come back, or whether the design needed "
                     "extra solder or polishing.")
    return " ".join(parts)


def write_loss_note(ctx: AppContext, conn: Connection, state: dict, result: LossResult) -> str:
    avg_bp, n = past_average_excess_bp(conn, state["karigar_id"], state["job_id"])
    lang = "en"
    fallback = template_note(result, avg_bp, n, lang)
    if result.excess_mg <= 0 or not ctx.ai.available("note"):
        return fallback
    facts = {
        "issued_g": format_mg(result.issued_mg), "returned_g": format_mg(result.returned_mg),
        "agreed_wastage_g": format_mg(result.agreed_wastage_mg), "excess_g": format_mg(result.excess_mg),
        "excess_value": format_paise(result.excess_value_paise), "dust_unrefined": result.dust_unrefined,
        "karigar_past_average_gap_percent": None if avg_bp is None else f"{avg_bp / 100:.2f}",
        "past_jobs_counted": n,
    }
    try:
        note = ctx.ai.generate_text("note", f"Facts: {facts}", system=SYSTEM.format(language="English"),
                                    temperature=0.2, max_tokens=180)
    except LLMUnavailable as exc:
        log.info("loss note fell back to template: %s", exc)
        return fallback
    if not note or BLAME_WORDS.search(note) or len(note) > 600 or NOT_A_NOTE.search(note):
        return fallback
    if not grounded(note, f"{facts} {fallback}", small_ints=12):
        log.warning("loss note had a number not in the facts; using the template")
        return fallback
    return note
