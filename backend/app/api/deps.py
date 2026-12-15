"""Request plumbing: the app context, owner sessions, origin checks and rate limits."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from collections.abc import AsyncIterator

from fastapi import Depends, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from app.context import AppContext
from app.core.security import sign, unsign
from app.services.staff import StaffIdentity, active_account, current_staff

SESSION_COOKIE = "hgh_session"
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


class ApiError(HTTPException):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(status_code=status, detail={"code": code, "message": message})


def get_ctx(request: Request) -> AppContext:
    return request.app.state.ctx


def set_session(response: Response, ctx: AppContext, shop_id: str, *, staff_id: str | None = None) -> None:
    payload = {"shop": shop_id, "iat": int(time.time())}
    if staff_id is not None:
        payload["staff"] = staff_id
    value = sign(payload, ctx.settings.secret_key)
    response.set_cookie(SESSION_COOKIE, value, max_age=ctx.settings.session_max_age_s, httponly=True,
                        secure=ctx.settings.session_cookie_secure, samesite="lax", path="/")


def clear_session(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")


def check_origin(request: Request, ctx: AppContext) -> None:
    """Cookie-authenticated writes must come from our own web app (defence in depth beyond SameSite)."""
    if request.method not in UNSAFE:
        return
    origin = request.headers.get("origin")
    if origin is None:
        return  # same-origin fetches through the web app's proxy, server-to-server calls, tests
    allowed = {o.rstrip("/") for o in ctx.settings.cors_origins} | {ctx.settings.public_web_url.rstrip("/")}
    if origin.rstrip("/") not in allowed:
        raise ApiError(403, "bad_origin", "request from an unknown site")


def session_payload(request: Request, ctx: AppContext) -> dict | None:
    raw = request.cookies.get(SESSION_COOKIE)
    return unsign(raw, ctx.settings.secret_key, max_age_s=ctx.settings.session_max_age_s) if raw else None


async def owner_shop(request: Request, ctx: AppContext = Depends(get_ctx)) -> AsyncIterator[str]:
    payload = session_payload(request, ctx)
    if not payload or not payload.get("shop"):
        raise ApiError(401, "login_required", "please log in")
    check_origin(request, ctx)
    shop_id = payload["shop"]
    identity = None
    if staff_id := payload.get("staff"):
        row = await run_in_threadpool(active_account, ctx.engine, shop_id, staff_id)
        if row is None:
            raise ApiError(401, "login_required", "this staff sign-in has been revoked")
        identity = StaffIdentity(row.id, shop_id, row.name)
    request.state.staff = identity
    marker = current_staff.set(identity)
    try:
        yield shop_id
    finally:
        current_staff.reset(marker)


async def shop_owner(shop_id: str = Depends(owner_shop)) -> str:
    if current_staff.get() is not None:
        raise ApiError(403, "owner_required", "sign in with the shop owner account")
    return shop_id


def non_practice_shop(shop_id: str = Depends(owner_shop)) -> str:
    if shop_id.startswith("shop_jury_"):
        raise ApiError(403, "jury_isolated", "Administration is unavailable in a practice workspace")
    return shop_id


async def shop_admin(shop_id: str = Depends(shop_owner)) -> str:
    return non_practice_shop(shop_id)


class RateLimiter:
    """Sliding-window limiter per client and bucket. In-memory: enough for one instance."""

    def __init__(self) -> None:
        self._hits: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, bucket: str, limit: int, window_s: float = 60.0) -> bool:
        now = time.monotonic()
        with self._lock:
            q = self._hits[(key, bucket)]
            while q and now - q[0] > window_s:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


def client_key(request: Request) -> str:
    # Uvicorn resolves the client address using its trusted proxy configuration.
    return request.client.host if request.client else "unknown"


def enforce_rate_limit(request: Request, bucket: str, per_minute: int) -> None:
    limiter: RateLimiter = request.app.state.limiter
    if not limiter.hit(client_key(request), bucket, per_minute):
        raise ApiError(429, "rate_limited", "too many requests; wait a minute")


def limit(bucket: str, per_minute: int | None = None, *, login: bool = False):
    def dep(request: Request, ctx: AppContext = Depends(get_ctx)) -> None:
        if login:
            n = ctx.settings.login_rate_limit_per_minute
        elif bucket == "public":
            n = ctx.settings.public_rate_limit_per_minute
        else:
            n = per_minute or ctx.settings.rate_limit_per_minute
        enforce_rate_limit(request, bucket, n)

    return dep


def require_demo(ctx: AppContext = Depends(get_ctx)) -> None:
    if not ctx.settings.demo_mode:
        raise ApiError(404, "not_found", "not found")
