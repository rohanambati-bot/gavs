"""Glue: adapts the real services to the HelplineBackend the state machine talks to."""

from __future__ import annotations

from dataclasses import replace

from sqlalchemy import select

from app.agent import calls
from app.agent.script import spoken_weight
from app.context import AppContext
from app.db import calls as calls_table
from app.db import jobs, karigars
from app.domain.job import Actor, EventType, issued_gross_mg, pending_term_change
from app.domain.units import format_mg, format_paise
from app.helpline.machine import HelplineSession
from app.helpline.ports import (
    ActionKind,
    ActionResult,
    DuesInfo,
    HelplineBackend,
    HelplineDisabled,
    JobInfo,
    KarigarInfo,
)
from app.helpline.prompts import get_audio, norm_lang, render
from app.helpline.terms import terms_readback
from app.i18n import item_name, t
from app.services import directory, notify, pin
from app.services import jobs as cmd
from app.services.names import script_name
from app.services.store import unit_of_work
from app.services.views import karigar_dues


class _Backend:
    def __init__(self, ctx: AppContext, call_id: str | None = None, karigar_id: str | None = None,
                 transport: str | None = None):
        self.ctx, self.call_id = ctx, call_id  # call_id: the outbound call this backend belongs to
        self.transport = transport
        self.karigar_id = karigar_id  # the shop's row when one number is a karigar at several shops

    def request_callback(self, karigar_id: str, call_ref: str) -> None:
        """Outbound call to a karigar with no PIN yet: tell the owner, and close the call as "callback requested"."""
        if not self.call_id:
            return
        with self.ctx.engine.connect() as conn:
            job_id = conn.execute(select(calls_table.c.job_id).where(calls_table.c.id == self.call_id)).scalar()
        if job_id:
            cmd.agent_record(self.ctx, job_id=job_id, etype=EventType.CALLBACK_REQUESTED,
                             payload={"who": "owner", "call_id": self.call_id, "reason": "no_pin"}, channel="phone")
        calls._finish(self.ctx, self.call_id, "completed", "callback_requested",
                      "The karigar has no PIN yet; the shop is asked to help him set one.")

    def ask_shop_to_call(self, karigar_id: str) -> None:
        with unit_of_work(self.ctx.engine) as uow:
            worker = directory.get_karigar(uow.conn, karigar_id)
            shop = directory.get_shop(uow.conn, worker["shop_id"])
            lang = norm_lang(shop["language"])
            name = directory.display_name(worker, lang)
            body = {
                "en": f"{name} asked for a call back from the shop.",
                "hi": f"{name} ने दुकान से फ़ोन करने के लिए कहा है।",
                "kn": f"{name} ಅಂಗಡಿಯಿಂದ ಕರೆ ಮಾಡಲು ಕೇಳಿದ್ದಾರೆ.",
                "te": f"{name} దుకాణం నుంచి ఫోన్ చేయమని కోరారు.",
            }[lang]
            notify.queue(uow, self.ctx, shop_id=worker["shop_id"], to_role="owner", kind="keypad_callback",
                         karigar_id=karigar_id, body=body)

    # --- who is calling
    def find_karigar(self, phone: str) -> KarigarInfo | None:
        with self.ctx.engine.connect() as conn:
            who = directory.find_by_phone(conn, phone, karigar_id=self.karigar_id)
        if who is None or who[0] != "karigar":
            return None
        return self._info_of(who[1])

    def karigar_of_call(self, call_id: str) -> KarigarInfo | None:
        """Who an outbound call is for (the language menu needs his saved language and shop)."""
        with self.ctx.engine.connect() as conn:
            kid = conn.execute(select(calls_table.c.karigar_id).where(calls_table.c.id == call_id)).scalar()
            k = directory.get_karigar(conn, kid) if kid else None
        return self._info_of(k) if k else None

    def _info_of(self, k: dict) -> KarigarInfo:
        with self.ctx.engine.connect() as conn:
            shop = directory.get_shop(conn, k["shop_id"])
        return KarigarInfo(id=k["id"], language=norm_lang(k["language"]), name=directory.display_name(k, k["language"]),
                           shop_language=norm_lang(shop["language"]),
                           language_chosen=bool(self.ctx.setting(f"lang_chosen:{k['id']}", False)))

    def set_language(self, karigar_id: str, lang: str) -> None:
        directory.set_karigar_language(self.ctx, karigar_id, lang)

    def names(self, karigar_id: str, lang: str) -> tuple[str, str]:
        with self.ctx.engine.connect() as conn:
            k = directory.get_karigar(conn, karigar_id)
            shop = directory.get_shop(conn, k["shop_id"])
        return (script_name(self.ctx, k["name"], k["name_local"], lang),
                script_name(self.ctx, shop["name"], shop["name_local"], lang))

    # --- PIN (the digits only pass through)
    def pin_state(self, karigar_id: str):
        return pin.pin_state(self.ctx, karigar_id)

    def pin_tries_left(self, karigar_id: str) -> int:
        return pin.tries_left(self.ctx, karigar_id)

    def redeem_setup_code(self, karigar_id: str, code: str, call_ref: str):
        return pin.redeem_setup_code(self.ctx, karigar_id, code, call_ref=call_ref)

    def set_pin(self, karigar_id: str, pin_digits: str, call_ref: str) -> None:
        pin.set_pin(self.ctx, karigar_id, pin_digits, call_ref=call_ref)

    def check_pin(self, karigar_id: str, pin_digits: str, call_ref: str):
        return pin.check_pin(self.ctx, karigar_id, pin_digits, call_ref=call_ref)

    def record_signin(self, karigar_id: str, call_ref: str, first_time: bool) -> None:
        pin.record_signin(self.ctx, karigar_id, call_ref=call_ref, first_time=first_time)

    # --- reads, scoped to this karigar
    def _states(self, karigar_id: str) -> list[dict]:
        with self.ctx.engine.connect() as conn:
            rows = [s for (s,) in conn.execute(select(jobs.c.state).where(jobs.c.karigar_id == karigar_id))]
        return sorted(rows, key=lambda s: s["due_date"])

    def _open_states(self, karigar_id: str) -> list[dict]:
        return [s for s in self._states(karigar_id) if s["closed_seq"] is None]

    def _info(self, s: dict, lang: str) -> JobInfo:
        return JobInfo(job_no=s["job_no"], item=item_name(s["item"], lang), weight=spoken_weight(issued_gross_mg(s)),
                       due_date=s["due_date"], version_seq=s["version_seq"])

    def _lang(self, karigar_id: str) -> str:
        with self.ctx.engine.connect() as conn:
            row = conn.execute(select(karigars.c.language).where(karigars.c.id == karigar_id)).first()
        return norm_lang(row[0] if row else None)

    def open_jobs(self, karigar_id: str) -> list[JobInfo]:
        lang = self._lang(karigar_id)
        return [self._info(s, lang) for s in self._open_states(karigar_id)]

    def dues(self, karigar_id: str) -> DuesInfo:
        with self.ctx.engine.connect() as conn:
            d = karigar_dues(conn, karigar_id)
        return DuesInfo(total_paise=d["total_paise"], lines=[(x["job_no"], x["owed_paise"]) for x in d["lines"]])

    def pickable(self, karigar_id: str, kind: ActionKind) -> list[JobInfo]:
        if kind in ("settlement", "payment"):
            return self._financial_pending(karigar_id, kind)
        lang = self._lang(karigar_id)
        out = []
        for s in self._open_states(karigar_id):
            # ready: confirmed, and no ready mark since the last issue (a mark's seq is above the issue's)
            marked = any(m["seq"] > s["version_seq"] for m in s.get("ready_marks", []))
            if (kind == "parchi" and s["status"] == "issued") or (kind == "ready" and s["status"] == "confirmed"
                                                                  and not marked):
                out.append(s)
        return [self._info(s, lang) for s in out]

    def _financial_pending(self, karigar_id: str, kind: ActionKind) -> list[JobInfo]:
        lang = self._lang(karigar_id)
        result = []
        for state in self._states(karigar_id):
            if kind == "settlement":
                proposal = pending_term_change(state)
                if proposal:
                    detail = terms_readback(proposal, lang)
                    if detail:
                        result.append(replace(self._info(state, lang), version_seq=proposal["seq"], detail=detail,
                                              terms_change=True))
                    continue
                st = state.get("settlement")
                if (state["status"] != "loss_checked" or not st or not st["approvals"]["owner"]
                        or st["approvals"]["karigar"] or st["dispute"]):
                    continue
                decision = t(lang, f"decision_{st['option']}", gold=format_mg(st["gold_back_mg"]),
                             amount=format_paise(-st["adjust_paise"], exact=True))
                result.append(replace(self._info(state, lang), version_seq=st["seq"], detail=decision,
                                      amount_paise=state["labour_paise"] + st["adjust_paise"]))
            else:
                if not state["payments"]:
                    continue
                payment = state["payments"][-1]
                if payment.get("dispute"):
                    continue
                result.append(replace(self._info(state, lang), version_seq=payment["seq"], due_date=payment["date"],
                                      amount_paise=payment["amount_paise"]))
        return result

    def respond(self, karigar_id: str, job: JobInfo, kind: ActionKind, agree: bool) -> ActionResult:
        state = next((s for s in self._states(karigar_id) if s["job_no"] == job.job_no), None)
        if state is None:
            return "not_eligible"
        job_id, seq = state["job_id"], job.version_seq
        reason = t(self._lang(karigar_id), "keypad_review")
        try:
            if kind == "settlement":
                if job.terms_change:
                    out = cmd.decide_term_change(self.ctx, job_id=job_id, proposal_seq=seq, approve=agree,
                                                 actor=Actor.KARIGAR, karigar_id=karigar_id, channel="keypad",
                                                 reason=reason)
                else:
                    out = cmd.karigar_settlement(self.ctx, job_id=job_id, approve=agree, proposal_seq=seq,
                                                 channel="keypad", karigar_id=karigar_id, text=reason)
            elif agree:
                out = cmd.verify_payment(self.ctx, job_id=job_id, payment_seq=seq, karigar_id=karigar_id,
                                         channel="keypad")
            else:
                out = cmd.karigar_dispute_payment(self.ctx, job_id=job_id, payment_seq=seq, karigar_id=karigar_id,
                                                  text=reason, channel="keypad")
        except cmd.CommandError as exc:
            return "stale" if exc.code in ("stale_proposal", "proposal_closed", "no_proposal") else "not_eligible"
        return {
            "approved": "done", "ok": "done", "disputed": "review", "rejected": "review", "stale_proposal": "stale",
            "already_disputed": "already", "already_verified": "already", "already_approved": "already",
        }.get(out.result, "not_eligible")

    # --- job actions
    def _job_id(self, karigar_id: str, job_no: int) -> str | None:
        return next((s["job_id"] for s in self._open_states(karigar_id) if s["job_no"] == job_no), None)

    def mark_ready(self, karigar_id: str, job_no: int, version_seq: int, call_ref: str) -> ActionResult:
        state = next((s for s in self._open_states(karigar_id) if s["job_no"] == job_no), None)
        if state is None:
            return "not_eligible"
        if state["version_seq"] != version_seq:
            return "stale"  # the parchi changed after he heard it
        try:
            out = cmd.karigar_mark_ready(self.ctx, job_id=state["job_id"], karigar_id=karigar_id, channel="keypad",
                                         call_ref=call_ref, version_seq=version_seq)
        except cmd.CommandError:
            return "not_eligible"
        return {"marked": "done", "already_marked": "already", "stale_version": "stale"}.get(out.result, "not_eligible")

    def confirm_parchi(self, karigar_id: str, job_no: int, version_seq: int, call_ref: str) -> ActionResult:
        job_id = self._job_id(karigar_id, job_no)
        if job_id is None:
            return "not_eligible"
        try:
            out = cmd.karigar_confirm(self.ctx, job_id=job_id, version_seq=version_seq, channel="keypad",
                                      karigar_id=karigar_id)
        except cmd.CommandError:
            return "not_eligible"
        return {"confirmed": "done", "already_confirmed": "already", "stale_version": "stale"}.get(out.result,
                                                                                                  "not_eligible")

    def start_ai_call(self, karigar_id: str, phone: str) -> str:
        transport = self.transport or self.ctx.settings.telephony_provider
        res = calls.start_inbound(self.ctx, from_phone=phone, transport=transport, karigar_id=karigar_id)
        return res["call_id"]


def build_backend(ctx: AppContext, call_id: str | None = None) -> HelplineBackend:
    if not ctx.settings.pin_pepper:
        raise HelplineDisabled("the helpline is disabled: PIN_PEPPER is not set")
    return _Backend(ctx, call_id)


def make_outbound_session(ctx: AppContext, call_id: str, *, now) -> HelplineSession:
    """The language menu, name check and PIN for a call WE placed. Raises HelplineDisabled without PIN_PEPPER:
    then no job detail may be spoken, so the caller must not run the agent."""
    backend = build_backend(ctx, call_id)
    who = backend.karigar_of_call(call_id)
    if who is None:
        raise HelplineDisabled("this call has no karigar")
    return HelplineSession(backend, from_phone="", call_ref=call_id, now=now, outbound=True, karigar=who)


def language_backend(ctx: AppContext) -> _Backend:
    """What an outbound agent call needs for its language menu (no PIN involved, so no pepper needed)."""
    return _Backend(ctx)


def make_session(ctx: AppContext, *, from_phone: str, call_ref: str, now,
                 karigar_id: str | None = None) -> HelplineSession:
    """One session per inbound call. Raises HelplineDisabled when PIN_PEPPER is unset."""
    backend = build_backend(ctx)
    backend.karigar_id = karigar_id
    return HelplineSession(backend, from_phone=from_phone, call_ref=call_ref, now=now)


def make_carrier_session(ctx: AppContext, shop_id: str, karigar_id: str, call_ref: str) -> HelplineSession:
    if not ctx.settings.pin_pepper or not shop_id.startswith("shop_jury_"):
        raise HelplineDisabled("No workspace PIN flow")
    backend = _Backend(ctx, transport="vobiz")
    with ctx.engine.connect() as conn:
        worker = directory.get_karigar(conn, karigar_id, shop_id=shop_id)
    if worker["erased_at"]:
        raise HelplineDisabled("No workspace worker")
    return HelplineSession(backend, from_phone="", call_ref=call_ref, now=ctx.clock.local_now,
                           karigar=backend._info_of(worker))


def prompt_audio(ctx: AppContext, key: str, vars_: dict, lang: str) -> bytes | None:
    return get_audio(ctx, key, vars_, lang)


def prompt_text(ctx: AppContext, key: str, vars_: dict, lang: str) -> str:
    return render(key, vars_, lang)
