"""The app's dependencies in one place, built once at startup and handed to services."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from sqlalchemy import Engine, select, text

from app.config import Settings
from app.core.clock import Clock
from app.core.realtime import Hub
from app.db import app_settings, init_db, make_engine, shops, verify_schema, write_begin
from app.integrations.ai import AI
from app.integrations.gemini import GeminiClient, RequestMeter
from app.integrations.lyzr import LyzrClient
from app.integrations.sarvam import CharMeter, SarvamClient
from app.integrations.storage import LocalStorage
from app.integrations.whatsapp import WhatsAppProvider, make_whatsapp
from app.telephony import make_telephony

log = logging.getLogger(__name__)


@dataclass
class AppContext:
    settings: Settings
    engine: Engine
    clock: Clock
    hub: Hub
    whatsapp: WhatsAppProvider
    sarvam: SarvamClient
    gemini: GeminiClient
    storage: LocalStorage
    lyzr: LyzrClient
    ai: AI
    wake_whatsapp: Callable[[], None] | None = None
    telephony: Any = None  # a TelephonyProvider, or None for the browser phone
    vobiz: Any = None
    carrier_ctx: AppContext | None = None
    carrier_voice: bool = False

    def setting(self, key: str, default=None):
        with self.engine.connect() as conn:
            row = conn.execute(select(app_settings.c.value).where(app_settings.c.key == key)).first()
        return row.value if row else default

    def put_setting(self, key: str, value) -> None:
        from sqlalchemy import delete, insert

        with write_begin(self.engine) as conn:
            conn.execute(delete(app_settings).where(app_settings.c.key == key))
            conn.execute(insert(app_settings).values(key=key, value=value))


def _log_db_timing(engine: Engine, url: str) -> None:
    """Startup only: what one database round trip costs from this server (numbers and pooler kind, no secrets)."""
    from app.db import describe_link, time_round_trips

    try:
        log.warning("database link: %s; round trips (ms): %s", describe_link(url), time_round_trips(engine))
    except Exception:  # a diagnostic must never stop the app from starting
        log.exception("database timing failed")


def build_context(settings: Settings, *, engine: Engine | None = None) -> AppContext:
    engine = engine or make_engine(settings.database_url)
    if engine.dialect.name == "postgresql":
        _log_db_timing(engine, settings.database_url)
    if settings.app_env in {"prod", "jury"}:
        verify_schema(engine)
    else:
        init_db(engine)
    if settings.app_env == "jury":
        with engine.connect() as conn:
            if (engine.dialect.name != "postgresql" or not conn.scalar(text("""
                SELECT current_schema() = 'hgh' AND current_user = 'hgh_runtime'
                   AND NOT has_schema_privilege('hgh', 'CREATE')
                   AND NOT has_table_privilege('events', 'UPDATE, DELETE, TRUNCATE')
            """))):
                raise RuntimeError("Jury requires the restricted PostgreSQL runtime in the private hgh schema")
            if conn.scalar(select(shops.c.id).where(~shops.c.id.startswith("shop_jury_", autoescape=True)).limit(1)):
                raise RuntimeError("Jury cannot share a database with a non-jury shop")
    gemini = GeminiClient(settings, meter=RequestMeter(engine, settings))
    lyzr = LyzrClient(settings)
    ctx = AppContext(
        settings=settings,
        engine=engine,
        clock=Clock(settings.timezone),
        hub=Hub(),
        whatsapp=make_whatsapp(settings),
        sarvam=SarvamClient(settings, meter=CharMeter(engine, settings)),
        gemini=gemini,
        storage=LocalStorage(settings.storage_dir, settings.max_upload_bytes),
        lyzr=lyzr,
        ai=AI(lyzr, gemini),
        telephony=make_telephony(settings),
    )
    if settings.vobiz_live_enabled:
        from app.telephony.vobiz import VobizProvider

        ctx.vobiz = VobizProvider()
        carrier = settings.model_copy(update={
            "sarvam_api_key": settings.vobiz_sarvam_api_key,
            "gemini_api_key": settings.vobiz_gemini_api_key,
            "gemini_api_key_secondary": None,
            # A caller waits in silence: primary, retry and fallback model each get 7 s, not 20 s (a turn that still
            # fails is asked again). Answers seen on the demo eval take ~1.5-5 s.
            "gemini_timeout_s": min(settings.gemini_timeout_s, 7.0),
            "lyzr_timeout_s": min(settings.lyzr_timeout_s, 4.0),  # a slower Lyzr turn goes to Gemini in the same turn
            "lyzr_api_key": settings.vobiz_lyzr_api_key,
            "lyzr_agent_call": settings.vobiz_lyzr_agent_call,
            "call_max_seconds": settings.call_max_seconds or 180,
        })
        carrier_lyzr = LyzrClient(carrier)
        carrier_gemini = GeminiClient(carrier, meter=RequestMeter(engine, carrier))
        log.warning("carrier call brains: gemini=%s lyzr=%s call_brain=%s", carrier_gemini.enabled,
                    carrier_lyzr.ready("call"), carrier.call_brain)  # booleans only: never a key
        listed = len([n for n in settings.vobiz_test_allowlist.split(",") if n.strip()])
        log.warning("live dialing: %s", f"test allowlist ({listed} numbers)" if listed else "public")  # count only
        ctx.carrier_ctx = replace(
            ctx, settings=carrier, carrier_voice=True, sarvam=SarvamClient(carrier, meter=CharMeter(engine, carrier)),
            lyzr=carrier_lyzr, gemini=carrier_gemini, ai=AI(carrier_lyzr, carrier_gemini),
        )
    lyzr.set_saved_agents(ctx.setting("lyzr_agents", {}))
    offset = ctx.setting("clock_offset_s", 0) if settings.demo_mode else 0
    ctx.clock.set_offset(float(offset or 0))
    return ctx
