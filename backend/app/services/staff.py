"""Individual shop sign-ins and the staff identity attached to ledger events."""

from contextvars import ContextVar
from dataclasses import dataclass

from sqlalchemy import select

from app.db import staff_accounts


@dataclass(frozen=True)
class StaffIdentity:
    id: str
    shop_id: str
    name: str


current_staff: ContextVar[StaffIdentity | None] = ContextVar("current_staff", default=None)


def active_account(engine, shop_id: str, staff_id: str):
    with engine.connect() as conn:
        return conn.execute(select(staff_accounts.c.id, staff_accounts.c.name).where(
            staff_accounts.c.shop_id == shop_id, staff_accounts.c.id == staff_id,
            staff_accounts.c.revoked_at.is_(None),
        )).first()
