"""Owner API: everything behind the shop login."""

from __future__ import annotations

import hashlib
from contextlib import nullcontext

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile
from sqlalchemy import insert, select

from app.agent import calls as agent_calls
from app.api.deps import (
    ApiError,
    clear_session,
    get_ctx,
    limit,
    non_practice_shop,
    owner_shop,
    set_session,
    shop_admin,
    shop_owner,
)
from app.api.schemas import (
    AskIn,
    CallIn,
    ConsentIn,
    CorrectionIn,
    DueDateIn,
    DueDecisionIn,
    JobIn,
    KarigarIn,
    LoginIn,
    ParseIn,
    PaymentIn,
    PaymentMatchIn,
    RateIn,
    ReturnIn,
    SettlementIn,
    ShopSettingsIn,
    SpeakIn,
    TermChangeDecisionIn,
    TopUpIn,
    UpiIn,
)
from app.context import AppContext
from app.core.security import new_id, verify_passcode
from app.db import calls, jobs, read_only, staff_accounts, uploads, write_begin
from app.domain.units import UnitError, grams_to_mg, rupees_to_paise
from app.integrations import lyzr_dictation
from app.integrations.gemini import LLMUnavailable
from app.integrations.sarvam import SpeechUnavailable
from app.integrations.storage import UploadRejected
from app.services import directory, ledger, pin, views, voice
from app.services import jobs as cmd
from app.services.staff import current_staff

router = APIRouter(prefix="/api")


def _detail(ctx: AppContext, shop_id: str, job_id: str, connection=None) -> dict:
    with (nullcontext(connection) if connection is not None else read_only(ctx.engine)) as conn:
        if conn.dialect.name == "postgresql":
            result = views.postgres_job_detail(ctx, conn, shop_id, job_id)
            if result is None:
                raise ApiError(404, "no_job", "job not found")
            return result
        row = conn.execute(select(jobs).where(jobs.c.id == job_id, jobs.c.shop_id == shop_id)).mappings().first()
        if row is None:
            raise ApiError(404, "no_job", "job not found")
        out = views.job_detail(ctx, conn, dict(row))
        from app.services import gst

        challan = gst.job_challan(ctx, conn, shop_id, out["state"])
        from app.services import refiner

        return {**out, "refiner": refiner.for_job(ctx, job_id, conn, out["state"]), "challan": challan}


# ----------------------------------------------------------------------- auth


@router.post("/auth/login", dependencies=[Depends(limit("login", login=True))])
def login(body: LoginIn, request: Request, response: Response, ctx: AppContext = Depends(get_ctx)):
    if ctx.settings.demo_mode and body.shop_id == "demo" and body.username is None:
        if body.passcode != "try-hisab":
            raise ApiError(401, "bad_login", "shop or passcode is wrong")
        from app.api.jury import JuryStartIn, enter

        practice = enter(request, response, JuryStartIn(language=ctx.settings.demo_language), ctx)
        return {"shop_id": practice["shop_id"], "name": "Jury practice · simulated gold"}
    with ctx.engine.connect() as conn:
        try:
            shop = directory.get_shop(conn, body.shop_id)
        except directory.DirectoryError:
            shop = None
        staff = None
        if shop and body.username:
            staff = conn.execute(select(staff_accounts).where(
                staff_accounts.c.shop_id == shop["id"], staff_accounts.c.username == body.username.lower(),
                staff_accounts.c.revoked_at.is_(None),
            )).mappings().first()
    account = staff if body.username else shop
    if account is None or not verify_passcode(body.passcode, account["passcode_hash"]):
        detail = "shop, username or passcode is wrong" if body.username else "shop or passcode is wrong"
        raise ApiError(401, "bad_login", detail)
    set_session(response, ctx, shop["id"], staff_id=staff["id"] if staff else None)
    return {"shop_id": shop["id"], "name": shop["name"]}


@router.post("/auth/logout")
def logout(response: Response):
    clear_session(response)
    return {"ok": True}


@router.get("/auth/me")
def me(shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    with ctx.engine.connect() as conn:
        shop = directory.get_shop(conn, shop_id)
    identity = current_staff.get()
    return {"shop_id": shop_id, "name": shop["name"], "name_local": shop["name_local"],
            "staff_name": identity.name if identity else None,
            "owner_name": shop["owner_name"], "language": shop["language"],
            "loss_tolerance_mg": shop["loss_tolerance_mg"], "demo": ctx.settings.demo_mode,
            "gstin": shop.get("gstin"),
            **({"live_phone": True} if ctx.settings.vobiz_live_enabled and ctx.vobiz and ctx.carrier_ctx
               and shop_id.startswith("shop_jury_") else {}),
            "integrations": {"whatsapp": ctx.whatsapp.name, "telephony": ctx.settings.telephony_provider,
                             "lyzr_dictation": lyzr_dictation.available(ctx),
                             "speech": ctx.sarvam.enabled, "llm": ctx.ai.available("extract"),
                             "ai": {"extract": ctx.ai.provider_for("extract"), "note": ctx.ai.provider_for("note"),
                                    "call": ctx.ai.provider_for("call"), "chat": ctx.ai.provider_for("chat"),
                                    "photo": "gemini" if ctx.gemini.enabled else None},
                             "lyzr": ctx.lyzr.status()}}


@router.put("/shop/settings")
def shop_settings(body: ShopSettingsIn, shop_id: str = Depends(shop_admin), ctx: AppContext = Depends(get_ctx)):
    from app.services import gst

    try:
        tol = grams_to_mg(body.loss_tolerance_g) if body.loss_tolerance_g else None
        gstin = gst.check_gstin(body.gstin) if body.gstin is not None else None
        with write_begin(ctx.engine) as conn:
            directory.update_shop_settings(conn, shop_id, loss_tolerance_mg=tol, language=body.language,
                                           gstin=gstin, clear_gstin=body.gstin == "")
    except (UnitError, directory.DirectoryError, gst.GstError) as exc:
        raise ApiError(400, getattr(exc, "code", "bad_value"), getattr(exc, "message", str(exc))) from exc
    return {"ok": True}


@router.get("/reports/itc04")
def itc04(fy: int, half: str = "all", shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    """A DRAFT ITC-04 (gold sent for job work and received back) as CSV, for the shop's CA."""
    from fastapi.responses import Response as RawResponse

    from app.services import gst

    if half not in ("1", "2", "all") or not 2020 <= fy <= 2100:
        raise ApiError(400, "bad_period", "fy is the year the financial year starts; half is 1, 2 or all")
    body, name = gst.itc04_csv(ctx, shop_id, fy, half)
    return RawResponse(body, media_type="text/csv; charset=utf-8",
                       headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ---------------------------------------------------------------------- today


@router.get("/today")
def today(shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    with read_only(ctx.engine) as conn:
        return views.today_view(ctx, conn, shop_id)


@router.post("/ask")
def owner_ask(body: AskIn, shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    """A question in plain words, answered only from the shop's record (no model writes the numbers)."""
    from app.services import ask

    return ask.ask(ctx, shop_id, body.question, body.lang)


@router.get("/agent/desk")
def agent_desk(job_id: str | None = None, shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    """What the assistant did, what it plans next, what needs the owner, and where it recovered."""
    from app.services import desk

    return desk.agent_desk(ctx, shop_id, job_id=job_id)


# -------------------------------------------------------------------- karigars


@router.get("/karigars")
def karigars_list(shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    with ctx.engine.connect() as conn:
        return [views.karigar_summary(ctx, conn, k) for k in directory.list_karigars(conn, shop_id)]


@router.post("/karigars", status_code=201)
def karigars_create(body: KarigarIn, shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    try:
        with write_begin(ctx.engine) as conn:
            k = directory.create_karigar(conn, ctx.clock, ctx.settings, shop_id=shop_id, name=body.name,
                                         name_local=body.name_local, phone=body.phone, language=body.language,
                                         calls_consent=body.calls_consent, data_consent=body.data_consent)
    except directory.DirectoryError as exc:
        raise ApiError(409 if exc.code == "duplicate_phone" else 400, exc.code, exc.message) from exc
    with ctx.engine.connect() as conn:
        return views.karigar_summary(ctx, conn, k)


@router.get("/karigars/{karigar_id}")
def karigar_detail(karigar_id: str, shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    with ctx.engine.connect() as conn:
        try:
            k = directory.get_karigar(conn, karigar_id, shop_id=shop_id)
        except directory.DirectoryError as exc:
            raise ApiError(404, exc.code, exc.message) from exc
        out = {**views.karigar_summary(ctx, conn, k), "jobs": views.list_jobs(ctx, conn, shop_id,
                                                                               karigar_id=karigar_id),
               "dues": views.karigar_dues(conn, karigar_id)}
    return {**out, "pin": pin.pin_state(ctx, karigar_id)}  # for the café screen: unset, set or locked


@router.put("/karigars/{karigar_id}/upi")
def karigar_upi(karigar_id: str, body: UpiIn, shop_id: str = Depends(shop_owner), ctx: AppContext = Depends(get_ctx)):
    try:
        with write_begin(ctx.engine) as conn:
            upi = directory.set_upi_id(conn, karigar_id, body.upi_id, shop_id=shop_id)
    except directory.DirectoryError as exc:
        raise ApiError(404 if exc.code == "no_karigar" else 400, exc.code, exc.message) from exc
    return {"upi_id": upi}


@router.put("/karigars/{karigar_id}/consent")
def karigar_consent(karigar_id: str, body: ConsentIn, shop_id: str = Depends(owner_shop),
                    ctx: AppContext = Depends(get_ctx)):
    with write_begin(ctx.engine) as conn:
        try:
            directory.get_karigar(conn, karigar_id, shop_id=shop_id)
        except directory.DirectoryError as exc:
            raise ApiError(404, exc.code, exc.message) from exc
        directory.set_call_consent(conn, ctx.clock, karigar_id, body.calls_consent)
    return {"ok": True}


def _pin_code(fn, karigar_id: str, shop_id: str, ctx: AppContext) -> dict[str, str]:
    try:
        code, expires_at = fn(ctx, shop_id, karigar_id)
    except directory.DirectoryError as exc:
        raise ApiError(404, exc.code, exc.message) from exc
    return {"code": code, "expires_at": expires_at}  # shown once; only a hash is stored


@router.post("/karigars/{karigar_id}/pin-setup-code")
def karigar_pin_setup_code(karigar_id: str, shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    return _pin_code(pin.issue_setup_code, karigar_id, shop_id, ctx)


@router.post("/karigars/{karigar_id}/pin-reset")
def karigar_pin_reset(karigar_id: str, shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    return _pin_code(pin.reset_pin, karigar_id, shop_id, ctx)


@router.delete("/karigars/{karigar_id}/personal-data")
def karigar_erase(karigar_id: str, shop_id: str = Depends(shop_admin), ctx: AppContext = Depends(get_ctx)):
    try:
        with write_begin(ctx.engine) as conn:
            directory.erase_karigar(conn, ctx.clock, karigar_id, shop_id=shop_id)
    except directory.DirectoryError as exc:
        raise ApiError(404, exc.code, exc.message) from exc
    return {"ok": True, "chain": ledger.verify(ctx, shop_id)["ok"]}


# ------------------------------------------------------------------------ jobs


@router.get("/jobs")
def jobs_list(status: str | None = None, karigar_id: str | None = None, shop_id: str = Depends(owner_shop),
              ctx: AppContext = Depends(get_ctx)):
    with ctx.engine.connect() as conn:
        return views.list_jobs(ctx, conn, shop_id, status=status, karigar_id=karigar_id)


@router.post("/jobs", status_code=201)
def jobs_create(body: JobIn, request: Request, response: Response, shop_id: str = Depends(owner_shop),
                ctx: AppContext = Depends(get_ctx)):
    from app.services.idempotency import once

    return once(ctx, request, response, shop_id, "jobs.create", 201, body, lambda uow: _issue(ctx, shop_id, body, uow))


def _issue(ctx: AppContext, shop_id: str, body: JobIn, uow) -> dict:
    occasion = {"kind": body.occasion.kind, "date": body.occasion.date.isoformat()} if body.occasion else None
    out = cmd.issue_job(ctx, shop_id=shop_id, karigar_id=body.karigar_id, item=body.item.lower(), karat=body.karat,
                        gross_mg=body.gross_mg, wastage_bp=body.wastage_bp, labour_paise=body.labour_paise,
                        due_date=body.due_date, occasion=occasion, photo_ids=body.photo_ids,
                        channel="voice" if body.source == "voice" else "app", transaction=uow)
    return _detail(ctx, shop_id, out.job["job_id"], uow.conn)


@router.get("/jobs/{job_id}")
def jobs_get(job_id: str, shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    return _detail(ctx, shop_id, job_id)


@router.post("/jobs/{job_id}/top-up")
def jobs_top_up(job_id: str, body: TopUpIn, shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    cmd.top_up(ctx, shop_id=shop_id, job_id=job_id, gross_mg=grams_to_mg(body.weight_g), karat=body.karat,
               photo_ids=body.photo_ids)
    return _detail(ctx, shop_id, job_id)


@router.post("/jobs/{job_id}/corrections")
def jobs_correct(job_id: str, body: CorrectionIn, shop_id: str = Depends(owner_shop),
                 ctx: AppContext = Depends(get_ctx)):
    try:
        changes = body.changes()
    except ValueError as exc:
        raise ApiError(422, "bad_value", str(exc)) from exc
    cmd.correct(ctx, shop_id=shop_id, job_id=job_id, target_seq=body.target_seq, changes=changes, reason=body.reason)
    return _detail(ctx, shop_id, job_id)


@router.post("/jobs/{job_id}/returns")
def jobs_return(job_id: str, body: ReturnIn, request: Request, response: Response,
                shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    from app.services.idempotency import once

    return once(ctx, request, response, shop_id, f"jobs.return:{job_id}", 200, body,
                lambda uow: _log_return(ctx, shop_id, job_id, body, uow))


def _log_return(ctx: AppContext, shop_id: str, job_id: str, body: ReturnIn, uow) -> dict:
    cmd.log_return(ctx, shop_id=shop_id, job_id=job_id, piece_mg=body.mg("piece_g"), stones_mg=body.mg("stones_g"),
                   scrap_mg=body.mg("scrap_g"), dust_mg=body.mg("dust_g"), karat=body.karat, final=body.final,
                   photo_ids=body.photo_ids, huid=body.huid, transaction=uow)
    return _detail(ctx, shop_id, job_id, uow.conn)


@router.post("/jobs/{job_id}/refiner", status_code=201)
def jobs_refiner(job_id: str, shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    from app.services import refiner

    try:
        return refiner.create_request(ctx, shop_id=shop_id, job_id=job_id)
    except refiner.RefinerError as exc:
        raise ApiError(exc.status, exc.code, exc.message) from exc


@router.post("/jobs/{job_id}/refiner/{request_id}/apply")
def jobs_refiner_apply(job_id: str, request_id: str, shop_id: str = Depends(owner_shop),
                       ctx: AppContext = Depends(get_ctx)):
    from app.services import refiner

    try:
        refiner.apply_report(ctx, shop_id=shop_id, job_id=job_id, request_id=request_id)
    except refiner.RefinerError as exc:
        raise ApiError(exc.status, exc.code, exc.message) from exc
    return _detail(ctx, shop_id, job_id)


@router.post("/jobs/{job_id}/close")
def jobs_close(job_id: str, shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    cmd.close_job(ctx, shop_id=shop_id, job_id=job_id)
    return _detail(ctx, shop_id, job_id)


@router.post("/jobs/{job_id}/settlement")
def jobs_settle(job_id: str, body: SettlementIn, shop_id: str = Depends(owner_shop),
                ctx: AppContext = Depends(get_ctx)):
    try:
        adj = rupees_to_paise(body.adjust_rupees) if body.adjust_rupees else None
        gold = grams_to_mg(body.gold_back_g) if body.gold_back_g else None
    except UnitError as exc:
        raise ApiError(422, "bad_value", str(exc)) from exc
    cmd.propose_settlement(ctx, shop_id=shop_id, job_id=job_id, option=body.option, adjust_paise=adj,
                           gold_back_mg=gold)
    return _detail(ctx, shop_id, job_id)


@router.post("/jobs/{job_id}/payments")
def jobs_pay(job_id: str, body: PaymentIn, request: Request, response: Response,
             shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    from app.services.idempotency import once

    def record(uow):
        cmd.record_payment(ctx, shop_id=shop_id, job_id=job_id, amount_paise=rupees_to_paise(body.amount_rupees),
                           on=body.date, method=body.method, reference=body.reference, transaction=uow)
        return _detail(ctx, shop_id, job_id, uow.conn)

    return once(ctx, request, response, shop_id, f"jobs.payment:{job_id}", 200, body, record)


@router.post("/jobs/{job_id}/payments/{payment_seq}/bank-match")
def jobs_match_payment(job_id: str, payment_seq: int, body: PaymentMatchIn,
                       shop_id: str = Depends(shop_owner), ctx: AppContext = Depends(get_ctx)):
    cmd.verify_payment(ctx, shop_id=shop_id, job_id=job_id, payment_seq=payment_seq,
                       statement_reference=body.statement_reference)
    return _detail(ctx, shop_id, job_id)


@router.post("/jobs/{job_id}/due-date/decision")
def jobs_due_decide(job_id: str, body: DueDecisionIn, shop_id: str = Depends(owner_shop),
                    ctx: AppContext = Depends(get_ctx)):
    cmd.decide_due_date(ctx, shop_id=shop_id, job_id=job_id, proposal_id=body.proposal_id, approve=body.approve)
    return _detail(ctx, shop_id, job_id)


@router.put("/jobs/{job_id}/due-date")
def jobs_due_set(job_id: str, body: DueDateIn, shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    cmd.set_due_date(ctx, shop_id=shop_id, job_id=job_id, new_date=body.due_date)
    return _detail(ctx, shop_id, job_id)


@router.post("/jobs/{job_id}/calls")
def jobs_call(job_id: str, body: CallIn, shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    job = _detail(ctx, shop_id, job_id)
    try:
        placed = agent_calls.place_call(ctx, job_id=job_id, purpose=body.purpose, enforce_hours=False)
    except agent_calls.CallRefused as exc:
        raise ApiError(409, exc.code, exc.message) from exc
    out = {"call_id": placed["call_id"], "transport": placed["transport"]}
    if ctx.settings.demo_mode and placed["transport"] == "browser":
        from app.services.links import portal_url

        out["phone_url"] = portal_url(ctx.settings, job["karigar"]["id"]).replace("/k/", "/phone/")
    return out


@router.get("/calls/{call_id}")
def call_get(call_id: str, shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    with ctx.engine.connect() as conn:
        row = conn.execute(select(calls).where(calls.c.id == call_id, calls.c.shop_id == shop_id)).mappings().first()
    if row is None:
        raise ApiError(404, "no_call", "call not found")
    return agent_calls.call_view(ctx, dict(row))


# ----------------------------------------------------------------- gold rates


@router.get("/rates")
def rates_list(shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    with ctx.engine.connect() as conn:
        return directory.latest_rates(conn, shop_id, ctx.clock.today().isoformat())


@router.post("/rates", status_code=201)
def rates_set(body: RateIn, shop_id: str = Depends(non_practice_shop), ctx: AppContext = Depends(get_ctx)):
    if body.date > ctx.clock.today():
        raise ApiError(400, "bad_date", "a rate cannot be for a future day")
    try:
        paise = rupees_to_paise(body.rupees_per_g)
        with write_begin(ctx.engine) as conn:
            directory.set_rate(conn, ctx.clock, shop_id=shop_id, day=body.date.isoformat(), karat=body.karat,
                               paise_per_g=paise, source=body.source)
    except (UnitError, directory.DirectoryError) as exc:
        raise ApiError(400, getattr(exc, "code", "bad_value"), getattr(exc, "message", str(exc))) from exc
    return {"ok": True}


# ------------------------------------------------------------------- ledger


@router.get("/ledger/verify")
def ledger_verify(shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    return ledger.verify(ctx, shop_id)


@router.post("/ledger/fingerprint")
def ledger_fingerprint(shop_id: str = Depends(non_practice_shop), ctx: AppContext = Depends(get_ctx)):
    return ledger.record_fingerprint(ctx, shop_id) or {"day": None}


@router.post("/ledger/backup")
def ledger_backup(shop_id: str = Depends(shop_admin), ctx: AppContext = Depends(get_ctx)):
    return ledger.run_backup(ctx, shop_id)


# -------------------------------------------------------------- voice & photos


@router.post("/voice/transcribe", dependencies=[Depends(limit("voice", 20))])
async def voice_transcribe(audio: UploadFile = File(...), language: str = Form("en"),
                           shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    data = await audio.read(ctx.settings.max_upload_bytes + 1)
    if len(data) > ctx.settings.max_upload_bytes or not data:
        raise ApiError(413, "too_large", "recording is empty or too long")
    try:
        import asyncio

        heard = await asyncio.to_thread(ctx.sarvam.transcribe, data, audio.content_type or "audio/webm",
                                        language=language)
    except SpeechUnavailable as exc:
        raise ApiError(503, "speech_unavailable", str(exc)) from exc
    return {"text": heard.text, "language": heard.language}


@router.post("/voice/dictate", dependencies=[Depends(limit("voice", 20))])
async def voice_dictate(audio: UploadFile = File(...), language: str = Form(...),
                        shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    if not lyzr_dictation.available(ctx):
        raise ApiError(503, "speech_unavailable", "Lyzr job dictation is disabled")
    if language not in lyzr_dictation.LANGUAGES:
        raise ApiError(422, "bad_language", "choose a supported dictation language")
    data = await audio.read(lyzr_dictation.MAX_BYTES + 1)
    if len(data) > lyzr_dictation.MAX_BYTES:
        raise ApiError(413, "too_large", "record up to 30 seconds")
    try:
        pcm = lyzr_dictation.read_pcm(data)
        words = await lyzr_dictation.transcribe(ctx, pcm, language)
    except ValueError as exc:
        raise ApiError(422, "bad_audio", str(exc)) from exc
    except SpeechUnavailable as exc:
        raise ApiError(503, "speech_unavailable", str(exc)) from exc
    return {"text": words, "language": language}


@router.post("/voice/parse-job")
def voice_parse(body: ParseIn, shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    with ctx.engine.connect() as conn:
        ks = [k for k in directory.list_karigars(conn, shop_id) if not k["erased_at"]]
    return voice.parse_job(ctx, body.text, ks, ctx.clock.today())


@router.post("/voice/speak", dependencies=[Depends(limit("speak", 30))])
def voice_speak(body: SpeakIn, shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    try:
        wav = ctx.sarvam.synthesize(body.text, language=body.language)
    except SpeechUnavailable as exc:
        raise ApiError(503, "speech_unavailable", str(exc)) from exc
    return Response(content=wav, media_type="audio/wav", headers={"Cache-Control": "no-store"})


@router.post("/uploads/scale-photo", status_code=201, dependencies=[Depends(limit("upload", 30))])
async def upload_scale_photo(request: Request, photo: UploadFile = File(...), read: bool = Form(True),
                             shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    data = await photo.read(ctx.settings.max_upload_bytes + 1)
    try:
        stored = ctx.storage.save(data, photo.content_type or "", kind="scale_photo")
    except UploadRejected as exc:
        raise ApiError(415, "bad_upload", str(exc)) from exc
    reading = None
    if read:
        import asyncio

        try:
            reading = await asyncio.to_thread(voice.read_scale, ctx, data, stored.content_type)
        except LLMUnavailable as exc:
            reading = {"grams": None, "confidence": "none", "error": str(exc)}
    upload_id = new_id("up")
    with write_begin(ctx.engine) as conn:
        conn.execute(insert(uploads).values(id=upload_id, shop_id=shop_id, kind="scale_photo",
                                            content_type=stored.content_type, path=stored.path, sha256=stored.sha256,
                                            size=stored.size, reading=reading, created_at=ctx.clock.now_iso()))
    return {"id": upload_id, "sha256": stored.sha256, "reading": reading}


@router.get("/uploads/{upload_id}")
def upload_get(upload_id: str, shop_id: str = Depends(owner_shop), ctx: AppContext = Depends(get_ctx)):
    with ctx.engine.connect() as conn:
        row = conn.execute(select(uploads).where(uploads.c.id == upload_id, uploads.c.shop_id == shop_id)) \
            .mappings().first()
    if row is None:
        raise ApiError(404, "no_upload", "not found")
    try:
        content = ctx.storage.read(row["path"])
    except FileNotFoundError as exc:
        raise ApiError(404, "no_upload", "recording or image is unavailable") from exc
    if hashlib.sha256(content).hexdigest() != row["sha256"]:
        raise ApiError(409, "upload_integrity", "recording or image failed its integrity check")
    headers = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
    return Response(content=content, media_type=row["content_type"], headers=headers)


@router.post("/jobs/{job_id}/term-change")
def jobs_term_change(job_id: str, body: TermChangeDecisionIn, shop_id: str = Depends(owner_shop),
                     ctx: AppContext = Depends(get_ctx)):
    from app.domain.job import Actor

    cmd.decide_term_change(ctx, job_id=job_id, proposal_seq=body.proposal_seq, approve=body.approve,
                           reason=body.reason, actor=Actor.OWNER, shop_id=shop_id)
    return _detail(ctx, shop_id, job_id)
