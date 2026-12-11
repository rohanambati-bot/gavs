"""Simulated demo data, labelled as such everywhere it shows.

The history is written through the same commands the app uses, with the clock set back, so the
chain, the receipt codes and the WhatsApp history are all real. The demo job itself (62.400 g,
22K, 8%, Ramesh) is not seeded: it is spoken into the app live.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from datetime import date, datetime, timedelta

from sqlalchemy import text

from app.context import AppContext
from app.db import metadata, write_begin
from app.domain.units import rupees_to_paise
from app.services import directory, jobs

DEMO_SHOP_ID = "shop_sharma"
DEMO_PASSCODE = "2026"
RAMESH = "kar_ramesh0014"
SALIM = "kar_salim00021"
BAPI = "kar_bapi000033"
DILIP = "kar_dilip000047"
DEMO_PIN = "2468"
SECOND_SHOP_ID = "shop_rao"  # a second demo jeweller Ramesh also works for
RAMESH_AT_RAO = "kar_ramesh0rao"  # the demo karigars' helpline PIN (simulated data only; the same one the tour shows)


@contextlib.contextmanager
def clock_at(ctx: AppContext, local: datetime) -> Iterator[None]:
    before = ctx.clock.offset_s
    ctx.clock.set_offset(ctx.clock.offset_to_reach(local.replace(tzinfo=ctx.clock.tz)))
    try:
        yield
    finally:
        ctx.clock.set_offset(before)


# Settings that describe this installation, not the demo story: a reset keeps them.
KEEP_SETTINGS = ("lyzr_agents",)


def wipe(ctx: AppContext) -> None:
    """Demo reset only: remove every row, including the append-only events.

    Installation settings (the Lyzr agent ids from `lyzr-setup`) survive, so a reset between judges
    never switches the AI off."""
    from app.db import install_append_only

    kept = {k: ctx.setting(k) for k in KEEP_SETTINGS if ctx.setting(k) is not None}
    with write_begin(ctx.engine) as conn:
        if conn.dialect.name == "sqlite":
            conn.execute(text("DROP TRIGGER IF EXISTS events_no_update"))
            conn.execute(text("DROP TRIGGER IF EXISTS events_no_delete"))
        else:
            conn.execute(text("ALTER TABLE events DISABLE TRIGGER USER"))
        for table in reversed(metadata.sorted_tables):
            if table.name == "request_counts":
                continue
            # spend counters (Sarvam characters) survive a demo reset, or it would refill the budget
            keep = table.name == "app_settings"
            conn.execute(table.delete().where(~table.c.key.like("sarvam_chars:%")) if keep else table.delete())
        if conn.dialect.name != "sqlite":
            conn.execute(text("ALTER TABLE events ENABLE TRIGGER USER"))
    install_append_only(ctx.engine)
    for key, value in kept.items():
        ctx.put_setting(key, value)


def _past_job(ctx: AppContext, *, karigar_id: str, issued: datetime, item: str, gross_g: str, wastage: int,
              labour: str, due_days: int, back_days: int, piece_g: str, scrap_g: str, dust_g: str,
              option: str = "absorb", paid: bool = True, shop_id: str = DEMO_SHOP_ID) -> str:
    with clock_at(ctx, issued):
        out = jobs.issue_job(ctx, shop_id=shop_id, karigar_id=karigar_id, item=item, karat=22,
                             gross_mg=_mg(gross_g), wastage_bp=wastage * 100, labour_paise=rupees_to_paise(labour),
                             due_date=(issued + timedelta(days=due_days)).date())
    job_id = out.job["job_id"]
    with clock_at(ctx, issued + timedelta(minutes=12)):
        jobs.karigar_confirm(ctx, job_id=job_id, version_seq=None, channel="whatsapp")
    with clock_at(ctx, issued + timedelta(days=back_days, hours=2)):
        jobs.log_return(ctx, shop_id=shop_id, job_id=job_id, piece_mg=_mg(piece_g), stones_mg=0,
                        scrap_mg=_mg(scrap_g), dust_mg=_mg(dust_g), karat=None, final=True)
        jobs.propose_settlement(ctx, shop_id=shop_id, job_id=job_id, option=option)
    with clock_at(ctx, issued + timedelta(days=back_days, hours=3)):
        jobs.karigar_settlement(ctx, job_id=job_id, approve=True, proposal_seq=None, channel="whatsapp")
    if paid:
        with clock_at(ctx, issued + timedelta(days=back_days + 2, hours=1)):
            j = jobs.job_by_parchi_token(ctx, _token(ctx, job_id))
            from app.domain.job import owed_paise

            owed = owed_paise(j["state"]) or 0
            if owed:
                jobs.record_payment(ctx, shop_id=shop_id, job_id=job_id, amount_paise=owed,
                                    on=(issued + timedelta(days=back_days + 2)).date(), method="upi")
    return job_id


def _token(ctx: AppContext, job_id: str) -> str:
    from app.services.links import parchi_token

    return parchi_token(ctx.settings, job_id)


def _mg(g: str) -> int:
    from app.domain.units import grams_to_mg

    return grams_to_mg(g)


def seed_demo(ctx: AppContext, *, passcode: str = DEMO_PASSCODE, demo_pins: bool = True,
              second_shop: bool = True) -> dict:
    """Ramesh's four earlier jobs sit on fixed dates and the ids are counter-made while seeding, so their receipt codes
    are the same on every fresh demo database (a judge can type one into /check)."""
    import hashlib
    import secrets

    today = ctx.clock.today()  # the real current date, read before the clock is frozen
    n = iter(range(10**9))
    real_hex, real_url = secrets.token_hex, secrets.token_urlsafe
    secrets.token_hex = lambda k=16: hashlib.sha256(f"seed-id-{next(n)}".encode()).hexdigest()[: 2 * k]
    secrets.token_urlsafe = lambda k=16: hashlib.sha256(f"seed-tok-{next(n)}".encode()).hexdigest()[: k * 4 // 3]
    # The clock only moves by a counter while seeding, so created_at (part of every hash) is the same on every run.
    from datetime import UTC

    frozen, tick = datetime(2026, 1, 1, tzinfo=UTC), iter(range(10**9))
    clock = ctx.clock
    clock.now = lambda: frozen + clock._offset + timedelta(microseconds=next(tick))  # type: ignore[method-assign]
    clock.offset_to_reach = lambda t: (  # type: ignore[method-assign]
        (t if t.tzinfo else t.replace(tzinfo=clock.tz)).astimezone(UTC) - frozen).total_seconds()
    real_offset = clock.offset_s
    try:
        return _seed_demo(ctx, passcode=passcode, today=today, demo_pins=demo_pins, second_shop=second_shop)
    finally:
        del clock.now, clock.offset_to_reach
        clock.set_offset(real_offset)
        secrets.token_hex, secrets.token_urlsafe = real_hex, real_url


def _seed_demo(ctx: AppContext, *, passcode: str, today: date, demo_pins: bool = True,
               second_shop: bool = True) -> dict:
    start = datetime(2026, 7, 25, 11, 0)  # fixed: the earlier jobs keep the same hashes whatever day the demo is seeded
    with clock_at(ctx, start - timedelta(days=1)), write_begin(ctx.engine) as conn:
        directory.create_shop(conn, ctx.clock, shop_id=DEMO_SHOP_ID, name="Sharma Jewellers",
                              name_local="शर्मा ज्वेलर्स", owner_name="Vikas Sharma", owner_phone="+999 00000 001",
                              language=ctx.settings.demo_language, passcode=passcode, loss_tolerance_mg=20)
        # Demo numbers are in +999, a country code that does not exist: they can never be dialled, so no real person
        # is rung by a demo call, a scheduler tick or a test. Real numbers are added by the owner in the app.
        for kid, name, local, phone in (
            (RAMESH, "Ramesh Soni", "रमेश सोनी", "+999 00000 014"),
            (SALIM, "Salim Shaikh", "सलीम शेख", "+999 00000 021"),
            (BAPI, "Bapi Karmakar", "बापी कर्मकार", "+999 00000 033"),
            (DILIP, "Dilip Pawar", "दिलीप पवार", "+999 00000 047"),
        ):
            directory.create_karigar(conn, ctx.clock, ctx.settings, shop_id=DEMO_SHOP_ID, karigar_id=kid, name=name,
                                     name_local=local, phone=phone, language=ctx.settings.demo_language,
                                     calls_consent=True)
        # Historical rates are simulated; the 17 Nov 2026 IBJA rates match the deck (slide 6).
        for days_after, r22 in ((-1, "11650"), (30, "11820"), (60, "11990"), (90, "12150")):  # from the fixed start
            day = (start.date() + timedelta(days=days_after)).isoformat()
            directory.set_rate(conn, ctx.clock, shop_id=DEMO_SHOP_ID, day=day, karat=22,
                               paise_per_g=rupees_to_paise(r22), source="Simulated")
        directory.set_rate(conn, ctx.clock, shop_id=DEMO_SHOP_ID, day="2026-11-17", karat=22,
                           paise_per_g=rupees_to_paise("12313"), source="IBJA")
        directory.set_rate(conn, ctx.clock, shop_id=DEMO_SHOP_ID, day="2026-11-17", karat=24,
                           paise_per_g=rupees_to_paise("13441.80"), source="IBJA")

    # Ramesh: four earlier jobs, all confirmed by both sides, settled and paid. His work record.
    _past_job(ctx, karigar_id=RAMESH, issued=start, item="chain", gross_g="24.600", wastage=6, labour="7200",
              due_days=8, back_days=7, piece_g="22.950", scrap_g="0.140", dust_g="0.080")
    _past_job(ctx, karigar_id=RAMESH, issued=start + timedelta(days=31), item="kangan", gross_g="38.200", wastage=7,
              labour="11500", due_days=10, back_days=10, piece_g="34.980", scrap_g="0.420", dust_g="0.180")
    _past_job(ctx, karigar_id=RAMESH, issued=start + timedelta(days=60), item="jhumka", gross_g="18.400", wastage=8,
              labour="6800", due_days=6, back_days=8, piece_g="16.610", scrap_g="0.180", dust_g="0.090")
    _past_job(ctx, karigar_id=RAMESH, issued=start + timedelta(days=92), item="mangalsutra", gross_g="31.000",
              wastage=7, labour="9900", due_days=9, back_days=9, piece_g="28.460", scrap_g="0.230", dust_g="0.160")
    # Salim: one settled job whose pay is still pending (the agent nudges the owner), one open job.
    _past_job(ctx, karigar_id=SALIM, issued=datetime.combine(today - timedelta(days=12), datetime.min.time())
              .replace(hour=12), item="kangan", gross_g="40.000", wastage=7, labour="12000", due_days=7, back_days=6,
              piece_g="36.880", scrap_g="0.310", dust_g="0.120", paid=False)
    with clock_at(ctx, datetime.combine(today - timedelta(days=2), datetime.min.time()).replace(hour=16)):
        salim_open = jobs.issue_job(ctx, shop_id=DEMO_SHOP_ID, karigar_id=SALIM, item="payal", karat=22,
                                    gross_mg=_mg("28.500"), wastage_bp=700, labour_paise=rupees_to_paise("8500"),
                                    due_date=today + timedelta(days=12))
        jobs.karigar_confirm(ctx, job_id=salim_open.job["job_id"], version_seq=None, channel="whatsapp")
    # Bapi: a job issued this morning that he has not confirmed yet.
    with clock_at(ctx, datetime.combine(today, datetime.min.time()).replace(hour=9, minute=40)):
        jobs.issue_job(ctx, shop_id=DEMO_SHOP_ID, karigar_id=BAPI, item="chain", karat=22, gross_mg=_mg("18.250"),
                       wastage_bp=600, labour_paise=rupees_to_paise("5200"), due_date=today + timedelta(days=10))
    # So the owner's Today screen shows every state to a judge, whatever day it is opened: one job due today and one
    # overdue by two days (both Dilip's, confirmed), next to the two upcoming ones.
    for days_ago, item, gross, due_in in ((6, "chain", "22.400", 0), (9, "kangan", "30.000", -2)):
        with clock_at(ctx, datetime.combine(today - timedelta(days=days_ago), datetime.min.time()).replace(hour=15)):
            o = jobs.issue_job(ctx, shop_id=DEMO_SHOP_ID, karigar_id=DILIP, item=item, karat=22, gross_mg=_mg(gross),
                               wastage_bp=700, labour_paise=rupees_to_paise("7000"),
                               due_date=today + timedelta(days=due_in))
            jobs.karigar_confirm(ctx, job_id=o.job["job_id"], version_seq=None, channel="whatsapp")
    # The phone line asks for the karigar's PIN before the agent says anything about a job. Every demo karigar gets
    # the throwaway PIN the tour shows; a real karigar chooses his own with a one-time setup code. Added last, so the
    # receipt codes of the earlier entries (the ones in the intro videos) do not change.
    if demo_pins and ctx.settings.demo_mode and ctx.settings.pin_pepper:
        from app.services import pin

        for kid in (RAMESH, SALIM, BAPI, DILIP):
            pin.set_pin(ctx, kid, DEMO_PIN, call_ref="demo-seed")
    if second_shop:
        _seed_second_shop(ctx, passcode=passcode, start=start, today=today)
    return {"shop_id": DEMO_SHOP_ID, "passcode": passcode}


def _seed_second_shop(ctx: AppContext, *, passcode: str, start: datetime, today: date) -> None:
    """A second jeweller Ramesh also works for (karigars work for several jewellers at once). His own page and his
    work record show both shops together; each shop still sees only its own jobs. Added after everything else, so the
    receipt codes of the first shop's earlier entries do not change."""
    with clock_at(ctx, start + timedelta(days=9)), write_begin(ctx.engine) as conn:
        directory.create_shop(conn, ctx.clock, shop_id=SECOND_SHOP_ID, name="Rao Jewellers", name_local="राव ज्वेलर्स",
                              owner_name="Suresh Rao", owner_phone="+999 00000 002",
                              language=ctx.settings.demo_language, passcode=passcode, loss_tolerance_mg=20)
        directory.create_karigar(conn, ctx.clock, ctx.settings, shop_id=SECOND_SHOP_ID, karigar_id=RAMESH_AT_RAO,
                                 name="Ramesh Soni", name_local="रमेश सोनी", phone="+999 00000 014",
                                 language=ctx.settings.demo_language,
                                 calls_consent=True)
        for days_after, r22 in ((-1, "11650"), (60, "11990")):
            directory.set_rate(conn, ctx.clock, shop_id=SECOND_SHOP_ID, karat=22, paise_per_g=rupees_to_paise(r22),
                               day=(start.date() + timedelta(days=days_after)).isoformat(), source="Simulated")
        directory.set_rate(conn, ctx.clock, shop_id=SECOND_SHOP_ID, day="2026-11-17", karat=22,
                           paise_per_g=rupees_to_paise("12313"), source="IBJA")
    _past_job(ctx, shop_id=SECOND_SHOP_ID, karigar_id=RAMESH_AT_RAO, issued=start + timedelta(days=45), item="tops",
              gross_g="12.800", wastage=7, labour="4200", due_days=7, back_days=6, piece_g="11.790", scrap_g="0.060",
              dust_g="0.030")
    with clock_at(ctx, datetime.combine(today - timedelta(days=3), datetime.min.time()).replace(hour=11)):
        o = jobs.issue_job(ctx, shop_id=SECOND_SHOP_ID, karigar_id=RAMESH_AT_RAO, item="bracelet", karat=22,
                           gross_mg=_mg("21.500"), wastage_bp=700, labour_paise=rupees_to_paise("6500"),
                           due_date=today + timedelta(days=9))
        jobs.karigar_confirm(ctx, job_id=o.job["job_id"], version_seq=None, channel="whatsapp")


def demo_job_defaults(today: date) -> dict:
    """The slide 6 job, for the 'create it for me' button if voice fails on stage."""
    from app.domain.hinglish import _next_day_of_month

    due = _next_day_of_month(5, today + timedelta(days=2)) or today + timedelta(days=7)
    wedding = (due + timedelta(days=2)).isoformat()
    return {"karigar_id": RAMESH, "item": "haar", "karat": 22, "gross_mg": 62_400, "wastage_bp": 800,
            "labour_paise": 2_500_000, "due_date": due, "occasion": {"kind": "wedding", "date": wedding}}
