"""Job state, rebuilt from events.

The events table is the real record; a job's current state is only a summary of it. Every
change goes through `apply_event`, which both validates the transition and returns the new
state. The same function rebuilds a job from scratch, so a summary can always be re-derived.

Status: issued -> confirmed (or disputed, then issued again after a correction)
        -> returned -> loss_checked -> settled -> paid
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from app.domain.loss import returned_line_mg


class Status(StrEnum):
    ISSUED = "issued"
    CONFIRMED = "confirmed"
    DISPUTED = "disputed"
    RETURNED = "returned"
    LOSS_CHECKED = "loss_checked"
    SETTLED = "settled"
    PAID = "paid"


class EventType(StrEnum):
    TERMS_CHANGE_PROPOSED = "terms_change_proposed"
    TERMS_CHANGE_DECIDED = "terms_change_decided"
    JOB_ISSUED = "job_issued"
    TOP_UP_ISSUED = "top_up_issued"
    KARIGAR_CONFIRMED = "karigar_confirmed"
    KARIGAR_DISPUTED = "karigar_disputed"
    CORRECTION = "correction"
    DUE_DATE_PROPOSED = "due_date_proposed"
    DUE_DATE_CHANGED = "due_date_changed"
    DUE_DATE_REJECTED = "due_date_rejected"
    CALL_COMPLETED = "call_completed"
    NOTE_LOGGED = "note_logged"
    PROBLEM_REPORTED = "problem_reported"
    CALLBACK_REQUESTED = "callback_requested"
    RETURN_LOGGED = "return_logged"
    JOB_CLOSED = "job_closed"
    LOSS_CHECKED = "loss_checked"
    SETTLEMENT_PROPOSED = "settlement_proposed"
    SETTLEMENT_APPROVED = "settlement_approved"
    SETTLEMENT_DISPUTED = "settlement_disputed"
    PAYMENT_RECORDED = "payment_recorded"
    PAYMENT_CONFIRMED = "payment_confirmed"
    PAYMENT_MATCHED = "payment_matched"
    PAYMENT_DISPUTED = "payment_disputed"
    HELPLINE_SIGNIN = "helpline_signin"
    HELPLINE_LOCKOUT = "helpline_lockout"
    HELPLINE_PIN_SET = "helpline_pin_set"
    HELPLINE_PIN_RESET = "helpline_pin_reset"
    KARIGAR_MARKED_READY = "karigar_marked_ready"


class Actor(StrEnum):
    OWNER = "owner"
    KARIGAR = "karigar"
    AGENT = "agent"
    SYSTEM = "system"


# Who may write which event. The AI agent can read and propose; it can never change a weight,
# approve a settlement or move money.
ALLOWED_ACTORS: dict[EventType, frozenset[Actor]] = {
    EventType.TERMS_CHANGE_PROPOSED: frozenset({Actor.OWNER}),
    EventType.TERMS_CHANGE_DECIDED: frozenset({Actor.OWNER, Actor.KARIGAR}),
    EventType.JOB_ISSUED: frozenset({Actor.OWNER}),
    EventType.TOP_UP_ISSUED: frozenset({Actor.OWNER}),
    EventType.KARIGAR_CONFIRMED: frozenset({Actor.KARIGAR}),
    EventType.KARIGAR_DISPUTED: frozenset({Actor.KARIGAR}),
    EventType.CORRECTION: frozenset({Actor.OWNER}),
    EventType.DUE_DATE_PROPOSED: frozenset({Actor.AGENT, Actor.KARIGAR, Actor.OWNER}),
    EventType.DUE_DATE_CHANGED: frozenset({Actor.OWNER}),
    EventType.DUE_DATE_REJECTED: frozenset({Actor.OWNER}),
    EventType.CALL_COMPLETED: frozenset({Actor.AGENT}),
    EventType.NOTE_LOGGED: frozenset({Actor.AGENT, Actor.KARIGAR, Actor.OWNER}),
    EventType.PROBLEM_REPORTED: frozenset({Actor.AGENT, Actor.KARIGAR}),
    EventType.CALLBACK_REQUESTED: frozenset({Actor.AGENT, Actor.KARIGAR}),
    EventType.RETURN_LOGGED: frozenset({Actor.OWNER}),
    EventType.JOB_CLOSED: frozenset({Actor.OWNER}),
    EventType.LOSS_CHECKED: frozenset({Actor.SYSTEM}),
    EventType.SETTLEMENT_PROPOSED: frozenset({Actor.OWNER}),
    EventType.SETTLEMENT_APPROVED: frozenset({Actor.OWNER, Actor.KARIGAR}),
    EventType.SETTLEMENT_DISPUTED: frozenset({Actor.KARIGAR}),
    EventType.PAYMENT_RECORDED: frozenset({Actor.OWNER}),
    EventType.PAYMENT_CONFIRMED: frozenset({Actor.KARIGAR}),
    EventType.PAYMENT_MATCHED: frozenset({Actor.OWNER}),
    EventType.PAYMENT_DISPUTED: frozenset({Actor.KARIGAR}),
    EventType.HELPLINE_SIGNIN: frozenset({Actor.KARIGAR}),
    EventType.HELPLINE_LOCKOUT: frozenset({Actor.SYSTEM}),
    EventType.HELPLINE_PIN_SET: frozenset({Actor.KARIGAR}),
    EventType.HELPLINE_PIN_RESET: frozenset({Actor.OWNER}),
    EventType.KARIGAR_MARKED_READY: frozenset({Actor.KARIGAR}),
}

# Karigar-level events belong to no job: they sit in the hash chain but change no job state.
# Payload keys are a fixed allow-list, so a PIN, code, name or number cannot be smuggled in.
KARIGAR_LEVEL_PAYLOAD_KEYS: dict[EventType, frozenset[str]] = {
    EventType.HELPLINE_SIGNIN: frozenset({"call_ref", "first_time"}),
    EventType.HELPLINE_LOCKOUT: frozenset({"call_ref", "until"}),
    EventType.HELPLINE_PIN_SET: frozenset({"call_ref"}),
    EventType.HELPLINE_PIN_RESET: frozenset(),
}
READY_PAYLOAD_KEYS = frozenset({"call_ref", "version_seq"})

SETTLEMENT_OPTIONS = ("absorb", "gold_back", "adjust_pay")
PAYMENT_METHODS = ("cash", "upi", "bank", "other")
ISSUE_FIELDS = ("gross_mg", "fineness", "karat", "wastage_bp", "labour_paise", "item")
RETURN_FIELDS = ("piece_mg", "stones_mg", "scrap_mg", "dust_mg", "dust_recovered_fine_mg")


class TransitionError(ValueError):
    """An event that the job's current state does not allow."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Event:
    seq: int
    type: str
    payload: dict[str, Any]
    actor: str
    channel: str
    created_at: str
    job_id: str | None = None
    karigar_id: str | None = None


def _require(cond: bool, code: str, message: str) -> None:
    if not cond:
        raise TransitionError(code, message)


def new_state() -> dict[str, Any]:
    return {
        "job_id": None,
        "shop_id": None,
        "karigar_id": None,
        "job_no": None,
        "item": None,
        "karat": None,
        "fineness": None,
        "wastage_bp": 0,
        "labour_paise": 0,
        "due_date": None,
        "original_due_date": None,
        "occasion": None,
        "status": None,
        "issues": [],
        "version_seq": None,
        "confirmed_seq": None,
        "confirmations": [],
        "disputes": [],
        "returns": [],
        "closed_seq": None,
        "loss": None,
        "loss_seq": None,
        "settlement": None,
        "settlement_history": [],
        "payments": [],
        "due_proposals": [],
        "notes": [],
        "problems": [],
        "callbacks": [],
        "calls": [],
        "issued_at": None,
        "confirmed_at": None,
        "returned_at": None,
        "settled_at": None,
        "paid_at": None,
        "last_seq": None,
        "last_at": None,
    }


# ---------------------------------------------------------------- derived values


def issued_gross_mg(s: dict) -> int:
    return sum(i["gross_mg"] for i in s["issues"])


def returned_gross_mg(s: dict) -> int:
    return sum(return_event_mg(r) for r in s["returns"])


def return_event_mg(payload: dict) -> int:
    return returned_line_mg(*(payload.get(field, 0) for field in RETURN_FIELDS[:4]))


def gold_outstanding_mg(s: dict) -> int:
    """Gross balance before agreed wastage, whether the return is partial or final."""
    return max(issued_gross_mg(s) - returned_gross_mg(s), 0)


def gold_held_mg(s: dict) -> int:
    """Gold the karigar still holds for this job (gross, before the loss check)."""
    if s["closed_seq"] is not None:
        return 0
    return gold_outstanding_mg(s)


def settlement_adjust_paise(s: dict) -> int:
    st = s["settlement"]
    if not st or s["status"] not in (Status.SETTLED, Status.PAID):
        return 0
    return st["adjust_paise"]


def paid_paise(s: dict) -> int:
    return sum(p["amount_paise"] for p in s["payments"])


def owed_paise(s: dict) -> int | None:
    """What the shop owes the karigar for this job: labour +/- settlement - payments.

    None until the job is settled (labour is only payable on agreed numbers)."""
    if s["status"] not in (Status.SETTLED, Status.PAID):
        return None
    return s["labour_paise"] + settlement_adjust_paise(s) - paid_paise(s)


def is_open(s: dict) -> bool:
    return s["closed_seq"] is None


def awaiting_confirmation(s: dict) -> bool:
    return is_open(s) and s["status"] == Status.ISSUED


def pending_due_proposal(s: dict) -> dict | None:
    for p in reversed(s["due_proposals"]):
        if p["status"] == "pending":
            return p
    return None


def pending_term_change(s: dict) -> dict | None:
    return next((p for p in s.get("term_changes", []) if p["status"] == "pending"), None)


def _terms_basis(s: dict) -> dict:
    # Notes/calls do not invalidate a read-back; accounting changes do.
    return {key: copy.deepcopy(s.get(key)) for key in (
        "version_seq", "loss_seq", "closed_seq", "status", "due_date", "issues", "returns",
        "labour_paise", "wastage_bp", "karat", "item", "settlement")}


def _apply_terms(s: dict, ev: Event, p: dict) -> None:
    if ev.type == EventType.TERMS_CHANGE_PROPOSED:
        _require(s["status"] not in (Status.SETTLED, Status.PAID), "already_settled", "settled terms cannot change")
        _require(pending_term_change(s) is None and pending_due_proposal(s) is None,
                 "proposal_pending", "answer the waiting change first")
        kind = p.get("kind")
        types = {"correction": EventType.CORRECTION, "top_up": EventType.TOP_UP_ISSUED,
                 "due_date": EventType.DUE_DATE_CHANGED}
        _require(kind in types, "bad_change", "unknown terms change")
        # Validate the proposed replacement without making it effective.
        probe = copy.deepcopy(s)
        _apply_followup(probe, types[kind], ev, p["payload"])
        s.setdefault("term_changes", []).append({
            "seq": ev.seq, "kind": kind, "payload": copy.deepcopy(p["payload"]),
            "reason": p.get("reason", ""), "status": "pending", "at": ev.created_at,
            "approvals": {"owner": ev.seq, "karigar": None}, "basis": _terms_basis(s),
        })
        return
    proposal = next((x for x in s.get("term_changes", []) if x["seq"] == p.get("proposal_seq")), None)
    _require(proposal is not None, "no_proposal", "no such terms change")
    _require(proposal["status"] == "pending", "proposal_closed", "this proposal is no longer pending")
    _require(s["status"] not in (Status.SETTLED, Status.PAID), "already_settled", "settled terms cannot change")
    _require(isinstance(p.get("approve"), bool), "bad_decision", "choose approve or reject")
    if not p["approve"]:
        proposal.update(status="rejected", decided_seq=ev.seq, rejected_by=ev.actor,
                        rejection_reason=p.get("reason", ""))
        return
    _require(proposal["basis"] == _terms_basis(s), "stale_proposal", "the agreed record changed; propose again")
    _require(proposal["approvals"][ev.actor] is None, "already_approved", "this side already approved")
    proposal["approvals"][ev.actor] = ev.seq
    if all(proposal["approvals"].values()):
        proposal.update(status="approved", decided_seq=ev.seq)
        kind = proposal["kind"]
        etype = {"correction": EventType.CORRECTION, "top_up": EventType.TOP_UP_ISSUED,
                 "due_date": EventType.DUE_DATE_CHANGED}[kind]
        _apply_followup(s, etype, ev, proposal["payload"])
        # Both parties accepted the replacement; no additional unilateral draft.
        if kind == "top_up" or (kind == "correction" and s["status"] == Status.ISSUED):
            s["confirmed_seq"] = s["version_seq"]
            s["confirmations"].append({"seq": ev.seq, "version_seq": s["version_seq"],
                                       "at": ev.created_at, "channel": ev.channel, "message_id": None})
            s["confirmed_at"] = ev.created_at
            s["status"] = Status.CONFIRMED


# ---------------------------------------------------------------- the reducer


def apply_event(state: dict | None, ev: Event) -> dict:
    """Validate `ev` against `state` and return the new state. Never mutates the input."""
    try:
        etype = EventType(ev.type)
    except ValueError as exc:
        raise TransitionError("unknown_event", f"unknown event type {ev.type!r}") from exc
    try:
        actor = Actor(ev.actor)
    except ValueError as exc:
        raise TransitionError("bad_actor", f"unknown actor {ev.actor!r}") from exc
    _require(actor in ALLOWED_ACTORS[etype], "not_allowed", f"{actor.value} cannot write {etype.value}")

    if etype in KARIGAR_LEVEL_PAYLOAD_KEYS:
        _require(ev.job_id is None, "not_karigar_level", f"{etype.value} belongs to a karigar, not a job")
        stray = set(ev.payload) - KARIGAR_LEVEL_PAYLOAD_KEYS[etype]
        _require(not stray, "bad_payload", f"{etype.value} cannot carry {sorted(stray)}")
        return state  # type: ignore[return-value]  # may be None: no job state is involved

    s = copy.deepcopy(state) if state is not None else new_state()
    p = ev.payload
    started = s["status"] is not None

    if etype is EventType.JOB_ISSUED:
        _require(not started, "already_issued", "this job was already issued")
        s.update(
            job_id=ev.job_id,
            karigar_id=ev.karigar_id,
            job_no=p["job_no"],
            item=p["item"],
            karat=p["karat"],
            fineness=p["fineness"],
            wastage_bp=p["wastage_bp"],
            labour_paise=p.get("labour_paise", 0),
            due_date=p["due_date"],
            original_due_date=p["due_date"],
            occasion=p.get("occasion"),
            status=Status.ISSUED,
            version_seq=ev.seq,
            issued_at=ev.created_at,
        )
        s["issues"].append(
            {"seq": ev.seq, "kind": "issue", "gross_mg": p["gross_mg"], "fineness": p["fineness"],
             "photo_ids": p.get("photo_ids", [])}
        )
    else:
        _require(started, "not_issued", "the job has not been issued yet")
        _apply_followup(s, etype, ev, p)

    s["last_seq"] = ev.seq
    s["last_at"] = ev.created_at
    return s


def _apply_followup(s: dict, etype: EventType, ev: Event, p: dict) -> None:
    status = s["status"]
    closed = s["closed_seq"] is not None

    if etype in (EventType.TERMS_CHANGE_PROPOSED, EventType.TERMS_CHANGE_DECIDED):
        _apply_terms(s, ev, p)
        return
    if pending_term_change(s) is not None and etype in (
        EventType.CORRECTION, EventType.TOP_UP_ISSUED, EventType.RETURN_LOGGED, EventType.JOB_CLOSED,
        EventType.SETTLEMENT_PROPOSED, EventType.SETTLEMENT_APPROVED, EventType.DUE_DATE_PROPOSED,
        EventType.DUE_DATE_CHANGED,
    ):
        raise TransitionError("proposal_pending", "resolve the proposed terms change before continuing")

    if etype is EventType.TOP_UP_ISSUED:
        _require(not closed, "job_closed", "the job is closed; issue a new job instead")
        s["issues"].append(
            {"seq": ev.seq, "kind": "top_up", "gross_mg": p["gross_mg"], "fineness": p["fineness"],
             "photo_ids": p.get("photo_ids", [])}
        )
        s["version_seq"] = ev.seq
        s["confirmed_seq"] = None
        s["status"] = Status.ISSUED

    elif etype is EventType.KARIGAR_CONFIRMED:
        _require(not closed, "job_closed", "the job is already closed")
        _require(status != Status.CONFIRMED, "already_confirmed", "already confirmed")
        _require(status != Status.DISPUTED, "disputed", "the owner must correct the parchi first")
        _require(p.get("version_seq") == s["version_seq"], "stale_version",
                 "this parchi was changed; please check the latest version")
        s["confirmed_seq"] = s["version_seq"]
        s["confirmations"].append({"seq": ev.seq, "version_seq": s["version_seq"], "at": ev.created_at,
                                   "channel": ev.channel, "message_id": p.get("message_id")})
        s["status"] = Status.CONFIRMED
        s["confirmed_at"] = ev.created_at

    elif etype is EventType.KARIGAR_MARKED_READY:
        stray = set(p) - READY_PAYLOAD_KEYS
        _require(not stray, "bad_payload", f"karigar_marked_ready cannot carry {sorted(stray)}")
        _require(not closed, "job_closed", "the job is already closed")
        _require(status == Status.CONFIRMED, "not_confirmed", "confirm the parchi before marking the job ready")
        s.setdefault("ready_marks", []).append({"seq": ev.seq, "at": ev.created_at, "channel": ev.channel,
                                                "version_seq": p.get("version_seq")})

    elif etype is EventType.KARIGAR_DISPUTED:
        _require(not closed, "job_closed", "the job is already closed")
        _require(p.get("version_seq") == s["version_seq"], "stale_version",
                 "this parchi was changed; please check the latest version")
        _require(status == Status.ISSUED, "already_confirmed" if status == Status.CONFIRMED else "disputed",
                 "this parchi was already answered")
        s["disputes"].append({"seq": ev.seq, "version_seq": s["version_seq"], "text": p.get("text", ""),
                              "audio_id": p.get("audio_id"), "at": ev.created_at, "channel": ev.channel,
                              "resolved_by_seq": None})
        s["status"] = Status.DISPUTED

    elif etype is EventType.CORRECTION:
        _apply_correction(s, ev, p)

    elif etype is EventType.DUE_DATE_PROPOSED:
        _require(not closed, "job_closed", "the job is already back")
        _require(pending_due_proposal(s) is None, "proposal_pending", "a date change is already waiting")
        s["due_proposals"].append({"seq": ev.seq, "proposal_id": p["proposal_id"], "new_date": p["new_date"],
                                   "old_date": s["due_date"], "reason": p.get("reason", ""),
                                   "by": ev.actor, "call_id": p.get("call_id"), "status": "pending",
                                   "at": ev.created_at, "risk": p.get("risk")})

    elif etype in (EventType.DUE_DATE_CHANGED, EventType.DUE_DATE_REJECTED):
        prop = pending_due_proposal(s)
        if p.get("proposal_id") is not None:
            _require(prop is not None and prop["proposal_id"] == p["proposal_id"], "no_proposal",
                     "no such date change is waiting")
        if etype is EventType.DUE_DATE_CHANGED:
            _require(not closed, "job_closed", "the job is already back")
            if prop is not None and p.get("proposal_id") == prop["proposal_id"]:
                prop["status"] = "approved"
                prop["decided_seq"] = ev.seq
            s["due_date"] = p["new_date"]
        else:
            _require(prop is not None, "no_proposal", "no date change is waiting")
            prop["status"] = "rejected"
            prop["decided_seq"] = ev.seq

    elif etype is EventType.CALL_COMPLETED:
        s["calls"].append({"seq": ev.seq, "call_id": p["call_id"], "direction": p.get("direction"),
                           "outcome": p.get("outcome"), "summary": p.get("summary", ""), "at": ev.created_at})

    elif etype is EventType.NOTE_LOGGED:
        s["notes"].append({"seq": ev.seq, "text": p["text"], "by": ev.actor, "channel": ev.channel,
                           "call_id": p.get("call_id"), "at": ev.created_at})

    elif etype is EventType.PROBLEM_REPORTED:
        s["problems"].append({"seq": ev.seq, "kind": p.get("kind", "other"), "text": p.get("text", ""),
                              "call_id": p.get("call_id"), "at": ev.created_at})

    elif etype is EventType.CALLBACK_REQUESTED:
        s["callbacks"].append({"seq": ev.seq, "who": p.get("who", "owner"), "call_id": p.get("call_id"),
                               "at": ev.created_at})

    elif etype is EventType.RETURN_LOGGED:
        _require(not closed, "job_closed", "the job is already closed")
        _require(status != Status.DISPUTED, "disputed", "resolve the karigar's dispute before logging a return")
        line = {"seq": ev.seq, "return_no": len(s["returns"]) + 1,
                "piece_mg": p.get("piece_mg", 0), "stones_mg": p.get("stones_mg", 0),
                "scrap_mg": p.get("scrap_mg", 0), "dust_mg": p.get("dust_mg", 0),
                "fineness": p.get("fineness", s["fineness"]), "dust_recovered_fine_mg": None,
                "photo_ids": p.get("photo_ids", {}), "huid": p.get("huid"),
                "unconfirmed_issue": status != Status.CONFIRMED,
                "at": ev.created_at}
        _require(line["stones_mg"] <= line["piece_mg"], "bad_weights", "stones cannot outweigh the piece")
        s["returns"].append(line)

    elif etype is EventType.JOB_CLOSED:
        _require(not closed, "job_closed", "the job is already closed")
        _require(len(s["returns"]) > 0, "no_returns", "log at least one return before closing the job")
        s["closed_seq"] = ev.seq
        s["status"] = Status.RETURNED
        s["returned_at"] = ev.created_at

    elif etype is EventType.LOSS_CHECKED:
        _require(closed, "not_closed", "close the job before the loss check")
        _require(status == Status.RETURNED, "already_checked", "the loss was already checked")
        s["loss"] = dict(p["result"], note=p.get("note"))
        s["loss_seq"] = ev.seq
        s["status"] = Status.LOSS_CHECKED

    elif etype is EventType.SETTLEMENT_PROPOSED:
        _require(status == Status.LOSS_CHECKED, "not_ready" if status != Status.SETTLED else "already_settled",
                 "settlement needs a loss check first" if status != Status.SETTLED else "already settled")
        _require(p["option"] in SETTLEMENT_OPTIONS, "bad_option", "unknown settlement option")
        _require(p.get("loss_seq") == s["loss_seq"], "stale_loss", "the loss check changed; review it again")
        adjust = p.get("adjust_paise", 0)
        limit = min(s["labour_paise"], s["loss"]["excess_value_paise"])
        _require(type(adjust) is int and -limit <= adjust <= 0, "bad_adjustment",
                 "a deduction cannot exceed the excess value or labour charge")
        _require(p["option"] == "adjust_pay" or adjust == 0, "bad_adjustment",
                 "only 'adjust against pay' changes the pay")
        gold = p.get("gold_back_mg", 0)
        returning_gold = p["option"] == "gold_back"
        _require(type(gold) is int and (0 < gold <= s["loss"]["excess_mg"] if returning_gold else gold == 0),
                 "bad_gold_back", "only gold back may return gold, up to the excess")
        if s["settlement"]:
            s["settlement_history"].append(s["settlement"])
        s["settlement"] = {"seq": ev.seq, "option": p["option"], "adjust_paise": adjust,
                           "gold_back_mg": gold, "loss_seq": p["loss_seq"],
                           "rate": p.get("rate"), "approvals": {"owner": None, "karigar": None},
                           "dispute": None, "at": ev.created_at}

    elif etype is EventType.SETTLEMENT_APPROVED:
        st = s["settlement"]
        _require(st is not None, "no_settlement", "nothing to approve yet")
        _require(status == Status.LOSS_CHECKED, "already_settled", "already settled")
        _require(p.get("proposal_seq") == st["seq"], "stale_proposal", "this settlement was replaced")
        side = p.get("side")
        _require(side == ev.actor, "not_allowed", "each side approves only for itself")
        _require(st["approvals"][side] is None, "already_approved", "already approved")
        _require(st["dispute"] is None, "disputed", "the karigar disputed this settlement")
        st["approvals"][side] = ev.seq
        if st["approvals"]["owner"] and st["approvals"]["karigar"]:
            s["status"] = Status.SETTLED
            s["settled_at"] = ev.created_at
            _maybe_paid(s, ev)

    elif etype is EventType.SETTLEMENT_DISPUTED:
        st = s["settlement"]
        _require(st is not None, "no_settlement", "nothing to dispute")
        _require(status == Status.LOSS_CHECKED, "already_settled", "already settled")
        _require(p.get("proposal_seq") == st["seq"], "stale_proposal", "this settlement was replaced")
        _require(st["approvals"]["karigar"] is None, "already_approved", "already approved")
        _require(st["dispute"] is None, "disputed", "already disputed")
        st["dispute"] = {"seq": ev.seq, "text": p.get("text", ""), "at": ev.created_at}
        if p.get("audio_id"):
            st["dispute"]["audio_id"] = p["audio_id"]

    elif etype is EventType.PAYMENT_RECORDED:
        _require(status in (Status.SETTLED, Status.PAID), "not_settled", "record payments after settlement")
        amount = p["amount_paise"]
        _require(type(amount) is int and amount > 0, "bad_amount", "amount must be more than zero")
        owed = owed_paise(s) or 0
        _require(amount <= owed, "overpayment", "this is more than what is owed")
        s["payments"].append({"seq": ev.seq, "payment_no": len(s["payments"]) + 1, "amount_paise": amount,
                              "date": p["date"], "method": p["method"], "reference": p.get("reference"),
                              "dispute": None, "at": ev.created_at})
        _maybe_paid(s, ev)

    elif etype in (EventType.PAYMENT_CONFIRMED, EventType.PAYMENT_MATCHED):
        payment = next((x for x in s["payments"] if x["seq"] == p.get("payment_seq")), None)
        _require(payment is not None, "no_payment", "no such payment")
        field = "confirmed" if etype is EventType.PAYMENT_CONFIRMED else "bank_match"
        _require(payment.get(field) is None, "already_verified", "payment verification is already recorded")
        if etype is EventType.PAYMENT_CONFIRMED:
            _require(payment["dispute"] is None, "disputed", "this payment is disputed")
        evidence = {"seq": ev.seq, "at": ev.created_at}
        if etype is EventType.PAYMENT_MATCHED:
            _require(payment["method"] in ("upi", "bank"), "bad_method", "only UPI and bank payments can be matched")
            reference = p.get("statement_reference")
            _require(bool(reference), "reference_needed", "enter the bank statement reference")
            _require(not payment["reference"] or payment["reference"].casefold() == reference.casefold(),
                     "wrong_reference", "bank statement reference differs from the recorded payment")
            evidence["statement_reference"] = reference
        payment[field] = evidence

    elif etype is EventType.PAYMENT_DISPUTED:
        match = [x for x in s["payments"] if x["seq"] == p.get("payment_seq")]
        _require(bool(match), "no_payment", "no such payment")
        _require(match[0]["dispute"] is None, "disputed", "already disputed")
        match[0]["dispute"] = {"seq": ev.seq, "text": p.get("text", ""), "at": ev.created_at}


def _maybe_paid(s: dict, ev: Event) -> None:
    # Deductions are capped at the labour charge when proposed, so owed never goes below zero.
    if owed_paise(s) == 0:
        s["status"] = Status.PAID
        s["paid_at"] = ev.created_at


def _apply_correction(s: dict, ev: Event, p: dict) -> None:
    target = p.get("target_seq")
    changes: dict = p.get("changes") or {}
    _require(bool(changes), "empty_correction", "a correction must change something")
    _require(s["status"] not in (Status.SETTLED, Status.PAID), "already_settled",
             "a settled job cannot be corrected")

    issue = next((i for i in s["issues"] if i["seq"] == target), None)
    ret = next((r for r in s["returns"] if r["seq"] == target), None)
    _require(issue is not None or ret is not None, "bad_target", "a correction must point to an issue or return")

    if issue is not None:
        _require(s["closed_seq"] is None, "job_closed", "the job is closed; correct the return instead")
        unknown = set(changes) - set(ISSUE_FIELDS)
        _require(not unknown, "bad_field", f"cannot correct {sorted(unknown)}")
        for k in ("gross_mg", "fineness"):
            if k in changes:
                issue[k] = changes[k]
        for k in ("wastage_bp", "labour_paise", "item", "karat"):
            if k in changes:
                s[k] = changes[k]
        if "fineness" in changes and issue["kind"] == "issue":
            s["fineness"] = changes["fineness"]
        issue.setdefault("corrections", []).append(ev.seq)
        for d in s["disputes"]:
            if d["resolved_by_seq"] is None:
                d["resolved_by_seq"] = ev.seq
        # A corrected parchi is a new version: the karigar must confirm it again.
        s["version_seq"] = ev.seq
        s["confirmed_seq"] = None
        s["status"] = Status.ISSUED
    else:
        unknown = set(changes) - set(RETURN_FIELDS)
        _require(not unknown, "bad_field", f"cannot correct {sorted(unknown)}")
        for k, v in changes.items():
            ret[k] = v
        _require(ret["stones_mg"] <= ret["piece_mg"], "bad_weights", "stones cannot outweigh the piece")
        ret.setdefault("corrections", []).append(ev.seq)
        if s["status"] == Status.LOSS_CHECKED:
            # The numbers changed, so the loss is re-checked and any pending settlement is void.
            s["status"] = Status.RETURNED
            s["loss"] = None
            s["loss_seq"] = None
            if s["settlement"]:
                s["settlement_history"].append(dict(s["settlement"], voided_by=ev.seq))
                s["settlement"] = None


def rebuild(events: list[Event]) -> dict:
    state: dict | None = None
    for ev in events:
        state = apply_event(state, ev)
    if state is None:
        raise TransitionError("no_events", "no events for this job")
    return state
