"""The karigar's verified work record: a credit history for an invisible workforce.

Only jobs both sides confirmed count. It shows totals only (jobs, on-time %, wastage vs agreed,
months active), never shop names, gold values or rupee amounts. Only the karigar can share it,
links expire after 7 days, and he can switch them all off at any time.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy import and_, insert, select, update

from app.context import AppContext
from app.core.clock import iso, parse_iso
from app.core.security import new_id, new_token, token_hash
from app.db import events, jobs, karigars, share_links, write_begin
from app.domain.job import Status
from app.domain.units import receipt_code
from app.services.links import record_url

SHARE_DAYS = 7


def _completed(state: dict) -> bool:
    return state["status"] in (Status.SETTLED, Status.PAID) and bool(state["confirmations"])


def work_record(ctx: AppContext, karigar_id: str, *, linked_ids: list[str] | None = None) -> dict[str, Any]:
    """Totals across every jeweller he works for (the same verified number at each shop). No shop names, gold
    values or rupee amounts: what a lender needs to decide whether to trust him, and nothing more."""
    from app.services.directory import linked_karigars

    with ctx.engine.connect() as conn:
        k = conn.execute(select(karigars).where(karigars.c.id == karigar_id)).mappings().first()
        rows = [dict(k)] if k else []
        if k:
            scope = None if ctx.settings.demo_mode and linked_ids is None else set(linked_ids or [])
            rows += linked_karigars(conn, dict(k), allowed_ids=scope)
        states = [s for r in rows for (s,) in conn.execute(select(jobs.c.state).where(jobs.c.karigar_id == r["id"]))]
        done = sorted((s for s in states if _completed(s)), key=lambda s: s["issued_at"])
        on_time = sum(1 for s in done if s["returned_at"][:10] <= s["original_due_date"]
                      or s["returned_at"][:10] <= s["due_date"])
        agreed_mg = sum(s["loss"]["agreed_wastage_mg"] for s in done if s.get("loss"))
        actual_mg = sum(max(s["loss"]["actual_loss_mg"], 0) for s in done if s.get("loss"))
        months = sorted({s["issued_at"][:7] for s in done})
        waits = []
        for s in done:
            if s["status"] == Status.PAID and s.get("settled_at") and s.get("payments") and s["payments"][-1].get("at"):
                waits.append(max((parse_iso(s["payments"][-1]["at"]) - parse_iso(s["settled_at"])).days, 0))
        upi = sum(1 for s in done for p in s.get("payments", []) if (p.get("method") or "").lower() == "upi")
        codes = []
        for s in done[-10:]:
            conf = s["confirmations"][-1]["seq"]
            h = conn.execute(select(events.c.hash).where(and_(events.c.job_id == s["job_id"], events.c.seq == conf))) \
                .scalar()
            if h:
                codes.append({"code": receipt_code(h), "month": s["issued_at"][:7]})
        head = conn.execute(select(events.c.seq, events.c.hash).where(events.c.shop_id == k["shop_id"])
                            .order_by(events.c.seq.desc()).limit(1)).first() if k else None
    return {
        "name": (k["name"] or "").split()[0] if k and not k["erased_at"] else "Karigar",
        "jobs_completed": len(done),
        "on_time_pct": round(100 * on_time / len(done)) if done else None,
        "wastage_vs_agreed_pct": round(100 * actual_mg / agreed_mg) if agreed_mg else None,
        "months_active": len(months),
        "first_month": months[0] if months else None,
        "jewellers": len({r["shop_id"] for r in rows if any(_completed(s) and s["karigar_id"] == r["id"]
                                                             for s in states)}),
        "paid_within_days": round(sum(waits) / len(waits), 1) if waits else None,
        "upi_payments": upi,
        "receipt_codes": codes,
        "fingerprint": receipt_code(head.hash) if head else None,
        "fingerprint_seq": head.seq if head else None,
        "as_of": ctx.clock.today().isoformat(),
        "demo": ctx.settings.demo_mode,
    }


def create_share(ctx: AppContext, karigar_id: str, *, linked_ids: list[str] | None = None) -> dict[str, Any]:
    token = new_token()
    now = ctx.clock.now()
    expires = now + timedelta(days=SHARE_DAYS)
    with write_begin(ctx.engine) as conn:
        conn.execute(insert(share_links).values(id=new_id("share"), karigar_id=karigar_id, token_hash=token_hash(token),
                                                linked_ids=linked_ids, created_at=iso(now), expires_at=iso(expires)))
    return {"url": record_url(ctx.settings, token), "expires_at": iso(expires), "token": token}


def revoke_all(ctx: AppContext, karigar_id: str) -> int:
    with write_begin(ctx.engine) as conn:
        res = conn.execute(update(share_links).where(and_(share_links.c.karigar_id == karigar_id,
                                                          share_links.c.revoked_at.is_(None)))
                           .values(revoked_at=ctx.clock.now_iso()))
    return res.rowcount or 0


def list_shares(ctx: AppContext, karigar_id: str) -> list[dict[str, Any]]:
    now = ctx.clock.now()
    with ctx.engine.connect() as conn:
        rows = conn.execute(select(share_links).where(share_links.c.karigar_id == karigar_id)
                            .order_by(share_links.c.created_at.desc())).mappings().all()
    return [{"id": r["id"], "created_at": r["created_at"], "expires_at": r["expires_at"],
             "active": r["revoked_at"] is None and parse_iso(r["expires_at"]) > now} for r in rows]


def resolve_share(ctx: AppContext, token: str) -> tuple[str, list[str] | None] | None:
    """karigar_id for a live share token, or None if unknown, expired or switched off."""
    if not token or len(token) > 64:
        return None
    with ctx.engine.connect() as conn:
        r = conn.execute(select(share_links).where(share_links.c.token_hash == token_hash(token))).mappings().first()
        if r is None or r["revoked_at"] is not None or parse_iso(r["expires_at"]) <= ctx.clock.now():
            return None
        k = conn.execute(select(karigars.c.erased_at).where(karigars.c.id == r["karigar_id"])).first()
        if k is None or k.erased_at:
            return None
        return r["karigar_id"], r["linked_ids"]


__all__ = ["create_share", "date", "list_shares", "resolve_share", "revoke_all", "work_record"]
