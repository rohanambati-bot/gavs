"""Verify, receipt-code checks, daily fingerprints and backups: the four layers that make the
record worth trusting.

1. Chain: every event's hash covers the one before it.
2. Database lock: UPDATE, DELETE and TRUNCATE on events are refused by triggers.
3. Outside witness: receipt codes and daily fingerprints already sit on the karigar's phone.
4. Separate backup and an open check: a nightly export, and a public "check a receipt code" page.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time_ns
from typing import Any

from sqlalchemy import and_, insert, or_, select, text

from app.context import AppContext
from app.core.clock import parse_iso
from app.core.security import new_id
from app.db import anchors, events, karigars, messages, shops, write_begin
from app.domain.ledger import compute_hash, event_body
from app.domain.units import format_mg, format_paise, normalise_receipt_code, receipt_code
from app.i18n import fmt_date
from app.services.store import UnitOfWork, unit_of_work, verify_shop_chain

REASONS = {
    "content_changed": "was changed after it was recorded",
    "missing_entry": "is missing: it was deleted",
    "broken_link": "does not link to the entry before it: entries were inserted or reordered",
    "rewritten": "no longer matches the fingerprint the karigar already holds: the log was rewritten",
}


def summarise_payload(etype: str, payload: dict) -> str:
    if etype == "return_logged":
        total = payload.get("piece_mg", 0) - payload.get("stones_mg", 0) + payload.get("scrap_mg", 0) + \
            payload.get("dust_mg", 0)
        return f"Recorded {format_mg(total)} returned (piece {format_mg(payload.get('piece_mg', 0))})"
    if etype in ("job_issued", "top_up_issued"):
        return f"Recorded {format_mg(payload.get('gross_mg', 0))} issued"
    if etype == "payment_recorded":
        return f"Recorded payment of {format_paise(payload.get('amount_paise', 0))}"
    if etype == "settlement_proposed":
        return f"Recorded settlement: {payload.get('option')} ({format_paise(-payload.get('adjust_paise', 0))})"
    if etype == "loss_checked":
        res = payload.get("result", {})
        return f"Recorded excess {format_mg(res.get('excess_mg', 0))}"
    return f"Recorded {etype.replace('_', ' ')}"


def _sent_receipt_filters():
    return (messages.c.direction == "out", messages.c.to_role == "karigar", messages.c.event_seq.is_not(None),
            messages.c.status.in_(("sent", "delivered", "read")))


def karigar_receipt_codes(conn, shop_id: str) -> dict[int, str]:
    """Codes that were actually sent to karigars: the outside witness, as our outbox remembers it."""
    rows = conn.execute(select(messages.c.event_seq, messages.c.receipt_code).where(
        messages.c.shop_id == shop_id, *_sent_receipt_filters())).all()
    return {r.event_seq: r.receipt_code for r in rows if r.receipt_code}


def latest_backup(ctx: AppContext, shop_id: str) -> Path | None:
    folder = Path(ctx.settings.backup_dir) / shop_id
    files = sorted(folder.glob("*.jsonl")) if folder.exists() else []
    return files[-1] if files else None


def _backup_copy(path: Path | None, seq: int) -> dict | None:
    if not path:
        return None
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            if row.get("seq") == seq:
                return row
    return None


def verify(ctx: AppContext, shop_id: str) -> dict[str, Any]:
    with ctx.engine.connect() as conn:
        codes = karigar_receipt_codes(conn, shop_id)
        result = verify_shop_chain(conn, shop_id, receipt_codes=codes)
        out: dict[str, Any] = {
            "ok": result.ok, "checked": result.checked, "head_seq": result.head_seq,
            "fingerprint": receipt_code(result.head_hash) if result.checked else None,
            "head_hash": result.head_hash, "witnessed": result.anchors_checked, "verified_at": ctx.clock.now_iso(),
        }
        if result.ok:
            return out
        brk = result.first_break
        row = conn.execute(select(events).where(and_(events.c.shop_id == shop_id, events.c.seq == brk.seq))) \
            .mappings().first()
        detail: dict[str, Any] = {"seq": brk.seq, "reason": brk.reason, "explanation": REASONS[brk.reason]}
        if row:
            row = dict(row)
            sent_code = codes.get(brk.seq) or receipt_code(row["hash"])
            detail.update(type=row["type"], job_id=row["job_id"], created_at=row["created_at"],
                          recorded=summarise_payload(row["type"], row["payload"]), receipt_code=sent_code,
                          current_code=receipt_code(compute_hash(row["prev_hash"], event_body(row))))
            original = _backup_copy(latest_backup(ctx, shop_id), brk.seq)
            if original and original.get("payload") != row["payload"]:
                detail["backup"] = summarise_payload(original["type"], original["payload"])
            day = fmt_date(row["created_at"][:10], "en")
            origin = "the karigar's receipt code was" if brk.seq in codes else "the stored entry code was"
            detail["message"] = (f"Entry {brk.seq} ({row['type']}, {day}) {REASONS[brk.reason]}. "
                                 f"{detail['recorded']}. {origin.capitalize()} {sent_code}.")
        else:
            detail["message"] = f"Entry {brk.seq} {REASONS[brk.reason]}."
        out["first_break"] = detail
        return out


def check_receipt_code(ctx: AppContext, code: str, *, practice_shop: str | None = None) -> dict[str, Any]:
    """Public check: does this code match an entry in a ledger, and is that entry intact?"""
    norm = normalise_receipt_code(code)
    if not norm:
        return {"valid_format": False, "matches": []}
    def visible(shop_id):
        return or_(~shop_id.startswith("shop_jury_", autoescape=True), shop_id == practice_shop)

    with ctx.engine.connect() as conn:
        rows = conn.execute(select(events, shops.c.name.label("shop_name")).join(shops, shops.c.id == events.c.shop_id)
                            .where(text("substr(events.hash, 1, 8) = :c"), visible(events.c.shop_id))
                            .params(c=norm.lower())).mappings().all()
        sent = conn.execute(select(messages.c.shop_id, messages.c.event_seq).where(
            messages.c.receipt_code == f"{norm[:4]}-{norm[4:]}", visible(messages.c.shop_id),
            *_sent_receipt_filters())).all()
        matches = []
        for r in rows:
            r = dict(r)
            intact = compute_hash(r["prev_hash"], event_body(r)) == r["hash"]
            local_date = parse_iso(r["created_at"]).astimezone(ctx.clock.tz).date().isoformat()
            matches.append({"shop": r["shop_name"], "seq": r["seq"], "type": r["type"],
                            "date": local_date, "intact": intact})
        # A code that was sent but no longer matches any entry means the entry was rewritten.
        present = {(row["shop_id"], row["seq"]) for row in rows}
        rewritten = {(s.shop_id, s.event_seq) for s in sent if (s.shop_id, s.event_seq) not in present}
    return {"valid_format": True, "code": f"{norm[:4]}-{norm[4:]}", "matches": matches,
            "sent_but_missing": len(rewritten)}


def record_fingerprint(ctx: AppContext, shop_id: str, *, send: bool = True) -> dict[str, Any] | None:
    """Store today's chain head as an anchor and send its code to the owner and active karigars."""
    from app.services import notify

    day = ctx.clock.today().isoformat()
    with unit_of_work(ctx.engine) as uow:
        head = uow.conn.execute(select(events.c.seq, events.c.hash).where(events.c.shop_id == shop_id)
                                .order_by(events.c.seq.desc()).limit(1)).first()
        if head is None:
            return None
        exists = uow.conn.execute(select(anchors).where(and_(anchors.c.shop_id == shop_id, anchors.c.day == day))) \
            .first()
        if exists:
            return {"day": day, "seq": exists.seq, "code": receipt_code(exists.hash), "already": True}
        uow.conn.execute(insert(anchors).values(shop_id=shop_id, day=day, seq=head.seq, hash=head.hash,
                                                sent_at=ctx.clock.now_iso()))
        if send:
            _send_fingerprint(uow, ctx, shop_id, day, head.seq, head.hash, notify)
    return {"day": day, "seq": head.seq, "code": receipt_code(head.hash), "already": False}


def _send_fingerprint(uow: UnitOfWork, ctx: AppContext, shop_id: str, day: str, seq: int, hsh: str, notify) -> None:
    from app.i18n import owner_t, t

    shop = uow.conn.execute(select(shops).where(shops.c.id == shop_id)).mappings().one()
    code = receipt_code(hsh)
    if shop["owner_phone"]:
        notify.queue(uow, ctx, shop_id=shop_id, to_role="owner", kind="fingerprint",
                     body=owner_t(shop["language"], "fingerprint", code=code, seq=seq))
    active = uow.conn.execute(select(karigars).where(and_(
        karigars.c.shop_id == shop_id, karigars.c.erased_at.is_(None),
        karigars.c.id.in_(select(events.c.karigar_id).where(and_(
            events.c.shop_id == shop_id, events.c.created_at >= day)))))).mappings().all()
    for k in active:
        notify.queue(uow, ctx, shop_id=shop_id, to_role="karigar", karigar_id=k["id"], kind="fingerprint",
                     body=t(k["language"], "fingerprint", code=code, seq=seq))


def run_backup(ctx: AppContext, shop_id: str) -> dict[str, Any]:
    """Nightly export of the shop's events to storage outside the main database."""
    folder = Path(ctx.settings.backup_dir) / shop_id
    folder.mkdir(parents=True, exist_ok=True)
    stamp = ctx.clock.now().strftime("%Y-%m-%dT%H%M%S")
    stem = f"{stamp}-{time_ns()}"
    path = folder / f"{stem}.jsonl"
    count, head = 0, None
    # The verifier discovers *.jsonl. Publish that file only after the entire export and manifest exist.
    with TemporaryDirectory(dir=folder) as staging:
        staged = Path(staging) / path.name
        with ctx.engine.connect() as conn, staged.open("w", encoding="utf-8") as fh:
            for r in conn.execute(select(events).where(events.c.shop_id == shop_id).order_by(events.c.seq)).mappings():
                fh.write(json.dumps(dict(r), ensure_ascii=False, sort_keys=True) + "\n")
                count += 1
                head = r["hash"]
        manifest = Path(staging) / f"{stem}.manifest.json"
        manifest.write_text(json.dumps(
            {"shop_id": shop_id, "events": count, "head_hash": head, "created_at": ctx.clock.now_iso()}))
        manifest.replace(folder / manifest.name)
        staged.replace(path)
    return {"path": str(path.name), "events": count, "fingerprint": receipt_code(head) if head else None}


# ------------------------------------------------------------------ demo only


def try_app_edit(ctx: AppContext, shop_id: str, seq: int) -> str:
    """Show the database lock: the app's own connection cannot rewrite an event."""
    try:
        with write_begin(ctx.engine) as conn:
            conn.execute(text("UPDATE events SET channel = 'edited' WHERE shop_id = :s AND seq = :q"),
                         {"s": shop_id, "q": seq})
    except Exception as exc:
        msg = str(getattr(exc, "orig", exc))
        return msg.splitlines()[0][:200]
    return "UNEXPECTED: the edit went through"


def insider_edit(ctx: AppContext, shop_id: str, seq: int, patch: dict) -> dict[str, Any]:
    """Demo of a database admin who bypasses the lock and quietly changes one weight."""
    from sqlalchemy import create_engine

    from app.db import SQLITE_TRIGGERS

    admin_engine = ctx.engine
    if ctx.engine.dialect.name == "postgresql":
        if not ctx.settings.database_admin_url:
            raise PermissionError("set DATABASE_ADMIN_URL to run the insider demo on Postgres")
        admin_engine = create_engine(ctx.settings.database_admin_url)
    with write_begin(admin_engine) as conn:
        row = conn.execute(select(events.c.payload, events.c.type).where(and_(
            events.c.shop_id == shop_id, events.c.seq == seq))).first()
        if row is None:
            raise LookupError("no such entry")
        payload = dict(row.payload) | patch
        if conn.dialect.name == "sqlite":
            conn.execute(text("DROP TRIGGER IF EXISTS events_no_update"))
            conn.execute(events.update().where(and_(events.c.shop_id == shop_id, events.c.seq == seq))
                         .values(payload=payload))
            conn.execute(text(SQLITE_TRIGGERS[0]))
        else:
            conn.execute(text("ALTER TABLE events DISABLE TRIGGER events_append_only"))
            conn.execute(events.update().where(and_(events.c.shop_id == shop_id, events.c.seq == seq))
                         .values(payload=payload))
            conn.execute(text("ALTER TABLE events ENABLE TRIGGER events_append_only"))
    return {"seq": seq, "type": row.type, "before": row.payload, "after": payload}


def demo_tamper_target(ctx: AppContext, shop_id: str) -> int | None:
    with ctx.engine.connect() as conn:
        row = conn.execute(select(events.c.seq).where(and_(events.c.shop_id == shop_id,
                                                           events.c.type == "return_logged"))
                           .order_by(events.c.seq.desc()).limit(1)).first()
    return row.seq if row else None


__all__ = ["check_receipt_code", "date", "new_id", "record_fingerprint", "run_backup", "verify"]
