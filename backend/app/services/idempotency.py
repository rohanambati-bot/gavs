"""Exactly-once for actions a phone may send twice: an issue or a return saved while offline is queued on the phone
with an Idempotency-Key and sent when the network is back; if the first try reached the server but the answer was
lost, the retry gets the saved answer instead of creating a second record."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from fastapi import Request, Response
from sqlalchemy import insert, select
from sqlalchemy.exc import IntegrityError

from app.api.deps import ApiError
from app.context import AppContext
from app.db import idempotency_keys, write_begin

KEY = re.compile(r"^[A-Za-z0-9_-]{8,80}$")


def once(ctx: AppContext, request: Request, response: Response, shop_id: str, route: str, status: int,
         run: Callable[[], Any]) -> Any:
    key = request.headers.get("idempotency-key")
    if not key:
        return run()
    if not KEY.match(key):
        raise ApiError(400, "bad_idempotency_key", "Idempotency-Key must be 8 to 80 letters, digits, - or _")
    with ctx.engine.connect() as conn:
        seen = conn.execute(select(idempotency_keys).where(idempotency_keys.c.key == key)).mappings().first()
    if seen is not None:
        if seen["shop_id"] != shop_id or seen["route"] != route:
            raise ApiError(409, "idempotency_key_reused", "this Idempotency-Key was used for something else")
        response.status_code = seen["status"]
        response.headers["Idempotent-Replay"] = "true"
        return seen["response"]
    result = run()
    try:
        with write_begin(ctx.engine) as conn:
            conn.execute(insert(idempotency_keys).values(key=key, shop_id=shop_id, route=route, status=status,
                                                         response=result, created_at=ctx.clock.now_iso()))
    except IntegrityError:  # the same key raced in twice: the first answer stands
        pass
    return result
