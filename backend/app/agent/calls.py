"""Placing, running and closing agent calls.

A call is a row in `calls` plus a small JSON state, so a turn can arrive over any transport (the
browser phone over HTTP, or a Plivo media stream) and pick up where the last one left off. Each
call ends with a structured outcome that is written to the job's timeline as `call_completed`.

Guardrails enforced here, not just promised:
 * calls only to karigars who gave consent at onboarding (timestamped);
 * only between the configured hours, at most N attempts per job per day;
 * every call says it is automated in its first sentence, and is recorded with a transcript.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from time import monotonic
from typing import Any

from sqlalchemy import and_, func, insert, select, update

from app.agent.brain import BrainPolicy
from app.agent.demo_brain import demo_policy, language_request, objection_reply, switch_reply, weight_objection
from app.agent.outbound_demo import OutboundDemoPolicy
from app.agent.policy import LANG_NAMES, Facts, LyzrPolicy, Reply, ScriptedPolicy
from app.agent.script import line, spoken_weight
from app.agent.tools import OUTCOMES, ToolBox
from app.agent.trace import append as append_trace
from app.agent.trace import make_step
from app.context import AppContext
from app.core.clock import parse_iso
from app.core.realtime import call_topic, karigar_topic, shop_topic
from app.core.security import new_id, token_hash
from app.db import calls, jobs, karigars, shops, write_begin
from app.domain.job import EventType, issued_gross_mg
from app.i18n import fmt_date, item_name
from app.services import jobs as cmd
from app.services.directory import display_name
from app.services.names import script_name

log = logging.getLogger(__name__)

RING_TIMEOUT = timedelta(seconds=60)
PURPOSES = ("due_tomorrow", "overdue", "unconfirmed", "inbound", "manual")


class CallRefused(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class Turn:
    role: str  # agent | karigar
    text: str
    at: str


def call_token(ctx: AppContext, call_id: str) -> str:
    """The browser phone's key for one call, derived from the server secret (nothing to store or rotate)."""
    from app.services.links import _derive

    return _derive(ctx.settings, "call", call_id)


def _within_hours(ctx: AppContext) -> bool:
    now = ctx.clock.local_now().time()
    return time(ctx.settings.call_hours_start) <= now < time(ctx.settings.call_hours_end)


def attempts_today(ctx: AppContext, job_id: str, purpose: str) -> int:
    with ctx.engine.connect() as conn:
        return conn.execute(select(func.count()).select_from(calls).where(and_(
            calls.c.job_id == job_id, calls.c.purpose == purpose,
            calls.c.attempt_date == ctx.clock.today().isoformat()))).scalar() or 0


def place_call(ctx: AppContext, *, job_id: str, purpose: str, enforce_hours: bool = True,
               bypass_attempt_cap: bool = False) -> dict[str, Any]:
    """Create the call and ring the karigar. Returns {"call_id", "token"} for the browser transport."""
    if purpose not in PURPOSES or purpose == "inbound":
        raise CallRefused("bad_purpose", "unknown call purpose")
    expire_unanswered(ctx)
    with ctx.engine.connect() as conn:
        job = conn.execute(select(jobs).where(jobs.c.id == job_id)).mappings().first()
        if job is None:
            raise CallRefused("no_job", "job not found")
        if job["shop_id"].startswith("shop_jury_") and ctx.settings.telephony_provider != "browser":
            raise CallRefused("jury_requires_browser", "Jury practice never places real calls")
        k = conn.execute(select(karigars).where(karigars.c.id == job["karigar_id"])).mappings().one()
        busy = conn.execute(select(calls.c.id).where(and_(calls.c.karigar_id == k["id"],
                                                          calls.c.status.in_(("ringing", "in_progress"))))).first()
    if k["erased_at"] or not k["phone"]:
        raise CallRefused("no_phone", "this karigar has no phone number on record")
    if not k["calls_consent_at"]:
        raise CallRefused("no_consent", "this karigar has not agreed to agent calls")
    if enforce_hours and not _within_hours(ctx):
        raise CallRefused("outside_hours", "agent calls only run during working hours")
    if not bypass_attempt_cap and attempts_today(ctx, job_id, purpose) >= ctx.settings.call_max_attempts_per_day:
        raise CallRefused("too_many_attempts", "two tries today already; a WhatsApp message goes instead")
    if busy:
        raise CallRefused("line_busy", "a call with this karigar is already in progress")

    transport = ctx.settings.telephony_provider
    call_id = new_id("call")
    token = call_token(ctx, call_id)
    with write_begin(ctx.engine) as conn:
        conn.execute(insert(calls).values(
            id=call_id, shop_id=job["shop_id"], job_id=job_id, karigar_id=k["id"], direction="outbound",
            purpose=purpose, transport=transport, status="ringing", token_hash=token_hash(token),
            attempt_date=ctx.clock.today().isoformat(), transcript=[], state={}, created_at=ctx.clock.now_iso(),
        ))
    ring = {"kind": "call_ringing", "call_id": call_id, "token": token, "purpose": purpose, "job_id": job_id}
    if ctx.telephony is not None:
        try:
            provider_id = ctx.telephony.place_call(ctx, call_id=call_id, to_phone=k["phone"])
        except Exception as exc:
            _finish(ctx, call_id, "failed", None, f"Could not place the call: {exc.__class__.__name__}")
            raise CallRefused("provider_failed", "the phone provider refused the call") from exc
        with write_begin(ctx.engine) as conn:
            conn.execute(update(calls).where(calls.c.id == call_id).values(provider_call_id=provider_id))
    ctx.hub.publish(karigar_topic(k["id"]), ring)
    ctx.hub.publish(shop_topic(job["shop_id"]), {"kind": "call", "call_id": call_id, "status": "ringing",
                                                 "job_id": job_id})
    return {"call_id": call_id, "token": token, "transport": transport}


def re_ring(ctx: AppContext, call_id: str) -> dict[str, Any]:
    """Re-send the live ring notification for an active ringing call (used by Demo controls)."""
    call = _load(ctx, call_id)
    if call["status"] != "ringing":
        raise CallRefused("not_ringing", "this call is not ringing")
    token = call_token(ctx, call_id)
    ring = {"kind": "call_ringing", "call_id": call_id, "token": token,
            "purpose": call["purpose"], "job_id": call["job_id"]}
    ctx.hub.publish(karigar_topic(call["karigar_id"]), ring)
    ctx.hub.publish(shop_topic(call["shop_id"]), {"kind": "call", "call_id": call_id, "status": "ringing",
                                                 "job_id": call["job_id"]})
    return {"call_id": call_id, "token": token, "transport": call["transport"]}


def start_inbound(ctx: AppContext, *, from_phone: str, transport: str = "browser",
                  karigar_id: str | None = None, practice_shop: str | None = None,
                  voice_language: str | None = None) -> dict[str, Any]:
    """A karigar dials the line. Caller ID finds him; an unknown number hears a polite goodbye."""
    from app.services.directory import find_by_phone, get_karigar

    with ctx.engine.connect() as conn:
        if transport == "vobiz":
            # Only the authenticated outbound practice session can bind this worker.
            worker = get_karigar(conn, karigar_id) if karigar_id else None
            who = ("karigar", worker) if (worker and practice_shop and practice_shop.startswith("shop_jury_")
                                        and worker["shop_id"] == practice_shop and not worker["erased_at"]) else None
        else:
            who = find_by_phone(conn, from_phone, karigar_id=karigar_id)
    if who is None or who[0] != "karigar":
        return {"call_id": None, "token": None, "unknown": True, "lines": [line("hi", "unknown_caller")]}
    k = who[1]
    call_id = new_id("call")
    token = call_token(ctx, call_id)
    demo = transport == "vobiz"
    state = {"verified": True}
    if demo:
        state.update(outbound_demo=True, voice_language=voice_language)
    with write_begin(ctx.engine) as conn:
        conn.execute(insert(calls).values(
            id=call_id, shop_id=k["shop_id"], job_id=None, karigar_id=k["id"],
            direction="outbound" if demo else "inbound",
            purpose="inbound", transport=transport, status="in_progress", token_hash=token_hash(token),
            attempt_date=ctx.clock.today().isoformat(), transcript=[], state=state,  # PIN checked first
            created_at=ctx.clock.now_iso(), started_at=ctx.clock.now_iso(),
        ))
    reply = _run(ctx, call_id, None)
    return {"call_id": call_id, "token": token, "unknown": False, "lines": reply.lines, "ended": reply.end is not None}


# ------------------------------------------------------------------- the loop


def _load(ctx: AppContext, call_id: str) -> dict[str, Any]:
    with ctx.engine.connect() as conn:
        row = conn.execute(select(calls).where(calls.c.id == call_id)).mappings().first()
    if row is None:
        raise CallRefused("no_call", "call not found")
    return dict(row)


def call_by_token(ctx: AppContext, call_id: str, token: str) -> dict[str, Any] | None:
    if not token or len(token) > 64:
        return None
    with ctx.engine.connect() as conn:
        query = select(calls).join(karigars, karigars.c.id == calls.c.karigar_id).where(
            calls.c.id == call_id, calls.c.token_hash == token_hash(token), karigars.c.erased_at.is_(None))
        row = conn.execute(query).mappings().first()
    return dict(row) if row else None


def _facts(ctx: AppContext, call: dict[str, Any]) -> Facts:
    with ctx.engine.connect() as conn:
        k = conn.execute(select(karigars).where(karigars.c.id == call["karigar_id"])).mappings().one()
        shop = conn.execute(select(shops).where(shops.c.id == call["shop_id"])).mappings().one()
        state = conn.execute(select(jobs.c.state).where(jobs.c.id == call["job_id"])).scalar() \
            if call["job_id"] else None
    selected = (call["state"] or {}).get("voice_language") or k["language"]
    lang = selected if selected in ("hi", "en", "te", "kn") else "en"
    job = None
    if state:
        job = {"job_no": state["job_no"], "item": item_name(state["item"], lang).split(" (")[0],
               "weight": spoken_weight(issued_gross_mg(state)), "due": state["due_date"],
               "due_words": fmt_date(state["due_date"], lang), "karat": state["karat"],
               "wastage_percent": state["wastage_bp"] / 100, "occasion": state.get("occasion")}
    shop_name = shop["name_local"] if lang == "hi" and shop["name_local"] else shop["name"]
    who = display_name(dict(k), lang)
    if lang in ("hi", "te", "kn"):  # names are spoken in the script of the language of the call (never Latin in Hindi)
        who = script_name(ctx, k["name"], k["name_local"], lang)
        shop_name = script_name(ctx, shop["name"], shop["name_local"], lang)
    purpose = _manual_purpose(state, ctx.clock.today()) if call["purpose"] == "manual" else call["purpose"]
    return Facts(lang=lang, purpose=purpose,
                 name=who, shop=shop_name, today=ctx.clock.today(), job=job)


def _manual_purpose(state: dict | None, today) -> str:
    """"Call now" from the job page: what the agent says first follows the job, not a fixed "due tomorrow".
    Caught live on 4 Dec: a job two days late was told "it is due tomorrow"."""
    if not state:
        return "due_later"
    if state["status"] == "issued":
        return "unconfirmed"
    due = state["due_date"]
    if due < today.isoformat():
        return "overdue"
    return "due_tomorrow" if due == (today + timedelta(days=1)).isoformat() else "due_later"


def _policy(ctx: AppContext, st: dict[str, Any]):
    """Chosen once per call and kept. CALL_BRAIN=lyzr (default): Lyzr, then the script, and Gemini only when Lyzr is
    not set up; =gemini: Gemini, whose failed turns go to Lyzr, then to the script; =script: the script.
    Language, identity and PIN are never up to the model."""
    if st.get("outbound_demo"):
        # The carrier context's own keys (VOBIZ_GEMINI_API_KEY, VOBIZ_LYZR_API_KEY + VOBIZ_LYZR_AGENT_CALL).
        # CALL_BRAIN=script does not apply here: the practice call exists to show the AI (16 Dec 23:05 and 23:41
        # calls ran the script because Render had CALL_BRAIN=script). It orders the brains; the script stays last.
        return demo_policy(ctx, ctx.settings.call_brain) or OutboundDemoPolicy()
    if not st.get("policy"):
        mode = ctx.settings.call_brain
        lyzr_ok, gemini_ok = ctx.lyzr.ready("call"), ctx.gemini.enabled
        if mode == "lyzr" and lyzr_ok:
            st["policy"] = "lyzr"
        elif mode in ("lyzr", "gemini") and gemini_ok:
            st["policy"] = "brain"
        elif mode == "gemini" and lyzr_ok:
            st["policy"] = "lyzr"
        else:
            st["policy"] = "scripted"
    if st["policy"] == "brain":
        nxt = LyzrPolicy(ctx.lyzr) if ctx.lyzr.ready("call") else ScriptedPolicy()
        return BrainPolicy(ctx.gemini, fallback=nxt, model=ctx.settings.gemini_fast_model)
    if st["policy"] == "lyzr":
        next_model = None
        if getattr(ctx, "carrier_voice", False) and ctx.settings.call_brain == "lyzr" and ctx.gemini.enabled:
            next_model = BrainPolicy(ctx.gemini, fallback=ScriptedPolicy(), model=ctx.settings.gemini_fast_model)
        return LyzrPolicy(ctx.lyzr, next_model=next_model)
    return ScriptedPolicy()


def require_open_turn(call: dict) -> None:
    if call["status"] not in ("ringing", "in_progress"):
        raise CallRefused("call_over", "this call has ended")
    if needs_pin(call) and not (call["state"] or {}).get("verified"):
        raise CallRefused("pin_required", PIN_REQUIRED)


def _run(ctx: AppContext, call_id: str, said: str | None, *, keypad: bool = False) -> Reply:
    call = _load(ctx, call_id)
    require_open_turn(call)
    st = dict(call["state"] or {})
    f = _facts(ctx, call)
    tools = ToolBox(ctx, karigar_id=call["karigar_id"], call_id=call_id, job_id=call["job_id"])
    policy = _policy(ctx, st)
    outbound_demo = st.get("outbound_demo")
    job_id = call["job_id"]
    transcript = list(call["transcript"] or [])
    now = ctx.clock.now_iso()
    started = monotonic()
    if said is None:
        reply = policy.opening(st, f, tools)
        st["turn_info"] = {"via": "opening", "ms": 0, "errors": []}  # the first line is written by code, not by a model
    else:
        said = said.strip()[:500]
        tools.heard = said
        tools.agent_said = [x["text"] for x in transcript if x["role"] == "agent"]
        if outbound_demo:
            asked = None if keypad else language_request(said, st.get("voice_language") or f.lang)
            lang = st.get("voice_language") or f.lang
            if asked:
                reply = switch_reply(st, asked)
            elif not keypad and weight_objection(said):
                reply = objection_reply(st, lang, said, tools)
            else:
                reply = policy.respond(st, f, said, tools, keypad=keypad)
            if said:
                text = ("1" if said == "yes" else "2") if keypad else _mask_demo_numbers(said)
                caption = reply.understood or (text if f.lang == "en" else None)
                transcript.append({"role": "karigar", "text": text, "at": now, "english": caption})
        else:
            transcript.append({"role": "karigar", "text": said, "at": now})
            reply = policy.respond(st, f, said, tools)
    for index, spoken_line in enumerate(reply.lines):
        entry = {"role": "agent", "text": spoken_line, "at": ctx.clock.now_iso()}
        if outbound_demo:
            entry["english"] = reply.english[index]
        transcript.append(entry)
    if outbound_demo:
        if not job_id and st.get("demo_job"):
            job_id = tools.get_job(st["demo_job"])["id"]
        feed = st.setdefault("live_feed", [])
        if reply.understood:
            feed.append({"kind": "understood", "text": reply.understood})
        for action in tools.actions:
            feed.append({"kind": "action", "tool": action["tool"],
                         "text": action.get("text") or "Deadline proposal sent to the owner."})
        if reply.question:
            index = -2 if st.get("demo_keypad") and len(reply.lines) > 1 else -1
            feed.append({"kind": "question", "text": reply.english[index] or reply.lines[index]})
    st["actions"] = st.get("actions", []) + tools.actions
    info = st.pop("turn_info", None) or {"via": "lyzr" if st.get("policy") == "lyzr" else "script",
                                          "ms": int((monotonic() - started) * 1000), "errors": []}
    # WARNING level: the app configures no log handler, so INFO would never reach the Render log. No digits.
    log.warning("call %s turn via=%s ms=%s tools=%s lang=%s heard=%r", call_id, info["via"], info["ms"],
                [a["tool"] for a in tools.actions], st.get("voice_language") or f.lang,
                re.sub(r"[0-9०-९౦-౯೦-೯]", "#", said or "")[:160])
    steps = [x for x in (make_step(ctx.clock.now_iso(), "brain", **info),) if x]
    with write_begin(ctx.engine) as conn:
        conn.execute(update(calls).where(calls.c.id == call_id).values(transcript=transcript, state=st, job_id=job_id))
        append_trace(conn, call_id, steps)
    ctx.hub.publish(call_topic(call_id), {"kind": "turn", "call_id": call_id})
    ctx.hub.publish(shop_topic(call["shop_id"]), {"kind": "call", "call_id": call_id, "status": "in_progress",
                                                  "job_id": job_id})
    if reply.end:
        _finish(ctx, call_id, "completed", reply.end[0], reply.end[1])
    return reply


# Every outbound call on these transports verifies the karigar's PIN before any job detail is spoken. On the browser
# phone the language menu, name check and PIN run on the keypad screen over a WebSocket; once the PIN is right the
# call screen continues over HTTP. Plivo has no DTMF here and is not judge-facing.
PIN_GATED = ("browser", "plivo")


PIN_REQUIRED = "PIN required: use the keypad helpline"


def needs_pin(call: dict[str, Any]) -> bool:
    return call["direction"] == "outbound" and call["transport"] in PIN_GATED


def mark_answered(ctx: AppContext, call_id: str) -> None:
    """He picked up. Nothing is said about his jobs yet (the PIN comes first)."""
    with write_begin(ctx.engine) as conn:
        conn.execute(update(calls).where(and_(calls.c.id == call_id, calls.c.status == "ringing"))
                     .values(status="in_progress", started_at=ctx.clock.now_iso()))


def open_verified(ctx: AppContext, call_id: str) -> Reply:
    """His PIN was right: from here the agent may speak job details. Starts with the job, not with "who is this"."""
    mark_answered(ctx, call_id)
    call = _load(ctx, call_id)
    with write_begin(ctx.engine) as conn:
        state = {**(call["state"] or {}), "verified": True}
        conn.execute(update(calls).where(calls.c.id == call_id).values(state=state))
    return _run(ctx, call_id, None)


def answer(ctx: AppContext, call_id: str) -> Reply:
    call = _load(ctx, call_id)
    if call["status"] != "ringing":
        raise CallRefused("not_ringing", "this call is not ringing")
    if needs_pin(call):
        raise CallRefused("pin_required", PIN_REQUIRED)
    with write_begin(ctx.engine) as conn:
        conn.execute(update(calls).where(calls.c.id == call_id).values(status="in_progress",
                                                                       started_at=ctx.clock.now_iso()))
    return _run(ctx, call_id, None)


def say(ctx: AppContext, call_id: str, text: str) -> Reply:
    if not (text or "").strip():
        raise CallRefused("empty", "say something")
    return _run(ctx, call_id, text)



def _mask_demo_numbers(text: str) -> str:
    return re.sub(r"(?<![0-9])(?:[0-9][ .()\-]*){6,}([0-9]{4})(?![0-9])", r"…\1", text)


def demo_keypad_reply(ctx: AppContext, call_id: str, digit: str) -> Reply | None:
    state = _load(ctx, call_id)["state"] or {}
    if state.get("outbound_demo") and state.get("demo_keypad") and digit in ("1", "2"):
        return _run(ctx, call_id, "yes" if digit == "1" else "no", keypad=True)
    return None


def set_call_language(ctx: AppContext, call_id: str, lang: str) -> None:
    """Key 9 on a practice call: later turns are spoken, heard and answered in `lang`."""
    if lang not in ("en", "hi", "te", "kn"):
        return
    with write_begin(ctx.engine) as conn:
        st = dict(conn.execute(select(calls.c.state).where(calls.c.id == call_id)).scalar_one() or {})
        st["voice_language"] = lang
        if isinstance(st.get("brain_context"), dict):
            st["brain_context"] = {**st["brain_context"], "language": lang, "language_name": LANG_NAMES[lang]}
        conn.execute(update(calls).where(calls.c.id == call_id).values(state=st))


def demo_unclear_audio(ctx: AppContext, call_id: str) -> Reply | None:
    state = _load(ctx, call_id)["state"] or {}
    if state.get("outbound_demo") and not state.get("demo_keypad"):
        return _run(ctx, call_id, "")
    return None


def hang_up(ctx: AppContext, call_id: str, *, by: str = "karigar") -> None:
    call = _load(ctx, call_id)
    if call["status"] == "ringing":
        _finish(ctx, call_id, "no_answer", "no_answer", "Karigar did not pick up." if by != "decline" else
                "Karigar declined the call.")
    elif call["status"] == "in_progress":
        _finish(ctx, call_id, "completed", "callback_requested", "Call ended before an outcome; owner to follow up.")


def _finish(ctx: AppContext, call_id: str, status: str, outcome: str | None, summary: str) -> None:
    with write_begin(ctx.engine) as conn:
        row = conn.execute(select(calls).where(calls.c.id == call_id)).mappings().one()
        if row["status"] in ("completed", "no_answer", "failed"):
            return
        st = row["state"] or {}
        append_trace(conn, call_id, [x for x in (make_step(ctx.clock.now_iso(), "outcome", outcome=outcome or status),)
                                     if x])
        conn.execute(update(calls).where(calls.c.id == call_id).values(
            status=status, ended_at=ctx.clock.now_iso(), summary=summary,
            outcome={"outcome": outcome, "actions": st.get("actions", []), "policy": st.get("policy"),
                     "degraded": st.get("degraded")} if outcome else None))
    if row["job_id"] and outcome in OUTCOMES:
        cmd.agent_record(ctx, job_id=row["job_id"], etype=EventType.CALL_COMPLETED,
                         payload={"call_id": call_id, "direction": row["direction"], "outcome": outcome,
                                  "summary": summary[:300]})
    ctx.hub.publish(call_topic(call_id), {"kind": "ended", "call_id": call_id, "outcome": outcome})
    ctx.hub.publish(shop_topic(row["shop_id"]), {"kind": "call", "call_id": call_id, "status": status,
                                                 "job_id": row["job_id"], "outcome": outcome})
    ctx.hub.publish(karigar_topic(row["karigar_id"]), {"kind": "call_ended", "call_id": call_id})


def expire_unanswered(ctx: AppContext) -> int:
    """Ringing calls nobody picked up become no_answer (and count as an attempt)."""
    cutoff = ctx.clock.now() - RING_TIMEOUT
    with ctx.engine.connect() as conn:
        ringing = conn.execute(select(calls.c.id, calls.c.created_at).where(calls.c.status == "ringing")).all()
    n = 0
    for r in ringing:
        if parse_iso(r.created_at) < cutoff:
            _finish(ctx, r.id, "no_answer", "no_answer", "Karigar did not pick up.")
            n += 1
    return n


def call_view(ctx: AppContext, call: dict[str, Any]) -> dict[str, Any]:
    f = _facts(ctx, call)
    locked = needs_pin(call) and not (call["state"] or {}).get("verified")
    if locked:  # nothing about his jobs goes to a page that has not passed the PIN step
        return {"id": call["id"], "status": call["status"], "direction": call["direction"],
                "purpose": call["purpose"], "transcript": [], "summary": None, "outcome": None, "lang": f.lang,
                "shop": f.shop, "karigar": f.name, "job": None, "pin_required": PIN_REQUIRED,
                "trace": call.get("trace") or []}  # steps name no job, weight, date or digit
    return {"id": call["id"], "status": call["status"], "direction": call["direction"], "purpose": call["purpose"],
            "transcript": call["transcript"], "summary": call["summary"], "outcome": call["outcome"],
            "lang": f.lang, "shop": f.shop, "karigar": f.name, "job": f.job, "trace": call.get("trace") or [],
            **({"live_feed": call["state"].get("live_feed", []), "job_id": call["job_id"]}
               if (call["state"] or {}).get("outbound_demo") else {})}


__all__ = ["CallRefused", "Turn", "answer", "call_by_token", "call_view", "date", "datetime", "expire_unanswered",
           "hang_up", "place_call", "re_ring", "say", "start_inbound"]
