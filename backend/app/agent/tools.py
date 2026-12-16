"""The only things the call agent can do.

It can read the record and propose changes; it can never change a weight, approve a settlement
or move money. Every tool is scoped to the karigar on the call: he cannot be told about another
karigar's jobs, even if the model asks.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from sqlalchemy import select

from app.context import AppContext
from app.db import jobs
from app.domain.job import EventType, gold_held_mg, issued_gross_mg, owed_paise, pending_due_proposal
from app.domain.units import format_mg, format_paise
from app.services import jobs as cmd
from app.services.views import karigar_dues

MAX_PROPOSAL_DAYS = 90
OUTCOMES = ("on_track", "new_date_proposed", "problem_reported", "callback_requested", "no_answer")
PROBLEM_KINDS = ("stone_missing", "design_doubt", "breakage", "material_short", "health", "other")

DECLARATIONS: list[dict[str, Any]] = [
    {"name": "list_open_jobs", "description": "Jobs this karigar holds, with due dates and gold held.",
     "parameters": {"type": "OBJECT", "properties": {}}},
    {"name": "get_job", "description": "Weights, wastage, due date and status of one of his jobs.",
     "parameters": {"type": "OBJECT", "properties": {"job_no": {"type": "INTEGER"}}, "required": ["job_no"]}},
    {"name": "get_dues", "description": "Money owed to this karigar, per job and since when.",
     "parameters": {"type": "OBJECT", "properties": {}}},
    {"name": "log_note", "description": "Save what the karigar said, word for word, for the owner to read.",
     "parameters": {"type": "OBJECT", "properties": {"text": {"type": "STRING"}, "job_no": {"type": "INTEGER"}},
                    "required": ["text"]}},
    {"name": "propose_due_date",
     "description": "Suggest a new due date (YYYY-MM-DD). Only a proposal: the owner approves. "
                    "Repeat the date back to the karigar and get a yes before calling this.",
     "parameters": {"type": "OBJECT", "properties": {"job_no": {"type": "INTEGER"}, "date": {"type": "STRING"},
                                                     "reason": {"type": "STRING"}}, "required": ["date", "reason"]}},
    {"name": "report_problem", "description": "Flag a problem with a job for the owner.",
     "parameters": {"type": "OBJECT", "properties": {
         "job_no": {"type": "INTEGER"}, "kind": {"type": "STRING", "enum": list(PROBLEM_KINDS)},
         "text": {"type": "STRING"}}, "required": ["kind", "text"]}},
    {"name": "request_callback", "description": "Ask the owner to call the karigar back.",
     "parameters": {"type": "OBJECT", "properties": {"who": {"type": "STRING", "enum": ["owner"]}}}},
    {"name": "end_call", "description": "End the call with its outcome and a one-line summary.",
     "parameters": {"type": "OBJECT", "properties": {
         "outcome": {"type": "STRING", "enum": list(OUTCOMES)}, "summary": {"type": "STRING"}},
         "required": ["outcome", "summary"]}},
]


class ToolError(ValueError):
    pass


@dataclass
class ToolBox:
    ctx: AppContext
    karigar_id: str
    call_id: str
    job_id: str | None
    channel: str = "phone"
    actions: list[dict[str, Any]] = field(default_factory=list)  # what this call changed
    # Set by the call loop each turn: what the karigar just said, and what the agent said before.
    # A date is only saved after it was read back to him and he said yes (enforced below).
    heard: str | None = None
    agent_said: list[str] | None = None

    # ---- read-only

    def _his_jobs(self) -> list[dict]:
        with self.ctx.engine.connect() as conn:
            return [s for (s,) in conn.execute(select(jobs.c.state).where(jobs.c.karigar_id == self.karigar_id))]

    def _resolve(self, job_no: int | None) -> dict:
        mine = self._his_jobs()
        if job_no is None:
            if self.job_id:
                for s in mine:
                    if s["job_id"] == self.job_id:
                        return s
            open_ = [s for s in mine if s["closed_seq"] is None]
            if len(open_) == 1:
                return open_[0]
            raise ToolError("which job? give job_no")
        for s in mine:
            if s["job_no"] == job_no:
                return s
        raise ToolError("no such job for this karigar")

    def list_open_jobs(self) -> dict:
        out = []
        for s in sorted((s for s in self._his_jobs() if s["closed_seq"] is None), key=lambda s: s["due_date"]):
            out.append({"job_no": s["job_no"], "item": s["item"], "issued": format_mg(issued_gross_mg(s)),
                        "gold_held": format_mg(gold_held_mg(s)), "due_date": s["due_date"], "status": s["status"]})
        total = sum(gold_held_mg(s) for s in self._his_jobs())
        return {"open_jobs": out, "gold_held_total": format_mg(total)}

    def get_job(self, job_no: int | None = None) -> dict:
        s = self._resolve(job_no)
        return {"id": s["job_id"], "job_no": s["job_no"], "item": s["item"], "karat": s["karat"],
                "issued": format_mg(issued_gross_mg(s)), "wastage_percent": s["wastage_bp"] / 100,
                "issued_mg": issued_gross_mg(s), "fine_mg": fine_gold_mg(s["issues"]),
                "fineness": s["issues"][0]["fineness"] if s["issues"] else None, "wastage_bp": s["wastage_bp"],
                "wastage_mg": (issued_gross_mg(s) * s["wastage_bp"] + 5000) // 10000,
                "labour_paise": s["labour_paise"], "due_date": s["due_date"], "status": s["status"],
                "occasion": s.get("occasion"), "gold_held_mg": gold_held_mg(s), "owed_paise": owed_paise(s),
                "pending_date_change": (pending_due_proposal(s) or {}).get("new_date")}

    def get_dues(self) -> dict:
        with self.ctx.engine.connect() as conn:
            d = karigar_dues(conn, self.karigar_id)
        return {"total_owed": format_paise(d["total_paise"]), "total_owed_paise": d["total_paise"],
                "per_job": [{"job_no": x["job_no"], "owed": format_paise(x["owed_paise"]),
                             "since": (x["since"] or "")[:10]} for x in d["lines"]],
                "labour_waiting_for_settlement": format_paise(d["labour_pending_settlement_paise"])}

    # ---- writes (notes and proposals only)

    def log_note(self, text: str, job_no: int | None = None) -> dict:
        s = self._resolve(job_no)
        cmd.agent_record(self.ctx, job_id=s["job_id"], etype=EventType.NOTE_LOGGED,
                         payload={"text": text[:500], "call_id": self.call_id}, channel=self.channel)
        self.actions.append({"tool": "log_note", "job_no": s["job_no"], "text": text[:500]})
        return {"saved": True}

    def propose_due_date(self, date: str, reason: str, job_no: int | None = None) -> dict:
        s = self._resolve(job_no)
        try:
            new = _parse_date(date)
        except ValueError as exc:
            raise ToolError("date must be YYYY-MM-DD") from exc
        today = self.ctx.clock.today()
        if not today < new <= today + timedelta(days=MAX_PROPOSAL_DAYS):
            return {"saved": False, "reason": f"the date must be after today and within {MAX_PROPOSAL_DAYS} days"}
        if self.agent_said is not None and not read_back_and_agreed(new, self.agent_said, self.heard or ""):
            return {"saved": False, "reason": "first read this exact date back to the karigar and get a clear yes"}
        if pending_due_proposal(s):
            return {"saved": False, "reason": "a date change is already waiting for the owner"}
        out = cmd.propose_due_date(self.ctx, job_id=s["job_id"], new_date=new, reason=reason[:300],
                                   call_id=self.call_id, channel=self.channel)
        risk = out.job["due_proposals"][-1].get("risk")
        self.actions.append({"tool": "propose_due_date", "job_no": s["job_no"], "date": new.isoformat(),
                             "risk": risk})
        return {"saved": True, "needs_owner_approval": True, "occasion_risk": bool(risk)}

    def report_problem(self, kind: str, text: str, job_no: int | None = None) -> dict:
        s = self._resolve(job_no)
        kind = kind if kind in PROBLEM_KINDS else "other"
        cmd.agent_record(self.ctx, job_id=s["job_id"], etype=EventType.PROBLEM_REPORTED,
                         payload={"kind": kind, "text": text[:500], "call_id": self.call_id}, channel=self.channel)
        self.actions.append({"tool": "report_problem", "job_no": s["job_no"], "kind": kind, "text": text[:500]})
        return {"saved": True, "owner_alerted": True}

    def request_callback(self, who: str = "owner") -> dict:
        s = self._resolve(None) if (self.job_id or self._single_open()) else None
        if s is None:
            self.actions.append({"tool": "request_callback", "job_no": None})
            return {"saved": True}
        cmd.agent_record(self.ctx, job_id=s["job_id"], etype=EventType.CALLBACK_REQUESTED,
                         payload={"who": "owner", "call_id": self.call_id}, channel=self.channel)
        self.actions.append({"tool": "request_callback", "job_no": s["job_no"]})
        return {"saved": True}

    def _single_open(self) -> bool:
        return sum(1 for s in self._his_jobs() if s["closed_seq"] is None) == 1

    def call(self, name: str, args: dict[str, Any]) -> dict:
        allowed = {"list_open_jobs", "get_job", "get_dues", "log_note", "propose_due_date", "report_problem",
                   "request_callback"}
        if name not in allowed:
            raise ToolError(f"unknown tool {name}")
        fn = getattr(self, name)
        clean = {k: v for k, v in (args or {}).items() if k in fn.__code__.co_varnames}
        if "job_no" in clean and clean["job_no"] is not None:
            clean["job_no"] = int(clean["job_no"])
        return fn(**clean)


def fine_gold_mg(issues: list[dict]) -> int:
    """Pure gold in what was issued: gross x fineness, rounded to the mg once (62.400 g of 916 -> 57.158 g)."""
    from decimal import ROUND_HALF_UP, Decimal

    from app.domain.units import fine_mg

    total = sum((fine_mg(i["gross_mg"], i["fineness"]) for i in issues), Decimal(0))
    return int(total.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def read_back_and_agreed(new: date, agent_said: list[str], heard: str) -> bool:
    """The date was spoken by the agent in an earlier line, and the karigar's latest words are a yes."""
    from app.agent.script import NO, YES
    from app.i18n import fmt_date

    forms = {*(fmt_date(new, lang) for lang in ("hi", "en", "te", "kn")), new.isoformat()}
    day_word = re.compile(rf"(?<!\d){new.day}\s*(तारीख|tareekh|tarikh|tarik|th\b)", re.I)
    exact = re.compile("|".join(rf"(?<!\d){re.escape(f)}(?!\d)" for f in forms))
    said_it = any(exact.search(x) or day_word.search(x) for x in agent_said)
    return said_it and bool(YES.search(heard)) and not NO.search(heard)


def _parse_date(value: str) -> date:
    return date.fromisoformat(value.strip()[:10])
