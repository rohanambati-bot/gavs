"""Answers a karigar's own WhatsApp question in his words ("mera kitna baaki hai, haar kab dena hai?").

The model sees only this karigar's open jobs and dues, read through the same scoped tools as the
call agent, and it can change nothing. Its answer is checked in code before it is sent: every
number must be in those facts, no blame words, and short. If anything fails, the karigar gets the
usual help menu instead, so a wrong answer is never sent.
"""

from __future__ import annotations

import json
import logging
import re

from app.context import AppContext
from app.domain.grounding import grounded
from app.i18n import fmt_date, item_name
from app.integrations.gemini import LLMUnavailable

log = logging.getLogger(__name__)

SYSTEM = (
    "You reply on WhatsApp for the jewellery shop {shop} to karigar {name}, in {language} written in its own "
    "script. Answer ONLY the question he asked, from FACTS (his own open jobs, the gold he holds, and money). "
    "Copy numbers and dates exactly as written in FACTS; never add, subtract or calculate. Use 1 to 3 short "
    "lines and never list everything unless he asks for everything. "
    "Money: 'shop_owes_you_now' is money the shop owes HIM today. 'labour_after_settlement' is his labour "
    "charge that is NOT due yet: it is paid after the job is returned and both sides approve the settlement. "
    "Never call it owed or pending payment, and never say he owes the shop anything. "
    "If shop_owes_you_now is ₹0, say that nothing is due to him right now. "
    "A question like 'kab dena hai', 'kab tak', 'tareekh kya hai' asks WHEN he must return a job: answer with "
    "that job's due_date from FACTS (all his open jobs if he did not say which). "
    "In Hindi call a job 'काम' (never 'नौकरी') and write only in Devanagari script. "
    "If he asks about anything not in FACTS (other karigars, gold rates, changing a weight, when he will be "
    "paid), only say politely that the owner will see his message and reply. Never promise payment dates, "
    "never accuse, never mention theft. You are an automated assistant."
)

LANG_NAMES = {"hi": "Hindi", "en": "English"}
MAX_LEN = 450


def karigar_facts(ctx: AppContext, karigar_id: str, lang: str) -> dict:
    from app.agent.tools import ToolBox

    tools = ToolBox(ctx, karigar_id=karigar_id, call_id="whatsapp", job_id=None, channel="whatsapp")
    jobs = tools.list_open_jobs()
    dues = tools.get_dues()
    return {
        "open_jobs": [{"job_no": j["job_no"], "item": item_name(j["item"], lang), "gold_issued": j["issued"],
                       "gold_held": j["gold_held"], "due_date": fmt_date(j["due_date"], lang), "status": j["status"]}
                      for j in jobs["open_jobs"]],
        "gold_held_total": jobs["gold_held_total"],
        "shop_owes_you_now": dues["total_owed"],
        "shop_owes_you_now_per_job": [{"job_no": x["job_no"], "amount": x["owed"]} for x in dues["per_job"]],
        "labour_after_settlement": dues["labour_waiting_for_settlement"],
    }


def answer_karigar(ctx: AppContext, person: dict, text: str, *, shop_name: str) -> str | None:
    """A checked answer, or None (the caller sends the help menu)."""
    if not ctx.ai.available("chat"):
        return None
    lang = person["language"] if person["language"] in LANG_NAMES else "hi"
    facts = karigar_facts(ctx, person["id"], lang)
    facts_json = json.dumps(facts, ensure_ascii=False)
    system = SYSTEM.format(shop=shop_name, name=(person.get("name_local") or person["name"]).split()[0],
                           language=LANG_NAMES[lang])
    try:
        reply = ctx.ai.generate_text("chat", f"FACTS: {facts_json}\nKarigar's message: {text[:500]}",
                                     system=system, temperature=0.1, max_tokens=250)
    except LLMUnavailable as exc:
        log.info("whatsapp answer fell back to help: %s", exc)
        return None
    from app.services.loss_note import BLAME_WORDS

    reply = (reply or "").strip()
    if not reply or len(reply) > MAX_LEN or BLAME_WORDS.search(reply):
        return None
    if not _right_script(reply, lang):
        log.warning("whatsapp answer was in the wrong script; sent help instead")
        return None
    if not grounded(reply, facts_json, small_ints=31):
        log.warning("whatsapp answer had a number not in the facts; sent help instead")
        return None
    return "🤖 " + reply


# Letters allowed besides digits, punctuation and emoji: Devanagari for Hindi, Latin for both.
_FOREIGN = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u0980-\u09FF\u0A00-\u0DFF\u0E00-\u0FFF\u3040-\u9FFF\uAC00-\uD7AF]")


def _right_script(reply: str, lang: str) -> bool:
    """No Arabic, Bengali, Gurmukhi, Tamil, Thai, CJK... letters in a Hindi or English reply."""
    if _FOREIGN.search(reply):
        return False
    return not (lang == "en" and re.search(r"[\u0900-\u097F]", reply))
