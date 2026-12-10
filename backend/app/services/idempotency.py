"""Exactly-once for actions a phone may send twice: an issue or a return saved while offline is queued on the phone
with an Idempotency-Key and sent when the network is back; if the first try reached the server but the answer was
lost, the retry gets the saved answer instead of creating a second record."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from typing import Any

from fastapi import Request, Response
from pydantic import BaseModel
from sqlalchemy import insert, select, text

from app.api.deps import ApiError
from app.context import AppContext
from app.db import idempotency_keys
from app.services.store import UnitOfWork, unit_of_work

KEY = re.compile(r"^[A-Za-z0-9_-]{8,80}$")


def once(ctx: AppContext, request: Request, response: Response, shop_id: str, route: str, status: int,
         body: BaseModel, run: Callable[[UnitOfWork], Any]) -> Any:
    key = request.headers.get("idempotency-key")
    if key is not None and not KEY.fullmatch(key):
        raise ApiError(400, "bad_idempotency_key", "Idempotency-Key must be 8 to 80 letters, digits, - or _")
    with unit_of_work(ctx.engine) as uow:
        if key is None:
            return run(uow)
        conn = uow.conn
        if conn.dialect.name == "postgresql":
            conn.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"idempotency:{key}"})
        fingerprint = hashlib.sha256(body.model_dump_json().encode()).hexdigest()
        seen = conn.execute(select(idempotency_keys).where(idempotency_keys.c.key == key)).mappings().first()
        if seen is not None:
            if seen["shop_id"] != shop_id or seen["route"] != route or seen["request_hash"] not in (None, fingerprint):
                raise ApiError(409, "idempotency_key_reused", "this Idempotency-Key was used for something else")
            response.status_code = seen["status"]
            response.headers["Idempotent-Replay"] = "true"
            return seen["response"]
        result = run(uow)
        conn.execute(insert(idempotency_keys).values(key=key, shop_id=shop_id, route=route, status=status,
                                                     request_hash=fingerprint, response=result,
                                                     created_at=ctx.clock.now_iso()))
        return result
