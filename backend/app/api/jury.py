"""Disposable jury tenants: never reset or overwrite an existing shop's records."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from app.api import owner
from app.api.deps import ApiError, check_origin, enforce_rate_limit, get_ctx, require_demo, set_session, shop_owner
from app.context import AppContext
from app.services import jury_pool, views
from app.services.links import parchi_url, portal_url

router = APIRouter(prefix="/api/demo/jury", dependencies=[Depends(require_demo)])


class JuryStartIn(BaseModel):
    language: Literal["en", "hi", "kn", "te"] = "en"
    reservation: str | None = Field(default=None, max_length=2000)


@router.post("/start", status_code=201)
def start(request: Request, response: Response, body: JuryStartIn | None = None, _shop_id: str = Depends(shop_owner),
          ctx: AppContext = Depends(get_ctx)):
    return _start_workspace(request, response, body, ctx)


@router.post("/enter", status_code=201)
def enter(request: Request, response: Response, body: JuryStartIn, ctx: AppContext = Depends(get_ctx)):
    """Issue a session for a new synthetic shop without accessing the seed shop."""
    check_origin(request, ctx)
    _isolated(ctx)
    return _start_workspace(request, response, body, ctx)


def _isolated(ctx: AppContext) -> None:
    if ctx.settings.scheduler_enabled or ctx.settings.demo_nightly_reset:
        raise ApiError(409, "jury_requires_isolation", "Jury practice requires paused schedulers")
    if (ctx.settings.sarvam_enabled or ctx.settings.gemini_enabled
            or ctx.settings.gemini_api_key_secondary or ctx.settings.lyzr_api_key):
        raise ApiError(409, "jury_requires_offline", "Jury practice requires offline preview settings")


def _checks(request: Request, ctx: AppContext) -> None:
    if ctx.whatsapp.name != "simulator" or ctx.settings.telephony_provider != "browser":
        raise ApiError(409, "jury_requires_simulators", "Jury practice requires simulator WhatsApp and browser calls")
    if not ctx.settings.pin_pepper:
        raise ApiError(409, "jury_pin_unavailable", "Configure PIN_PEPPER before starting keypad practice")


def _start_workspace(request: Request, response: Response, body: JuryStartIn | None, ctx: AppContext):
    """Switch only this browser's owner session to a fresh synthetic workspace.

    Provider checks happen before any writes. Each visitor gets a separate shop (from the pre-built pool,
    a welcome-page reservation, or built now); it never calls seed/wipe, alters the shared clock or
    changes provider settings.
    """
    language = body.language if body else "en"
    entry = jury_pool.redeem(ctx, body.reservation if body else None, language)
    redeemed = entry is not None  # its first screen went to the browser with the reservation
    if entry is None:  # a reservation was built under the rate limit already
        enforce_rate_limit(request, "jury_start", ctx.settings.jury_start_per_minute)
        _checks(request, ctx)
        entry = jury_pool.take_or_build(ctx, language)
    shop_id, worker, job_id = entry["shop_id"], entry["karigar_id"], entry["job_id"]
    portal = portal_url(ctx.settings, worker)
    set_session(response, ctx, shop_id)
    response.headers["Cache-Control"] = "no-store"
    return {
        "demo": True, "shop_id": shop_id, "karigar_id": worker, "job_id": job_id,
        "parchi_url": parchi_url(ctx.settings, job_id), "portal_url": portal,
        "phone_url": portal.replace("/k/", "/phone/", 1),
        "receipt": entry["receipt"],
        "pin_hint": "2468",
        **({} if redeemed else {"bootstrap": _first_screen(ctx, shop_id)}),
    }


def _first_screen(ctx: AppContext, shop_id: str) -> dict:
    """The dashboard's first screen, so it renders without another round trip."""
    with ctx.engine.connect() as conn:
        today = views.today_view(ctx, conn, shop_id)
    return {"me": owner.me(shop_id=shop_id, ctx=ctx), "today": today}


@router.post("/reserve", status_code=201)
def reserve(request: Request, body: JuryStartIn, ctx: AppContext = Depends(get_ctx)):
    """Set a workspace aside while the visitor reads the welcome page. No session changes until /enter."""
    check_origin(request, ctx)
    _isolated(ctx)
    enforce_rate_limit(request, "jury_start", ctx.settings.jury_start_per_minute)
    _checks(request, ctx)
    entry = jury_pool.take_or_build(ctx, body.language)
    return {"reservation": jury_pool.reservation(ctx, entry), "language": body.language,
            "bootstrap": _first_screen(ctx, entry["shop_id"])}
