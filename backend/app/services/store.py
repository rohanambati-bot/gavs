"""The event store: validate -> chain -> append -> project, all inside one transaction.

`record_job_event` is the only way a job changes. It reads the job's current state, builds the
next event at the next sequence number, lets the domain reducer accept or refuse it, appends it
with its hash, and rewrites the job's summary row. Side effects (WhatsApp, live updates) are
queued on the unit of work and run only after the commit succeeds.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import Connection, Engine, func, insert, select, text, update

from app.core.clock import Clock
from app.db import anchors, events, jobs, write_begin
from app.domain.job import Event, TransitionError, apply_event, issued_gross_mg, rebuild
from app.domain.ledger import compute_hash, event_body, genesis_hash, verify_chain
from app.services.staff import current_staff


@dataclass
class UnitOfWork:
    conn: Connection
    _after: list[Callable[[], None]] = field(default_factory=list)
    # Rows read once per transaction by the message helpers (karigar, shop): each read is a ~90 ms round trip on
    # production. Lives only as long as this transaction.
    rows: dict[tuple[str, str], dict] = field(default_factory=dict)

    def after_commit(self, fn: Callable[[], None]) -> None:
        self._after.append(fn)


@contextmanager
def unit_of_work(engine: Engine) -> Iterator[UnitOfWork]:
    with write_begin(engine) as conn:
        uow = UnitOfWork(conn)
        yield uow
    for fn in uow._after:  # only reached when the transaction committed
        fn()


class JobNotFound(LookupError):
    pass


def _lock_chain(conn: Connection, shop_id: str) -> None:
    if conn.dialect.name == "postgresql":
        conn.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"events:{shop_id}"})
    # SQLite: the transaction began with BEGIN IMMEDIATE, so this connection already holds the write lock.


def _head(conn: Connection, shop_id: str) -> tuple[int, str]:
    row = conn.execute(
        select(events.c.seq, events.c.hash).where(events.c.shop_id == shop_id).order_by(events.c.seq.desc()).limit(1)
    ).first()
    return (row.seq, row.hash) if row else (0, genesis_hash(shop_id))


def append_event(
    conn: Connection,
    clock: Clock,
    *,
    shop_id: str,
    type: str,
    payload: dict[str, Any],
    actor: str,
    channel: str,
    job_id: str | None = None,
    karigar_id: str | None = None,
    validate: Callable[[Event], Any] | None = None,
) -> tuple[dict[str, Any], Any]:
    """Append one event to the shop's chain. `validate` sees the exact event before it is written
    and may raise to refuse it; its return value is passed back to the caller."""
    staff = current_staff.get()
    if actor == "owner" and staff is not None and staff.shop_id == shop_id:
        payload = {**payload, "staff": {"id": staff.id, "name": staff.name}}
    _lock_chain(conn, shop_id)
    head_seq, head_hash = _head(conn, shop_id)
    row: dict[str, Any] = {
        "seq": head_seq + 1, "shop_id": shop_id, "job_id": job_id, "karigar_id": karigar_id, "type": type,
        "payload": payload, "actor": actor, "channel": channel, "created_at": clock.now_iso(),
    }
    result = None
    if validate is not None:
        result = validate(Event(seq=row["seq"], type=type, payload=payload, actor=actor, channel=channel,
                                created_at=row["created_at"], job_id=job_id, karigar_id=karigar_id))
    row["prev_hash"] = head_hash
    row["hash"] = compute_hash(head_hash, event_body(row))
    conn.execute(insert(events).values(**row))
    return row, result


def record_karigar_event(
    conn: Connection, clock: Clock, *, shop_id: str, karigar_id: str, type: str, payload: dict[str, Any],
    actor: str, channel: str,
) -> dict[str, Any]:
    """Append a karigar-level event (no job). It still passes the reducer's checks."""
    row, _ = append_event(conn, clock, shop_id=shop_id, karigar_id=karigar_id, type=type, payload=payload,
                          actor=actor, channel=channel, validate=lambda ev: apply_event(None, ev))
    return row


def load_job_row(conn: Connection, job_id: str, *, shop_id: str | None = None) -> Any:
    q = select(jobs).where(jobs.c.id == job_id)
    if shop_id is not None:
        q = q.where(jobs.c.shop_id == shop_id)
    if conn.dialect.name == "postgresql":
        q = q.with_for_update()
    row = conn.execute(q).first()
    if row is None:
        raise JobNotFound(job_id)
    return row


def record_job_event(
    conn: Connection,
    clock: Clock,
    *,
    job_id: str,
    type: str,
    payload: dict[str, Any],
    actor: str,
    channel: str,
    new_job: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate and append a job event, then refresh the job's summary row.

    new_job carries the columns needed to create the jobs row on `job_issued`."""
    if new_job is None:
        job_row = load_job_row(conn, job_id)
        state, shop_id, karigar_id = job_row.state, job_row.shop_id, job_row.karigar_id
    else:
        state, shop_id, karigar_id = None, new_job["shop_id"], new_job["karigar_id"]

    row, new_state = append_event(
        conn, clock, shop_id=shop_id, job_id=job_id, karigar_id=karigar_id, type=type, payload=payload,
        actor=actor, channel=channel, validate=lambda ev: apply_event(state, ev),
    )
    new_state["shop_id"] = shop_id
    summary = {
        "status": new_state["status"], "due_date": new_state["due_date"], "issued_mg": issued_gross_mg(new_state),
        "state": new_state, "last_seq": row["seq"], "updated_at": row["created_at"],
    }
    if new_job is None:
        conn.execute(update(jobs).where(jobs.c.id == job_id).values(**summary))
    else:
        conn.execute(insert(jobs).values(id=job_id, shop_id=shop_id, karigar_id=karigar_id,
                                         job_no=new_job["job_no"], parchi_token_hash=new_job["parchi_token_hash"],
                                         **summary))
    return row, new_state


def next_job_no(conn: Connection, shop_id: str) -> int:
    _lock_chain(conn, shop_id)
    current = conn.execute(select(func.max(jobs.c.job_no)).where(jobs.c.shop_id == shop_id)).scalar()
    return (current or 0) + 1


def job_events(conn: Connection, job_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(select(events).where(events.c.job_id == job_id).order_by(events.c.seq)).mappings().all()
    return [dict(r) for r in rows]


def to_domain(row: dict[str, Any]) -> Event:
    return Event(seq=row["seq"], type=row["type"], payload=row["payload"], actor=row["actor"],
                 channel=row["channel"], created_at=row["created_at"], job_id=row["job_id"],
                 karigar_id=row["karigar_id"])


def rebuild_job_state(conn: Connection, job_id: str) -> dict[str, Any]:
    evs = job_events(conn, job_id)
    if not evs:
        raise JobNotFound(job_id)
    state = rebuild([to_domain(e) for e in evs])
    state["shop_id"] = evs[0]["shop_id"]
    return state


def chain_rows(conn: Connection, shop_id: str) -> Iterator[dict[str, Any]]:
    result = conn.execute(select(events).where(events.c.shop_id == shop_id).order_by(events.c.seq))
    for r in result.mappings():
        yield dict(r)


def witnessed_anchors(conn: Connection, shop_id: str) -> dict[int, str]:
    rows = conn.execute(select(anchors.c.seq, anchors.c.hash).where(anchors.c.shop_id == shop_id)).all()
    return {r.seq: r.hash for r in rows}


def verify_shop_chain(conn: Connection, shop_id: str, *, receipt_codes: dict[int, str] | None = None):
    witnessed = dict(receipt_codes or {})
    witnessed.update(witnessed_anchors(conn, shop_id))  # full fingerprints win over 8-char codes
    return verify_chain(shop_id, chain_rows(conn, shop_id), anchors=witnessed)


__all__ = [
    "JobNotFound",
    "TransitionError",
    "UnitOfWork",
    "append_event",
    "chain_rows",
    "job_events",
    "load_job_row",
    "next_job_no",
    "rebuild_job_state",
    "record_job_event",
    "record_karigar_event",
    "unit_of_work",
    "verify_shop_chain",
]
