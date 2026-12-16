"""Disposable jury tenants: never reset or overwrite an existing shop's records."""

from __future__ import annotations

import secrets
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel

from app.api.deps import ApiError, check_origin, enforce_rate_limit, get_ctx, require_demo, set_session, shop_owner
from app.context import AppContext
from app.core.security import new_id
from app.db import write_begin
from app.domain.units import receipt_code
from app.services import directory, jobs, pin
from app.services.links import parchi_url, portal_url

router = APIRouter(prefix="/api/demo/jury", dependencies=[Depends(require_demo)])


class JuryStartIn(BaseModel):
    language: Literal["en", "hi", "kn", "te"] = "en"


@router.post("/start", status_code=201)
def start(request: Request, response: Response, body: JuryStartIn | None = None, _shop_id: str = Depends(shop_owner),
          ctx: AppContext = Depends(get_ctx)):
    return _start_workspace(request, response, body, ctx)


@router.post("/enter", status_code=201)
def enter(request: Request, response: Response, body: JuryStartIn, ctx: AppContext = Depends(get_ctx)):
    """Issue a session for a new synthetic shop without accessing the seed shop."""
    check_origin(request, ctx)
    if ctx.settings.scheduler_enabled or ctx.settings.demo_nightly_reset:
        raise ApiError(409, "jury_requires_isolation", "Jury practice requires paused schedulers")
    if (ctx.settings.sarvam_enabled or ctx.settings.gemini_enabled
            or ctx.settings.gemini_api_key_secondary or ctx.settings.lyzr_api_key):
        raise ApiError(409, "jury_requires_offline", "Jury practice requires offline preview settings")
    return _start_workspace(request, response, body, ctx)


def _start_workspace(request: Request, response: Response, body: JuryStartIn | None, ctx: AppContext):
    """Create a fresh synthetic workspace and switch only this browser's owner session.

    Provider checks happen before any writes. A repeat creates a separate shop;
    it never calls seed/wipe, alters the shared clock or changes provider settings.
    """
    enforce_rate_limit(request, "jury_start", ctx.settings.jury_start_per_minute)
    if ctx.whatsapp.name != "simulator" or ctx.settings.telephony_provider != "browser":
        raise ApiError(409, "jury_requires_simulators", "Jury practice requires simulator WhatsApp and browser calls")
    if not ctx.settings.pin_pepper:
        raise ApiError(409, "jury_pin_unavailable", "Configure PIN_PEPPER before starting keypad practice")
    language = body.language if body else "en"
    today = ctx.clock.today()
    # +999 is deliberately non-dialable, matching the existing demo seed policy.
    phone = f"+999{secrets.randbelow(10**9):09d}"
    with write_begin(ctx.engine) as conn:
        shop_id = directory.create_shop(conn, ctx.clock, shop_id=new_id("shop_jury"),
                                        name="Jury practice · simulated gold",
                                        owner_name="Demo jeweller", language=language,
                                        passcode=secrets.token_urlsafe(24), loss_tolerance_mg=20)
        worker = directory.create_karigar(conn, ctx.clock, ctx.settings, shop_id=shop_id,
                                          name="Ramesh · jury practice", phone=phone, language=language,
                                          calls_consent=True, data_consent=True)
        directory.set_rate(conn, ctx.clock, shop_id=shop_id, day=today.isoformat(), karat=22,
                           paise_per_g=1_231_300, source="Demo fixture · not a live quote")
    pin.set_pin(ctx, worker["id"], "2468", call_ref="jury-practice")
    out = jobs.issue_job(ctx, shop_id=shop_id, karigar_id=worker["id"], item="haar", karat=22,
                         gross_mg=62_400, wastage_bp=800, labour_paise=2_500_000,
                         due_date=today + timedelta(days=3), channel="jury_demo")
    job_id = out.job["job_id"]
    portal = portal_url(ctx.settings, worker["id"])
    set_session(response, ctx, shop_id)
    response.headers["Cache-Control"] = "no-store"
    return {
        "demo": True, "shop_id": shop_id, "karigar_id": worker["id"], "job_id": job_id,
        "parchi_url": parchi_url(ctx.settings, job_id), "portal_url": portal,
        "phone_url": portal.replace("/k/", "/phone/", 1),
        "receipt": {"code": receipt_code(out.event["hash"]), "seq": out.event["seq"]},
        "pin_hint": "2468",
    }
