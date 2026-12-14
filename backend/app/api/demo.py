"""Demo controls: jump the clock, ring the phone, reset, and the tamper demo. Only mounted in
DEMO_MODE, and still behind the owner login."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import select

from app.agent import calls as agent_calls
from app.api.deps import ApiError, get_ctx, owner_shop, require_demo, shop_admin
from app.api.schemas import JumpIn, TamperIn
from app.context import AppContext
from app.core.clock import parse_iso
from app.db import calls, jobs
from app.domain.job import Status
from app.domain.units import grams_to_mg
from app.seed import RAMESH, demo_job_defaults
from app.services import jobs as cmd
from app.services import ledger, scheduler
from app.services.links import parchi_url, portal_url


def legacy_demo_shop(shop_id: str = Depends(owner_shop)) -> None:
    # These old controls move a process-wide clock or wipe the shared demo DB.
    # A disposable jury tenant must never reach them, even by direct API call.
    if shop_id.startswith("shop_jury_"):
        raise ApiError(403, "jury_isolated", "Use the jury guide; shared demo controls are disabled in this workspace")


router = APIRouter(prefix="/api/demo", dependencies=[Depends(require_demo), Depends(legacy_demo_shop)])


def _set_clock(ctx: AppContext, target_local: datetime) -> None:
    offset = ctx.clock.offset_to_reach(target_local)
    ctx.clock.set_offset(offset)
    ctx.put_setting("clock_offset_s", offset)


def _demo_job(ctx: AppContext, shop_id: str, job_id: str | None) -> dict:
    with ctx.engine.connect() as conn:
        q = select(jobs).where(jobs.c.shop_id == shop_id)
        if job_id:
            q = q.where(jobs.c.id == job_id)
        else:  # the job in play: Ramesh's latest that is not yet paid (the seeded ones are all paid)
            q = q.where(jobs.c.karigar_id == RAMESH, jobs.c.status != Status.PAID.value).order_by(jobs.c.job_no.desc())
        row = conn.execute(q.limit(1)).mappings().first()
    if row is None:
        raise ApiError(404, "no_job", "create the demo job first")
    return dict(row)


@router.get("/state")
def state(shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    agent_calls.expire_unanswered(ctx)
    with ctx.engine.connect() as conn:
        # Step 2 on the Demo page points at the job made in step 1, never at an old paid one from the seed.
        latest = conn.execute(select(jobs.c.id, jobs.c.state).where(jobs.c.shop_id == shop_id,
                                                                    jobs.c.karigar_id == RAMESH,
                                                                    jobs.c.status != Status.PAID.value)
                              .order_by(jobs.c.job_no.desc()).limit(1)).first()
        ringing = conn.execute(select(calls.c.id, calls.c.job_id, calls.c.purpose).where(
            calls.c.karigar_id == RAMESH, calls.c.status == "ringing")
            .order_by(calls.c.created_at.desc()).limit(1)).mappings().first()
    return {
        "now": ctx.clock.now_iso(), "local": ctx.clock.local_now().isoformat(timespec="minutes"),
        "offset_s": ctx.clock.offset_s,
        "ramesh_phone_url": portal_url(ctx.settings, RAMESH).replace("/k/", "/phone/"),
        "ramesh_portal_url": portal_url(ctx.settings, RAMESH),
        "demo_job": None if latest is None else {
            "id": latest.id, "job_no": latest.state["job_no"], "status": latest.state["status"],
            "due_date": latest.state["due_date"], "parchi_url": parchi_url(ctx.settings, latest.id)},
        "ringing": dict(ringing) if ringing else None,
        "tamper_target": ledger.demo_tamper_target(ctx, shop_id),
    }


@router.post("/create-job")
def create_job(shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    """The slide 6 job in one tap, in case the microphone fails on stage."""
    d = demo_job_defaults(ctx.clock.today())
    out = cmd.issue_job(ctx, shop_id=shop_id, **d)
    return {"job_id": out.job["job_id"], "parchi_url": parchi_url(ctx.settings, out.job["job_id"])}


@router.post("/jump")
def jump(body: JumpIn, shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    """Jump the clock to N days before the job's due date, then let the agent do its rounds now."""
    job = _demo_job(ctx, shop_id, body.job_id)
    due = date.fromisoformat(job["state"]["due_date"])
    target = datetime.combine(due - timedelta(days=body.days_before_due), datetime.min.time()).replace(
        hour=body.hour, minute=30)
    # Already past that moment (say, the job is due tomorrow and it is afternoon): keep the clock and ring now.
    moved = target.replace(tzinfo=ctx.clock.tz) >= ctx.clock.local_now()
    if moved:
        _set_clock(ctx, target)
    result = scheduler.tick(ctx, only_job=job["id"])
    return {"local": ctx.clock.local_now().isoformat(timespec="minutes"), "tick": result, "moved": moved}


@router.post("/clock/reset")
def clock_reset(shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    ctx.clock.set_offset(0)
    ctx.put_setting("clock_offset_s", 0)
    now = ctx.clock.now()
    with ctx.engine.connect() as conn:
        future_ringing = conn.execute(select(calls.c.id, calls.c.created_at)
                                      .where(calls.c.status == "ringing")).all()
    for row in future_ringing:
        if parse_iso(row.created_at) > now:
            agent_calls.hang_up(ctx, row.id)
    agent_calls.expire_unanswered(ctx)
    return {"local": ctx.clock.local_now().isoformat(timespec="minutes")}


@router.post("/ring")
def ring(shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    job = _demo_job(ctx, shop_id, None)
    if job["state"]["status"] not in (Status.ISSUED, Status.CONFIRMED):
        raise ApiError(409, "job_not_open", "the demo job is already back")
    agent_calls.expire_unanswered(ctx)
    with ctx.engine.connect() as conn:
        active = conn.execute(select(calls.c.id, calls.c.job_id, calls.c.status).where(
            calls.c.karigar_id == job["karigar_id"],
            calls.c.status.in_(("ringing", "in_progress")))
            .order_by(calls.c.created_at.desc()).limit(1)).mappings().first()
    if active:
        if active["status"] == "ringing" and active["job_id"] == job["id"]:
            agent_calls.re_ring(ctx, active["id"])
            return {"call_id": active["id"], "already_ringing": True}
        agent_calls.hang_up(ctx, active["id"])
    try:
        placed = agent_calls.place_call(ctx, job_id=job["id"], purpose="due_tomorrow",
                                        enforce_hours=False, bypass_attempt_cap=True)
    except agent_calls.CallRefused as exc:
        raise ApiError(409, exc.code, exc.message) from exc
    return {"call_id": placed["call_id"], "already_ringing": False}


@router.post("/tick")
def run_tick(shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    return scheduler.tick(ctx)


@router.post("/reset")
def reset(shop_id: str = Depends(shop_admin), ctx: AppContext = Depends(get_ctx)):
    from app.services.demo_reset import reset_demo

    out = reset_demo(ctx)
    return {"ok": True, "shop_id": out["shop_id"]}


@router.post("/tamper/app-edit")
def tamper_app(body: TamperIn, shop_id: str = Depends(shop_admin), ctx: AppContext = Depends(get_ctx)):
    seq = body.seq or ledger.demo_tamper_target(ctx, shop_id)
    if seq is None:
        raise ApiError(409, "nothing_to_edit", "log a return first")
    return {"seq": seq, "refused": ledger.try_app_edit(ctx, shop_id, seq)}


@router.post("/tamper/insider-edit")
def tamper_insider(body: TamperIn, shop_id: str = Depends(shop_admin), ctx: AppContext = Depends(get_ctx)):
    seq = body.seq or ledger.demo_tamper_target(ctx, shop_id)
    if seq is None:
        raise ApiError(409, "nothing_to_edit", "log a return first")
    try:
        return ledger.insider_edit(ctx, shop_id, seq, {"piece_mg": grams_to_mg(body.piece_g)})
    except PermissionError as exc:
        raise ApiError(409, "no_admin", str(exc)) from exc
