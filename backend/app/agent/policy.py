"""Two interchangeable brains for the call agent.

ScriptedPolicy is a small, deterministic dialogue (works with no API key, and is what the tests
pin down). GeminiPolicy lets the model talk more naturally, but with the same tools and one hard
rule checked in code: every number it says must already be in the job facts or a tool result.
If it breaks that rule, or the model is unavailable, the call drops to the script mid-call.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from time import monotonic
from typing import Any

from app.agent import script as S
from app.agent.tools import DECLARATIONS, OUTCOMES, ToolBox, ToolError
from app.domain.grounding import grounded
from app.domain.hinglish import parse_due_date, parse_extra_days
from app.i18n import fmt_date
from app.integrations.gemini import GeminiClient, LLMUnavailable

log = logging.getLogger(__name__)


@dataclass
class Facts:
    lang: str
    purpose: str  # due_tomorrow | overdue | unconfirmed | inbound
    name: str
    shop: str
    today: date
    job: dict[str, Any] | None = None  # job_no, item (spoken), weight (spoken), due (iso), due_words, occasion


@dataclass
class Reply:
    lines: list[str]
    end: tuple[str, str] | None = None  # (outcome, summary)
    english: list[str] = field(default_factory=list)
    understood: str | None = None
    question: bool = False
    lang: str | None = None  # the caller asked for another language: speak and listen in this one from now on


@dataclass
class ScriptedPolicy:
    name: str = "scripted"

    def opening(self, st: dict, f: Facts, tools: ToolBox) -> Reply:
        if f.purpose == "inbound":
            st["step"] = "menu"
            return Reply([S.line(f.lang, "in_greet", name=f.name, shop=f.shop)])
        if st.get("verified"):  # name and PIN were confirmed on the keypad: straight to the job
            st["step"] = "ask"
            key = {"due_tomorrow": "state_due_tomorrow", "overdue": "state_overdue",
                   "unconfirmed": "state_unconfirmed", "due_later": "state_due_on"}[f.purpose]
            return Reply([S.line(f.lang, key, item=f.job["item"], weight=f.job["weight"], due=f.job["due_words"])])
        st["step"] = "identity"
        return Reply([S.line(f.lang, "greet", name=f.name, shop=f.shop)])

    # ------------------------------------------------------------------ outbound

    def respond(self, st: dict, f: Facts, text: str, tools: ToolBox) -> Reply:
        if f.purpose == "inbound":
            return self._inbound(st, f, text, tools)
        step = st.get("step", "identity")
        t = text.strip()

        if step == "identity":
            if S.NO.search(t) and not S.YES.search(t):
                return Reply([S.line(f.lang, "wrong_person")], ("no_answer", "Someone else answered."))
            st["step"] = "ask"
            key = {"due_tomorrow": "state_due_tomorrow", "overdue": "state_overdue",
                   "unconfirmed": "state_unconfirmed", "due_later": "state_due_on"}[f.purpose]
            return Reply([S.line(f.lang, key, item=f.job["item"], weight=f.job["weight"], due=f.job["due_words"])])

        if step == "ask":
            if f.purpose == "unconfirmed":
                return self._unconfirmed(st, f, t, tools)
            return self._ask_ready(st, f, t, tools)

        if step == "ask_days":
            new = self._date_from(t, f, more_days=True)
            if new is None:
                return self._retry(st, f, "ask_days")
            return self._confirm(st, f, new)

        if step == "confirm_date":
            if S.YES.search(t) and not S.NO.search(t):
                return self._propose(st, f, tools, reason=st.get("reason") or t)
            new = self._date_from(t, f)
            if new is not None:
                return self._confirm(st, f, new)
            st["step"] = "ask_days"
            return Reply([S.line(f.lang, "ask_which_date")])

        if step == "ask_problem":
            tools.report_problem(kind=_problem_kind(t), text=t)
            st["step"] = "offer_callback"
            st["problem"] = t
            return Reply([S.line(f.lang, "problem_logged")])

        if step == "offer_callback":
            if S.YES.search(t) and not S.NO.search(t):
                tools.request_callback()
                return Reply([S.line(f.lang, "callback_yes")],
                             ("problem_reported", f"Problem reported: {st.get('problem', '')[:120]}. Callback asked."))
            return Reply([S.line(f.lang, "callback_no")],
                         ("problem_reported", f"Problem reported: {st.get('problem', '')[:120]}."))

        return Reply([S.line(f.lang, "bye")], ("callback_requested", "Conversation went off script."))

    def _ask_ready(self, st: dict, f: Facts, t: str, tools: ToolBox) -> Reply:
        if S.PERSON.search(t):
            tools.request_callback()
            return Reply([S.line(f.lang, "callback")], ("callback_requested", "Karigar asked to speak to the owner."))
        if S.PROBLEM.search(t):
            st["step"] = "ask_problem"
            if len(t.split()) >= 4 or S.SPECIFIC_PROBLEM.search(t):
                return self.respond(st, f, t, tools)
            return Reply([S.line(f.lang, "ask_problem")])
        new = self._date_from(t, f)
        if new is not None and new.isoformat() == f.job["due"] and S.YES.search(t) and not S.NO.search(t) \
                and not S.MORE_TIME.search(t):
            # "haan, kal tak ho jayega" when kal is the due date: on time, not a new date.
            return Reply([S.line(f.lang, "on_track", due=f.job["due_words"], item=f.job["item"])],
                         ("on_track", f"Karigar confirmed job #{f.job['job_no']} will be ready by {f.job['due']}."))
        if new is not None or S.MORE_TIME.search(t):
            st["reason"] = t[:200]
            if new is None:
                st["step"] = "ask_days"
                return Reply([S.line(f.lang, "ask_days")])
            return self._confirm(st, f, new)
        if S.NO.search(t):
            st["step"] = "ask_days"
            return Reply([S.line(f.lang, "ask_days")])
        if S.YES.search(t):
            return Reply([S.line(f.lang, "on_track", due=f.job["due_words"], item=f.job["item"])],
                         ("on_track", f"Karigar confirmed job #{f.job['job_no']} will be ready by {f.job['due']}."))
        return self._retry(st, f, "ask")

    def _unconfirmed(self, st: dict, f: Facts, t: str, tools: ToolBox) -> Reply:
        if S.YES.search(t) and not S.NO.search(t):
            tools.log_note(text=f"On the call he said he received the gold and the parchi is right: “{t[:200]}”")
            return Reply([S.line(f.lang, "unconfirmed_yes")],
                         ("on_track", "Karigar said he received the gold; asked him to confirm on WhatsApp."))
        if S.NO.search(t) or S.PROBLEM.search(t):
            tools.report_problem(kind="other", text=t)
            return Reply([S.line(f.lang, "unconfirmed_no")], ("problem_reported", f"Parchi doubt: {t[:120]}"))
        return self._retry(st, f, "ask")

    def _date_from(self, t: str, f: Facts, *, more_days: bool = False) -> date | None:
        """'9 tareekh' and 'kal' are calendar dates; 'do din aur' (or a bare 'teen din' in answer to
        'how many more days?') counts from the due date."""
        due = date.fromisoformat(f.job["due"])
        base = max(due, f.today)
        explicit = parse_due_date(t, f.today)
        days = parse_extra_days(t)
        calendar_words = re.search(r"tareekh|tarikh|date|तारीख|kal|कल|parson|परसों|[a-z]{3,}\s*$", t, re.I) and \
            not re.search(r"din|दिन|day|hafta|हफ्ता|week", t, re.I)
        if days and (more_days or S.MORE_TIME.search(t)) and not calendar_words:
            return base + timedelta(days=days)
        if explicit and explicit > f.today:
            return explicit
        if days:
            return base + timedelta(days=days)
        return None

    def _confirm(self, st: dict, f: Facts, new: date) -> Reply:
        st["step"] = "confirm_date"
        st["pending_date"] = new.isoformat()
        return Reply([S.line(f.lang, "confirm_date", new_date=fmt_date(new, f.lang))])

    def _propose(self, st: dict, f: Facts, tools: ToolBox, reason: str) -> Reply:
        res = tools.propose_due_date(date=st["pending_date"], reason=reason)
        if not res.get("saved") and "already waiting" not in res.get("reason", ""):
            # the date was not recorded (not read back, out of range...): never tell him the owner will confirm it
            tools.request_callback()
            note = f"Could not record the new date ({res.get('reason', '')[:80]}); the owner is asked to call back."
            return Reply([S.line(f.lang, "callback")], ("callback_requested", note))
        risk = res.get("occasion_risk")
        summary = f"Karigar asked to move job #{f.job['job_no']} to {st['pending_date']}: “{reason[:120]}”."
        if risk:
            summary += " Occasion risk flagged."
        return Reply([S.line(f.lang, "date_risk" if risk else "date_proposed")], ("new_date_proposed", summary))

    def _retry(self, st: dict, f: Facts, step: str) -> Reply:
        st["retries"] = st.get("retries", 0) + 1
        if st["retries"] >= 2:
            tools_note = "Could not understand the karigar twice; asked the owner to call back."
            return Reply([S.line(f.lang, "callback")], ("callback_requested", tools_note))
        st["step"] = step
        return Reply([S.line(f.lang, "unclear")])

    # ------------------------------------------------------------------ inbound

    def _inbound(self, st: dict, f: Facts, text: str, tools: ToolBox) -> Reply:
        t = text.strip()
        if st.get("step") == "note":
            tools.log_note(text=t)
            st["step"] = "menu"
            return Reply([S.line(f.lang, "in_note_saved", text=t[:120]), S.line(f.lang, "in_more")])
        if S.NOTE.search(t):
            body = re.sub(S.NOTE.pattern, "", t, flags=re.I).strip(" ,.")
            if len(body.split()) >= 2 or "de dunga" in t.lower() or "दे दूँगा" in t:
                tools.log_note(text=t)
                return Reply([S.line(f.lang, "in_note_saved", text=t[:120]), S.line(f.lang, "in_more")])
            st["step"] = "note"
            return Reply([S.line(f.lang, "in_note_ask")])
        if S.DUES.search(t) and not S.GOLD.search(t):
            d = tools.get_dues()
            if d["total_owed_paise"] <= 0:
                return Reply([S.line(f.lang, "in_dues_none"), S.line(f.lang, "in_more")])
            lines = [S.line(f.lang, "in_dues", total=d["total_owed"].removeprefix("₹"))]
            lines += [S.line(f.lang, "in_dues_job", job_no=x["job_no"], owed=x["owed"].removeprefix("₹"))
                      for x in d["per_job"][:3]]
            return Reply([*lines, S.line(f.lang, "in_more")])
        if S.GOLD.search(t):
            j = tools.list_open_jobs()
            w = j["gold_held_total"].removesuffix(" g")
            return Reply([S.line(f.lang, "in_gold", weight=_trim(w)), S.line(f.lang, "in_more")])
        if S.NEXT.search(t):
            jobs = tools.list_open_jobs()["open_jobs"]
            if not jobs:
                return Reply([S.line(f.lang, "in_jobs_none"), S.line(f.lang, "in_more")])
            j = jobs[0]
            return Reply([S.line(f.lang, "in_next", due=fmt_date(j["due_date"], f.lang), item=_item(j["item"], f.lang)),
                          S.line(f.lang, "in_more")])
        if S.JOBS.search(t):
            jobs = tools.list_open_jobs()["open_jobs"]
            if not jobs:
                return Reply([S.line(f.lang, "in_jobs_none"), S.line(f.lang, "in_more")])
            lines = [S.line(f.lang, "in_jobs", count=len(jobs))]
            lines += [S.line(f.lang, "in_job_line", item=_item(j["item"], f.lang),
                             weight=_trim(j["gold_held"].removesuffix(" g")), due=fmt_date(j["due_date"], f.lang))
                      for j in jobs[:3]]
            return Reply([*lines, S.line(f.lang, "in_more")])
        if S.BYE.search(t) or (S.NO.search(t) and len(t.split()) <= 2):
            return Reply([S.line(f.lang, "bye")], ("on_track", "Karigar called in for information."))
        if S.PERSON.search(t):
            tools.request_callback()
            return Reply([S.line(f.lang, "callback")], ("callback_requested", "Karigar asked for the owner."))
        st["retries"] = st.get("retries", 0) + 1
        if st["retries"] >= 3:
            return Reply([S.line(f.lang, "bye")], ("on_track", "Inbound call ended."))
        return Reply([S.line(f.lang, "in_help")])



def _trim(weight: str) -> str:
    return weight.rstrip("0").rstrip(".") if "." in weight else weight


def _item(item: str, lang: str) -> str:
    from app.i18n import item_name

    return item_name(item, lang).split(" (")[0]


def _problem_kind(t: str) -> str:
    low = t.lower()
    if any(w in low for w in ("pathar", "patthar", "stone", "nag", "पत्थर", "नग")):
        return "stone_missing"
    if any(w in low for w in ("design", "डिज़ाइन", "डिजाइन", "samajh")):
        return "design_doubt"
    if any(w in low for w in ("toot", "tut", "broken", "टूट")):
        return "breakage"
    return "other"


# ---------------------------------------------------------------------------- LLM

SYSTEM_TEMPLATE = """You are a polite phone assistant for {shop}, talking with karigar {name} in {language}.
You are automated; say so in your first sentence.
Goal: {goal}
Today is {today}. Job facts (the only facts you may state): {job_json}
Rules: one question at a time; short sentences (under 20 words); repeat back any date or number
before saving it; never accuse, never mention theft, never discuss other karigars; never promise
payment dates; you cannot change weights or money; if unsure, call request_callback. When the
conversation is done, call end_call with outcome in {outcomes}. Speak {language} in its own script."""

GOALS = {
    "due_tomorrow": "the job is due tomorrow; find out if it will be ready, and if not, agree a new date to propose.",
    "overdue": "the job is past its due date; find out when it will be ready and propose that date.",
    "due_later": "the owner called about a job due on the date given; find out if it will be ready by then, and if "
                 "not, agree a new date to propose.",
    "unconfirmed": "the karigar has not confirmed today's parchi; check he received the gold and ask him to confirm "
                   "on WhatsApp. You cannot confirm on his behalf.",
    "outbound_demo": "a practice call from the shop. You read his open jobs and asked if the first job will be "
                     "ready by its due date. Go through, one question at a time: (1) ready by the due date? A yes or "
                     "anything meaning on time (ok, fine, ready, the order is good): in that same turn `log_note` "
                     "that it is on track and ask about the labour charge, e.g. {\"say\": \"Good. Is the labour "
                     "charge correct?\", \"tool\": \"log_note\", \"args\": {\"text\": \"on track\"}}. A no "
                     "without a number of days: ask how many more days he needs; never assume a number. "
                     "He needs N more days: read back the new date (the due date "
                     "plus N days) and after his yes ask for `propose_due_date` (the owner approves; the date does "
                     "not change yet), e.g. {\"say\": \"\", \"tool\": \"propose_due_date\", \"args\": {\"date\": "
                     "\"2026-12-21\", \"reason\": \"needs two more days\"}}; always fill args.date and args.reason. "
                     "(2) Ask if the agreed labour charge in DATA.open_jobs is correct. A yes: "
                     "`log_note` that he confirmed it. It is wrong or too high: `report_problem` with kind other and "
                     "his words, in that same turn, without asking him to confirm first, e.g. K: labour is too high -> "
                     "{\"say\": \"I have told the owner.\", \"tool\": \"report_problem\", \"args\": {\"kind\": "
                     "\"other\", \"text\": \"labour is too high\"}}. (3) Read his gold held and "
                     "the money owed from DATA.open_jobs, say goodbye and end "
                     "with the outcome. At any time answer his questions (grams, purity, due date, labour, gold "
                     "held, money owed, repeat the order) from DATA.open_jobs in one short sentence, then ask the "
                     "open question again. He says the grams, weight or labour are wrong or too high, at "
                     "any point: `report_problem` with kind other and his words in that same turn, without asking "
                     "him to confirm first, then continue. He asks for another language: `change_language`. "
                     "In this call you may fill `say` together with a write tool (log_note, propose_due_date, "
                     "report_problem): it is spoken only if the tool succeeds. Say every amount and weight in "
                     "digits (12,000; 10.000 grams), never in words. Besides `say`, return `english` "
                     "(your `say` in English), `heard` (what he said or wants, in under 10 English words) and "
                     "`unclear` (true only when you could not understand him at all; then ask again more simply). "
                     "Speak like a person at a jewellery shop, not a form: everyday words. Kannada: ಸರಿ, ಒಪ್ಪಿಗೆ, "
                     "ಹೌದಾ, ಎಷ್ಟು ದಿನ ಬೇಕು; never formal words like ಅಂಗೀಕರಿಸು, ದೃಢೀಕರಿಸಿ or ಕಾರ್ಯಖಾತೆ; grams are ಗ್ರಾಂ. "
                     "Telugu: సరే, ఒప్పుకుంటారా; grams are గ్రాములు. Hindi: ठीक है, ग्राम.",
    "inbound": "the karigar called in; answer questions about his open jobs, gold he holds, dues and next date "
               "using the tools, and note any message for the owner.",
}

LANG_NAMES = {"hi": "Hindi", "en": "English", "te": "Telugu", "kn": "Kannada", "bn": "Bengali"}
@dataclass
class GeminiPolicy:
    client: GeminiClient
    fallback: ScriptedPolicy = field(default_factory=ScriptedPolicy)
    name: str = "llm"
    max_tool_rounds: int = 4

    def _system(self, f: Facts) -> str:
        return SYSTEM_TEMPLATE.format(shop=f.shop, name=f.name, language=LANG_NAMES.get(f.lang, "Hindi"),
                                      goal=GOALS[f.purpose], today=f.today.isoformat(),
                                      job_json=json.dumps(f.job or {}, ensure_ascii=False),
                                      outcomes="{" + ", ".join(OUTCOMES) + "}")

    def opening(self, st: dict, f: Facts, tools: ToolBox) -> Reply:
        # The greeting is fixed (and can be pre-generated as audio): no model round trip before "hello".
        st["contents"] = []
        st["corpus"] = json.dumps(f.job or {}, ensure_ascii=False)
        reply = self.fallback.opening(st, f, tools)
        st["contents"].append({"role": "model", "parts": [{"text": " ".join(reply.lines)}]})
        return reply

    def respond(self, st: dict, f: Facts, text: str, tools: ToolBox) -> Reply:
        if st.get("degraded"):
            return self.fallback.respond(st, f, text, tools)
        contents: list[dict] = st.setdefault("contents", [])
        contents.append({"role": "user", "parts": [{"text": text}]})
        corpus = st.get("corpus", "") + " " + text
        try:
            for _ in range(self.max_tool_rounds):
                turn = self.client.chat_with_tools(system=self._system(f), contents=contents, tools=DECLARATIONS)
                contents.append({"role": "model", "parts": turn.raw_parts or [{"text": turn.text}]})
                if not turn.calls:
                    if not turn.text:
                        raise LLMUnavailable("empty reply")
                    if not grounded(turn.text, corpus):
                        raise LLMUnavailable("ungrounded number")
                    st["corpus"] = corpus
                    return Reply([turn.text])
                responses = []
                for call in turn.calls:
                    if call.name == "end_call":
                        outcome = call.args.get("outcome") if call.args.get("outcome") in OUTCOMES else "on_track"
                        st["corpus"] = corpus
                        closing = turn.text if turn.text and grounded(turn.text, corpus) else S.line(f.lang, "bye")
                        return Reply([closing], (outcome, str(call.args.get("summary", ""))[:300]))
                    try:
                        result = tools.call(call.name, call.args)
                    except ToolError as exc:
                        result = {"error": str(exc)}
                    corpus += " " + json.dumps(result, ensure_ascii=False)
                    responses.append({"functionResponse": {"name": call.name, "response": result}})
                contents.append({"role": "user", "parts": responses})
            raise LLMUnavailable("too many tool rounds")
        except LLMUnavailable as exc:
            log.warning("call %s dropped to the script: %s", tools.call_id, exc)
            st["degraded"] = str(exc)
            user_turns = sum(1 for c in contents if c.get("role") == "user" and "text" in c["parts"][0])
            if user_turns >= 2 and st.get("step") == "identity":
                st["step"] = "ask"  # identity was already settled while the model was talking
            return self.fallback.respond(st, f, text, tools)


# ---------------------------------------------------------------------------- Lyzr

CALL_PROTOCOL = """You never call functions yourself. Each message is JSON with: goal, today, language, job_facts,
tools (what you may ask for), conversation (the call so far, last line is what the karigar just said) and
tool_results (results of tools you asked for during this turn).
Reply with ONLY one JSON object:
{"say": "<next thing to say to the karigar, in his language, or empty when you ask for a tool>",
 "tool": null or {"name": "<one tool name>", "args": {...}},
 "end": null or {"outcome": "<one of the outcomes>", "summary": "<one line in English for the owner>"}}
Ask for one tool at a time and leave "say" empty when you do; you will get its result and reply again.
When the conversation is done, set "end" and put your goodbye in "say".

PLAYBOOK for calls about a job (follow it; do not ask the same question twice):
1. If the person says he is not the karigar (someone else, a relative, wrong number): apologise, say you
   will call later, end with outcome "no_answer". Share no job details with him.
2. If the karigar says the job will be ready by the due date (any "yes", "ho jayega", "kal tak", "ready"):
   thank him, end with outcome "on_track". Do not ask him to confirm again.
3. If he reports a problem (stone or nag missing, design doubt, breakage, material short, illness): ask for
   report_problem with his words, then ask if the owner should call him back; if yes ask for
   request_callback; end with outcome "problem_reported". Do NOT suggest a new date for a problem.
4. If he needs more time: work out the date ONLY from what he said ("do din aur" = due date + 2 days;
   "9 tareekh" = the 9th), say that date back and ask if it is right. Only after he says yes, ask for
   propose_due_date with that date (YYYY-MM-DD), then say the owner will confirm and end with outcome
   "new_date_proposed". Never invent a date he did not ask for.
5. If he wants to talk to the owner, or you cannot understand him twice: ask for request_callback and end
   with outcome "callback_requested".
For a call he made himself (goal mentions "called in"): answer with get_dues / list_open_jobs results,
save messages for the owner with log_note, and end with "on_track" when he says bye."""

TOOL_GUIDE = [{"name": d["name"], "description": d["description"],
               "args": list(d.get("parameters", {}).get("properties", {}))}
              for d in DECLARATIONS if d["name"] != "end_call"]


def _speaks(text: str, lang: str) -> bool:
    """A reply in the call's own language: its script only (names may stay in Latin letters), and for Hindi,
    Kannada and Telugu at least some of that script. Caught live: a Hindi goodbye on a Kannada call."""
    from app.agent.brain import _SCRIPTS, script_ok  # brain imports this module

    if not script_ok(text, lang):
        return False
    return lang not in _SCRIPTS or bool(re.search(f"[{_SCRIPTS[lang]}]", text))


@dataclass
class LyzrPolicy:
    """The call agent on Lyzr. Same rules as GeminiPolicy: our code runs every tool (scoped to this
    karigar), every number spoken must come from the facts or a tool result, and any failure hands
    the call to the script mid-call."""

    client: Any  # LyzrClient
    fallback: ScriptedPolicy = field(default_factory=ScriptedPolicy)
    name: str = "lyzr"
    max_tool_rounds: int = 4
    next_model: Any = None

    def _message(self, st: dict, f: Facts, tool_results: list[dict]) -> str:
        rules = SYSTEM_TEMPLATE.format(shop=f.shop, name=f.name, language=LANG_NAMES.get(f.lang, "Hindi"),
                                       goal=GOALS[f.purpose], today=f.today.isoformat(),
                                       job_json=json.dumps(f.job or {}, ensure_ascii=False),
                                       outcomes="{" + ", ".join(OUTCOMES) + "}")
        rules = rules.replace("call request_callback", "ask for the request_callback tool") \
            .replace("call end_call with outcome in", "set end.outcome to one of")
        payload = {"goal": GOALS[f.purpose], "today": f.today.isoformat(), "language": LANG_NAMES.get(f.lang, "Hindi"),
                   "job_facts": f.job or {}, "outcomes": list(OUTCOMES), "tools": TOOL_GUIDE,
                   "conversation": st.get("history", []), "tool_results": tool_results}
        return f"RULES:\n{rules}\n\n{CALL_PROTOCOL}\n\nINPUT:\n{json.dumps(payload, ensure_ascii=False)}"

    def _ask(self, message: str) -> dict:
        """One retry when the reply is not valid JSON (it happens now and then); other errors fall through."""
        try:
            return self.client.chat_json("call", message)
        except LLMUnavailable as exc:
            if "JSON" not in str(exc):
                raise
            return self.client.chat_json("call", message + "\n\nYour previous reply was not valid JSON. Reply "
                                                           "again with ONLY one valid JSON object.")

    def opening(self, st: dict, f: Facts, tools: ToolBox) -> Reply:
        st["corpus"] = json.dumps(f.job or {}, ensure_ascii=False)
        reply = self.fallback.opening(st, f, tools)
        st["history"] = [{"who": "agent", "text": " ".join(reply.lines)}]
        return reply

    def respond(self, st: dict, f: Facts, text: str, tools: ToolBox) -> Reply:
        started = monotonic()

        def info(via: str, errors: list[str] | None = None) -> None:  # what answered this turn, for the call trace
            st["turn_info"] = {"via": via, "ms": int((monotonic() - started) * 1000), "errors": errors or []}

        if self.next_model and st.get("lyzr_fallback"):
            return self.next_model.respond(st, f, text, tools)
        if st.get("degraded"):  # Lyzr already failed on this call: the script carries on
            info("script")
            return self.fallback.respond(st, f, text, tools)
        history: list[dict] = st.setdefault("history", [])
        history.append({"who": "karigar", "text": text})
        corpus = st.get("corpus", "") + " " + text
        results: list[dict] = []
        try:
            for _ in range(self.max_tool_rounds):
                out = self._ask(self._message(st, f, results))
                say = str(out.get("say") or "").strip()
                tool = out.get("tool") if isinstance(out.get("tool"), dict) else None
                end = out.get("end") if isinstance(out.get("end"), dict) else None
                if tool and str(tool.get("name", "")) == "end_call":
                    end = end or (tool.get("args") if isinstance(tool.get("args"), dict) else {})
                    tool = None
                if tool:
                    name, args = str(tool.get("name", "")), tool.get("args") or {}
                    try:
                        result = tools.call(name, args if isinstance(args, dict) else {})
                    except ToolError as exc:
                        result = {"error": str(exc)}
                    except (TypeError, ValueError) as exc:
                        result = {"error": f"bad arguments: {exc}"}
                    corpus += " " + json.dumps(result, ensure_ascii=False)
                    results.append({"tool": name, "args": args, "result": result})
                    if not end or "error" in result or result.get("saved") is False:
                        continue
                if end:
                    outcome = end.get("outcome") if end.get("outcome") in OUTCOMES else "on_track"
                    closing = say if say and grounded(say, corpus) and _speaks(say, f.lang) else S.line(f.lang, "bye")
                    history.append({"who": "agent", "text": closing})
                    st["corpus"] = corpus
                    info("lyzr")
                    return Reply([closing], (outcome, str(end.get("summary", ""))[:300]))
                if not say:
                    raise LLMUnavailable("empty reply")
                if len(say) > 400:
                    raise LLMUnavailable("reply too long")
                if not grounded(say, corpus):
                    raise LLMUnavailable("ungrounded number")
                if not _speaks(say, f.lang):
                    raise LLMUnavailable("wrong language or script")
                history.append({"who": "agent", "text": say})
                st["corpus"] = corpus
                info("lyzr")
                return Reply([say])
            raise LLMUnavailable("too many tool rounds")
        except LLMUnavailable as exc:
            log.warning("call %s: lyzr turn failed (%s)", tools.call_id, exc)
            if self.next_model and not results:
                # A second model can take over only before the failed attempt has used any tools.
                st["lyzr_fallback"] = True
                history.pop()
                return self.next_model.respond(st, f, text, tools)
            st["degraded"] = str(exc)
            earlier = sum(1 for h in history[:-1] if h["who"] == "karigar")
            if earlier:
                # Past the first turn the script does not know what was said so far (a date read back, a problem
                # described) and would misread a bare "yes": the owner is asked to call back instead of a guess.
                tools.request_callback()
                info("owner", [str(exc)[:80]])
                note = "The assistant could not continue; the owner is asked to call back."
                return Reply([S.line(f.lang, "callback")], ("callback_requested", note))
            info("script", [str(exc)[:80]])
            return self.fallback.respond(st, f, text, tools)
