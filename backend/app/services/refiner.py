"""The refiner's report on a job's dust and sweepings (brief 2.2 names refiners who recover gold from workshop scrap).

Dust is counted at gross weight and marked "not refined yet" until a refiner reports the fine gold actually
recovered. The owner sends the refiner a private link; the refiner enters that figure (and may attach the assay
slip). Nothing changes until the owner applies it: that adds a correction to the return, which runs the loss check
again and tells the karigar, like every other change. A settled job cannot change, so this happens before settling.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import insert, select, update

from app.context import AppContext
from app.core.realtime import shop_topic
from app.core.security import new_id, token_hash
from app.db import jobs, refiner_requests, shops, uploads, write_begin
from app.domain.job import Status
from app.domain.units import UnitError, format_mg, grams_to_mg
from app.services import jobs as cmd
from app.services.links import refiner_token, refiner_url
from app.services.store import unit_of_work


class RefinerError(ValueError):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def _job(conn, job_id: str, shop_id: str | None = None, *, lock: bool = False) -> dict[str, Any]:
    q = select(jobs).where(jobs.c.id == job_id)
    if shop_id:
        q = q.where(jobs.c.shop_id == shop_id)
    row = conn.execute(q.with_for_update() if lock else q).mappings().first()
    if row is None:
        raise RefinerError("not_found", "job not found", 404)
    return dict(row)


def _dust_return(state: dict) -> dict | None:
    """The latest return whose dust has not been refined yet."""
    for r in reversed(state.get("returns", [])):
        if r.get("dust_mg", 0) > 0 and r.get("dust_recovered_fine_mg") is None:
            return r
    return None


def _view(row: dict) -> dict[str, Any]:
    return {"id": row["id"], "created_at": row["created_at"], "fine_mg": row["fine_mg"], "note": row["note"],
            "upload_id": row["upload_id"], "reported_at": row["reported_at"], "applied_at": row["applied_at"]}


def create_request(ctx: AppContext, *, shop_id: str, job_id: str) -> dict[str, Any]:
    with write_begin(ctx.engine) as conn:
        st = _job(conn, job_id, shop_id, lock=True)["state"]
        if st["status"] not in (Status.RETURNED.value, Status.LOSS_CHECKED.value):
            raise RefinerError("not_ready", "send dust to a refiner after the return, before settling", 409)
        ret = _dust_return(st)
        if ret is None:
            raise RefinerError("no_dust", "this job has no unrefined dust", 409)
        existing = conn.execute(select(refiner_requests.c.id).where(
            refiner_requests.c.job_id == job_id, refiner_requests.c.return_seq == ret["seq"],
            refiner_requests.c.applied_at.is_(None)).order_by(refiner_requests.c.created_at).limit(1)).scalar()
        rid = existing or new_id("ref")
        token = refiner_token(ctx.settings, rid)
        if existing is None:
            conn.execute(insert(refiner_requests).values(id=rid, shop_id=shop_id, job_id=job_id, return_seq=ret["seq"],
                                                         token_hash=token_hash(token), created_at=ctx.clock.now_iso()))
    return {"id": rid, "url": refiner_url(ctx.settings, token), "dust_mg": ret["dust_mg"]}


def for_job(ctx: AppContext, job_id: str, conn, state: dict) -> list[dict[str, Any]]:
    """The job's refiner links (the owner can show one again: tokens are derived, not stored) and their reports."""
    rows = conn.execute(select(refiner_requests).where(refiner_requests.c.job_id == job_id)
                        .order_by(refiner_requests.c.created_at)).mappings().all()
    return job_refiner_view(ctx, state, rows)


def job_refiner_view(ctx: AppContext, state: dict, rows) -> list[dict[str, Any]]:
    dust = {r["seq"]: r.get("dust_mg", 0) for r in state.get("returns", [])}
    return [{**_view(dict(r)), "url": refiner_url(ctx.settings, refiner_token(ctx.settings, r["id"])),
             "dust_mg": dust.get(r["return_seq"], 0)} for r in rows]


def _by_token(conn, token: str, *, lock: bool = False) -> dict[str, Any]:
    if not token or len(token) > 64:
        raise RefinerError("not_found", "this refiner link is not valid", 404)
    query = select(refiner_requests).where(refiner_requests.c.token_hash == token_hash(token))
    row = conn.execute(query.with_for_update() if lock else query).mappings().first()
    if row is None:
        raise RefinerError("not_found", "this refiner link is not valid", 404)
    return dict(row)


def public_view(ctx: AppContext, token: str) -> dict[str, Any]:
    """What the refiner sees: the job number, the shop, the dust weight and purity. No karigar name or money."""
    with ctx.engine.connect() as conn:
        req = _by_token(conn, token)
        job = _job(conn, req["job_id"])
        shop = conn.execute(select(shops.c.name, shops.c.name_local).where(shops.c.id == req["shop_id"])).first()
    st = job["state"]
    ret = next((r for r in st["returns"] if r["seq"] == req["return_seq"]), None) or {}
    return {"job_no": st["job_no"], "shop": shop.name if shop else "", "shop_local": shop.name_local if shop else None,
            "dust_mg": ret.get("dust_mg", 0), "karat": st["karat"], "fineness": ret.get("fineness", st["fineness"]),
            "returned_at": ret.get("at"), "report": _view(req), "applied": req["applied_at"] is not None,
            "demo": ctx.settings.demo_mode}


def submit(ctx: AppContext, token: str, *, fine_g: str, note: str = "", photo: tuple[bytes, str] | None = None) \
        -> dict[str, Any]:
    try:
        fine_mg = grams_to_mg(str(fine_g).strip())
    except UnitError as exc:
        raise RefinerError("bad_weight", "enter the fine gold recovered in grams, up to 3 decimals") from exc
    with write_begin(ctx.engine) as conn:
        req = _by_token(conn, token, lock=True)
        if req["applied_at"]:
            raise RefinerError("already_applied", "the shop has already used this report", 409)
        job = _job(conn, req["job_id"])
        ret = next((r for r in job["state"]["returns"] if r["seq"] == req["return_seq"]), None)
        if ret is None:
            raise RefinerError("not_found", "the return this report is for is gone", 404)
        if not 0 <= fine_mg <= ret["dust_mg"]:
            dust = format_mg(ret["dust_mg"])
            raise RefinerError("bad_weight", f"fine gold cannot be more than the dust sent ({dust})")
        upload_id = req["upload_id"]
        if photo:
            stored = ctx.storage.save(photo[0], photo[1], kind="assay_slip")
            upload_id = new_id("up")
            conn.execute(insert(uploads).values(id=upload_id, shop_id=req["shop_id"], kind="assay_slip",
                                                content_type=stored.content_type, path=stored.path,
                                                sha256=stored.sha256, size=stored.size, reading=None,
                                                created_at=ctx.clock.now_iso()))
        conn.execute(update(refiner_requests).where(refiner_requests.c.id == req["id"]).values(
            fine_mg=fine_mg, note=(note or "").strip()[:300] or None, upload_id=upload_id,
            reported_at=ctx.clock.now_iso()))
    ctx.hub.publish(shop_topic(req["shop_id"]), {"kind": "refiner", "job_id": req["job_id"]})
    return {"ok": True, "fine_mg": fine_mg}


def apply_report(ctx: AppContext, *, shop_id: str, job_id: str, request_id: str) -> dict[str, Any]:
    with unit_of_work(ctx.engine) as uow:
        conn = uow.conn
        job = _job(conn, job_id, shop_id, lock=True)
        query = select(refiner_requests).where(refiner_requests.c.id == request_id, refiner_requests.c.job_id == job_id)
        req = conn.execute(query.with_for_update()).mappings().first()
        if req is None:
            raise RefinerError("not_found", "no such refiner report", 404)
        if req["fine_mg"] is None:
            raise RefinerError("not_reported", "the refiner has not reported yet", 409)
        if req["applied_at"]:
            raise RefinerError("already_applied", "this report is already applied", 409)
        ret = next((r for r in job["state"]["returns"] if r["seq"] == req["return_seq"]), None)
        if ret is None or ret.get("dust_recovered_fine_mg") is not None:
            raise RefinerError("stale_report", "this return has already been refined or removed", 409)
        out = cmd.correct(ctx, shop_id=shop_id, job_id=job_id, target_seq=req["return_seq"],
                          changes={"dust_recovered_fine_mg": req["fine_mg"]},
                          transaction=uow,
                          reason=f"Refiner's report: {format_mg(req['fine_mg'])} fine gold recovered from the dust")
        # A proposed correction is not yet an applied assay. Link it for the eventual
        # worker decision; the accepted old return/loss remains effective meanwhile.
        conn.execute(update(refiner_requests).where(refiner_requests.c.id == request_id)
                     .values(applied_seq=out.event["seq"],
                             applied_at=None if out.result == "pending" else ctx.clock.now_iso()))
    return {"ok": True, "status": out.job["status"], "loss": out.job.get("loss"), "result": out.result}
