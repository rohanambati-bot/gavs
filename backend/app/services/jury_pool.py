"""Pre-built practice workspaces, so "Start guided experience" and "Explore the demo shop" open at once.

Building one takes several database writes (3–4 s from Render to Supabase). A small pool, kept in
app_settings, is topped up in a background thread. Every workspace is still a separate, fresh shop
used by exactly one visitor: `take` pops it under a row lock, and a reservation can be redeemed once.
"""

from __future__ import annotations

import copy
import dataclasses
import logging
import secrets
import threading
import time
from datetime import datetime, timedelta

from sqlalchemy import select, text, update

from app.context import AppContext
from app.core.security import new_id, sign, unsign
from app.db import app_settings, messages, write_begin
from app.domain.units import receipt_code
from app.services import directory, jobs, pin

log = logging.getLogger(__name__)
POOL_KEY = "jury_pool_v1"
MAX_AGE_S = 2 * 3600  # older entries are dropped (never reused), so a practice job never looks hours old
RESERVE_S = 20 * 60  # how long a welcome-page reservation stays redeemable
LANGS = ("en", "hi", "kn", "te")
_filling = threading.Lock()


def targets(ctx: AppContext) -> dict[str, int]:
    size = ctx.settings.jury_pool_size
    return {lang: (size if lang == "en" else min(size, 1)) for lang in LANGS}


def build(ctx: AppContext, language: str, crew: bool = True) -> dict:
    """Create one fresh synthetic shop with its practice karigar and issued job (no session is touched)."""
    started = time.perf_counter()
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
    if crew:
        _crew(ctx, shop_id, worker["id"], language)
    log.warning("practice shop built: language=%s crew=%s in %.1f s", language, crew, time.perf_counter() - started)
    return {"shop_id": shop_id, "karigar_id": worker["id"], "job_id": out.job["job_id"], "language": language,
            "receipt": {"code": receipt_code(out.event["hash"]), "seq": out.event["seq"]},
            "day": today.isoformat(), "built": time.time()}


CREW = (("Salim · jury practice", "Salim"), ("Bapi · jury practice", "Bapi"), ("Dilip · jury practice", "Dilip"))


def _crew(ctx: AppContext, shop_id: str, ramesh: str, language: str) -> None:
    """Three more karigars in mixed states and Ramesh's past work, so both homes show a real shop.
    Added after the practice job, so the tour's job, karigar and receipt are unchanged."""
    from app.seed import _past_job, clock_at

    # A private clock: the pool builds in a background thread and must not move the shared one under live requests.
    own = dataclasses.replace(ctx, clock=copy.copy(ctx.clock))
    today = own.clock.today()
    with write_begin(own.engine) as conn:
        directory.set_rate(conn, own.clock, shop_id=shop_id, day=(today - timedelta(days=60)).isoformat(), karat=22,
                           paise_per_g=1_190_000, source="Demo fixture · not a live quote")
        salim, bapi, dilip = (directory.create_karigar(conn, own.clock, own.settings, shop_id=shop_id, name=name,
                                                       phone=f"+999{secrets.randbelow(10**9):09d}", language=language,
                                                       calls_consent=True, data_consent=True)["id"]
                              for name, _ in CREW)
    # No PINs for these three: only Ramesh's settlement is approved in the demo, and each hash costs time.

    def at(days: int, hour: int) -> datetime:
        return datetime.combine(today + timedelta(days=days), datetime.min.time()).replace(hour=hour)

    # Ramesh: one earlier job, settled and paid (his past work). Salim: one open job he has confirmed.
    # Kept small on purpose: every command is ~2 s on production, and the pool must keep up with visitors.
    past = [_past_job(own, karigar_id=ramesh, issued=at(-20, 11), item="kangan", gross_g="38.200", wastage=7,
                      labour="11500", due_days=10, back_days=10, piece_g="34.980", scrap_g="0.420", dust_g="0.180",
                      shop_id=shop_id)]
    with clock_at(own, at(-2, 16)):
        o = jobs.issue_job(own, shop_id=shop_id, karigar_id=salim, item="payal", karat=22, gross_mg=28_500,
                           wastage_bp=700, labour_paise=850_000, due_date=today + timedelta(days=5))
        jobs.karigar_confirm(own, job_id=o.job["job_id"], version_seq=None, channel="whatsapp")
    # Finished work keeps its chat history but not its old reply buttons: the tour's chat must offer one "Correct".
    with write_begin(own.engine) as conn:
        conn.execute(update(messages).where(messages.c.job_id.in_(past)).values(buttons=None))
    # Bapi: issued this morning, not confirmed yet.
    with clock_at(own, at(0, 9)):
        jobs.issue_job(own, shop_id=shop_id, karigar_id=bapi, item="chain", karat=22, gross_mg=18_250,
                       wastage_bp=600, labour_paise=520_000, due_date=today + timedelta(days=10))
    # Dilip: two days overdue, confirmed.
    for days_ago, item, gross, due_in in ((9, "kangan", 30_000, -2),):
        with clock_at(own, at(-days_ago, 15)):
            o = jobs.issue_job(own, shop_id=shop_id, karigar_id=dilip, item=item, karat=22, gross_mg=gross,
                               wastage_bp=700, labour_paise=700_000, due_date=today + timedelta(days=due_in))
            jobs.karigar_confirm(own, job_id=o.job["job_id"], version_seq=None, channel="whatsapp")


def _box(conn):
    conn.execute(text("INSERT INTO app_settings (key, value) VALUES (:key, '{}') ON CONFLICT (key) DO NOTHING"),
                 {"key": POOL_KEY})
    query = select(app_settings.c.value).where(app_settings.c.key == POOL_KEY)
    if conn.dialect.name == "postgresql":
        query = query.with_for_update()
    box = dict(conn.execute(query).scalar_one() or {})
    box.setdefault("ready", [])
    box.setdefault("used", {})
    return box


def _save(conn, box) -> None:
    conn.execute(update(app_settings).where(app_settings.c.key == POOL_KEY).values(value=box))


def _fresh(ctx: AppContext, entry: dict) -> bool:
    return entry.get("day") == ctx.clock.today().isoformat() and time.time() - entry.get("built", 0) < MAX_AGE_S


def take(ctx: AppContext, language: str) -> dict | None:
    """Pop one fresh pre-built workspace in this language, or None. Stale entries are dropped (never reused)."""
    with write_begin(ctx.engine) as conn:
        box = _box(conn)
        box["ready"] = [e for e in box["ready"] if _fresh(ctx, e)]
        found = next((e for e in box["ready"] if e["language"] == language), None)
        if found:
            box["ready"].remove(found)
        _save(conn, box)
    return found


def take_or_build(ctx: AppContext, language: str) -> dict:
    found = take(ctx, language)
    refill_soon(ctx)
    # With a pool configured, a visitor who finds it empty gets the lean shop (Ramesh only, about 5 s on production):
    # the other karigars cost ~25 s more, which only the background refill can afford. Without a pool (tests, dev)
    # every build is the full shop.
    return found or build(ctx, language, crew=ctx.settings.jury_pool_size <= 0)


def refill(ctx: AppContext) -> int:
    """Build what the pool is missing. Returns how many were added."""
    added = 0
    with write_begin(ctx.engine) as conn:
        box = _box(conn)
        have = [e for e in box["ready"] if _fresh(ctx, e)]
    for lang, want in targets(ctx).items():
        for _ in range(want - sum(e["language"] == lang for e in have)):
            entry = build(ctx, lang)
            with write_begin(ctx.engine) as conn:
                box = _box(conn)
                box["ready"] = [e for e in box["ready"] if _fresh(ctx, e)] + [entry]
                _save(conn, box)
            added += 1
    return added


def refill_soon(ctx: AppContext) -> None:
    """Top the pool up in a background thread; at most one refill runs per process."""
    if ctx.settings.jury_pool_size <= 0 or not _filling.acquire(blocking=False):
        return

    def run():
        try:
            refill(ctx)
        except Exception:  # the pool is an optimisation: a failed refill only means the next visitor waits
            log.exception("jury pool refill failed")
        finally:
            _filling.release()

    threading.Thread(target=run, name="jury-pool", daemon=True).start()


def _secret(ctx: AppContext) -> str:
    return ctx.settings.secret_key + ":jury-reservation"  # never valid as a session cookie or a stream ticket


def reservation(ctx: AppContext, entry: dict) -> str:
    return sign({**{k: entry[k] for k in ("shop_id", "karigar_id", "job_id", "language", "receipt")},
                 "iat": int(time.time())}, _secret(ctx))


def redeem(ctx: AppContext, token: str | None, language: str) -> dict | None:
    """The reserved workspace, once only, if the token is genuine, recent and for this language."""
    entry = unsign(token or "", _secret(ctx), max_age_s=RESERVE_S)
    if not entry or entry.get("language") != language:
        return None
    with write_begin(ctx.engine) as conn:
        box = _box(conn)
        now = time.time()
        box["used"] = {k: t for k, t in box["used"].items() if t > now - 2 * RESERVE_S}
        if entry["shop_id"] in box["used"]:
            return None
        box["used"][entry["shop_id"]] = now
        _save(conn, box)
    return entry
