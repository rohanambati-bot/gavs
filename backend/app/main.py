"""FastAPI app factory. Run with: uv run uvicorn app.main:create_app --factory --port 8000"""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api import channels, demo, jury, owner, public, vobiz
from app.api.deps import RateLimiter
from app.config import Settings, get_settings
from app.context import AppContext, build_context
from app.services.demo_reset import NightlyReset
from app.services.directory import DirectoryError
from app.services.jobs import CommandError
from app.services.notify import Outbox
from app.services.scheduler import Scheduler

log = logging.getLogger("hgh")

_SECRET_IN_PATH = re.compile(
    r"([?&](?:k|token|sig)=)[^&\s\"]*|(/(?:telephony/(?:plivo|vobiz)/stream|sim/whatsapp|p|k|r|f|phone)/)[^/\s\"?]*")


class _RedactAccessLog(logging.Filter):
    """Link and call tokens travel as ?token=... (and webhook secrets as ?k=...); none of them may reach the logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(_SECRET_IN_PATH.sub(lambda m: (m[1] or m[2]) + "***", a) if isinstance(a, str) else a
                                for a in record.args)
        return True


for logger_name in ("uvicorn.access", "uvicorn.error"):
    logging.getLogger(logger_name).addFilter(_RedactAccessLog())


def create_app(settings: Settings | None = None, *, ctx: AppContext | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.ctx = ctx or build_context(settings)
        app.state.limiter = RateLimiter()
        sched = Scheduler(app.state.ctx)
        if settings.scheduler_enabled:
            sched.start()
        nightly = NightlyReset(app.state.ctx)
        nightly.start()
        for warning in settings.gemini_ladder_warnings():
            log.warning(warning)
        _maybe_seed(app.state.ctx)
        outbox = Outbox(app.state.ctx)
        outbox.start()
        log.info("Har Gram Hisab ready: whatsapp=%s telephony=%s speech=%s llm=%s demo=%s",
                 app.state.ctx.whatsapp.name, settings.telephony_provider, app.state.ctx.sarvam.enabled,
                 app.state.ctx.ai.available("extract"), settings.demo_mode)
        try:
            yield
        finally:
            outbox.stop()
            sched.stop()
            nightly.stop()

    if settings.vobiz_live_enabled:
        # HTTP client debug logs can carry callback URLs and account authentication metadata.
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("httpcore").setLevel(logging.WARNING)
    hosted = settings.app_env in {"prod", "jury"}
    app = FastAPI(title="Har Gram Hisab", version="0.1.0", lifespan=lifespan,
                  docs_url=None if hosted else "/api/docs",
                  openapi_url=None if hosted else "/api/openapi.json")
    app.add_middleware(GZipMiddleware, minimum_size=1000)  # event streams and audio are excluded by default
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                       allow_methods=["GET", "POST", "PUT", "DELETE"],
                       allow_headers=["Content-Type", "Idempotency-Key"])

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")  # link tokens never leak via Referer
        response.headers.setdefault("X-Frame-Options", "DENY")
        if hosted or request.url.path.startswith(("/api/p/", "/api/k/", "/api/r/", "/api/f/",
                                                                      "/api/calls/")):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.exception_handler(CommandError)
    async def _cmd_error(_: Request, exc: CommandError):
        return JSONResponse({"error": {"code": exc.code, "message": exc.message}}, status_code=exc.status)

    @app.exception_handler(DirectoryError)
    async def _dir_error(_: Request, exc: DirectoryError):
        return JSONResponse({"error": {"code": exc.code, "message": exc.message}}, status_code=400)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException):
        detail = exc.detail if isinstance(exc.detail, dict) else {"code": "error", "message": str(exc.detail)}
        return JSONResponse({"error": detail}, status_code=exc.status_code, headers=getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError):
        first = exc.errors()[0] if exc.errors() else {}
        field = ".".join(str(p) for p in first.get("loc", [])[1:]) or "request"
        msg = str(first.get("msg", "invalid input")).removeprefix("Value error, ")
        return JSONResponse({"error": {"code": "invalid", "message": f"{field}: {msg}", "field": field}},
                            status_code=422)

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception):
        log.exception("unhandled error")
        return JSONResponse({"error": {"code": "server_error", "message": "something went wrong; please try again"}},
                            status_code=500)

    @app.get("/api/health")
    @app.get("/health", include_in_schema=False)
    def health():
        c: AppContext = app.state.ctx
        return {"ok": True, "demo": c.settings.demo_mode, "whatsapp": c.whatsapp.name,
                "telephony": c.settings.telephony_provider, "speech": c.sarvam.enabled,
                "llm": c.ai.available("extract"), "lyzr": c.lyzr.ready("call")}

    @app.get("/api/ready", include_in_schema=False)
    def ready():
        try:
            with app.state.ctx.engine.connect() as conn:
                conn.execute(text("SELECT 1 FROM shops LIMIT 1"))
        except SQLAlchemyError:
            log.warning("Readiness check failed, database unavailable")
            return JSONResponse({"ok": False}, status_code=503)
        return {"ok": True}

    for r in (owner.router, public.router, channels.router, vobiz.router):
        app.include_router(r)
    if settings.demo_mode:
        if settings.app_env != "jury":
            app.include_router(demo.router)
        app.include_router(jury.router)
    return app


def _maybe_seed(ctx: AppContext) -> None:
    """First start in demo mode: load the simulated demo data."""
    if not ctx.settings.demo_mode or ctx.settings.app_env in {"test", "jury"}:
        return
    from sqlalchemy import select

    from app.db import shops
    from app.seed import seed_demo

    with ctx.engine.connect() as conn:
        if conn.execute(select(shops.c.id).limit(1)).first():
            return
    seed_demo(ctx)
    log.info("seeded simulated demo data")

