"""Settings, read from the environment (or backend/.env). Every integration is optional:
without keys the app runs on clearly labelled simulators so the whole story still works."""

from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore",
                                      hide_input_in_errors=True)

    app_env: Literal["dev", "test", "prod", "jury"] = "dev"
    demo_mode: bool = True
    demo_language: Literal["en", "hi", "kn", "te"] = "en"
    secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(32))
    timezone: str = "Asia/Kolkata"

    database_url: str = f"sqlite:///{BACKEND_DIR / 'data' / 'hgh.db'}"
    # Optional elevated connection used only by Demo controls (tamper demo and reset) on Postgres.
    database_admin_url: str | None = None

    public_web_url: str = "http://localhost:3000"
    public_api_url: str = "http://localhost:8000"
    # Comma-separated in the environment: CORS_ORIGINS=https://a.example,https://b.example
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    session_cookie_secure: bool = False
    session_max_age_s: int = 60 * 60 * 24 * 14

    storage_dir: Path = BACKEND_DIR / "data" / "uploads"
    backup_dir: Path = BACKEND_DIR / "data" / "backups"
    max_upload_bytes: int = 8 * 1024 * 1024

    # Sarvam (speech). Model names change often: keep them in config.
    sarvam_api_key: str | None = None
    sarvam_base_url: str = "https://api.sarvam.ai"
    sarvam_stt_model: str = "saaras:v4"
    sarvam_stt_mode: str | None = "codemix"
    sarvam_stt_realtime_model: str = "saaras:v3-realtime"
    sarvam_tts_model: str = "bulbul:v3"
    sarvam_tts_speaker: str | None = None  # the voice for every language unless one of the next four is set
    sarvam_tts_speaker_hi: str | None = None  # a Hindi Bulbul voice: a v3 speaker name from the Sarvam voices page
    sarvam_tts_speaker_en: str | None = None
    sarvam_tts_speaker_te: str | None = None
    sarvam_tts_speaker_kn: str | None = None
    sarvam_timeout_s: float = 20.0
    # Text-to-speech spend caps, counted in the database (characters sent, by day and in total). Past a cap
    # the app plays cached audio, then falls back to text.
    sarvam_daily_char_cap: int = 20000
    sarvam_total_char_cap: int = 25000

    # Gemini (reasoning, extraction, vision). A second key is a quota fallback.
    gemini_api_key: str | None = None
    gemini_api_key_secondary: str | None = None
    gemini_model: str = "gemini-flash-latest"
    gemini_fast_model: str = "gemini-flash-lite-latest"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    gemini_timeout_s: float = 20.0
    # On a 429, a 5xx or a timeout: one retry after this long, then this model (default GEMINI_MODEL when it differs
    # from the one asked for; set a lighter one here), then the next policy (Lyzr, then the owner).
    gemini_retry_delay_s: float = 0.8
    # A different, lighter model has its own capacity: a pinned GA free-tier model, not another "-latest" alias.
    gemini_fallback_model: str | None = "gemini-3.5-flash-lite"

    def gemini_ladder_warnings(self) -> list[str]:
        """Models the brain asks for (fast, then main) that the fallback would not help: same model, or none set."""
        if not self.gemini_api_key:
            return []
        if not self.gemini_fallback_model:
            return ["GEMINI_FALLBACK_MODEL is empty: a busy Gemini has no backup model"]
        return [f"GEMINI_FALLBACK_MODEL equals {name}: when it is busy the backup is equally busy"
                for name, model in (("GEMINI_FAST_MODEL", self.gemini_fast_model), ("GEMINI_MODEL", self.gemini_model))
                if model == self.gemini_fallback_model]
    gemini_daily_cap: int = 500  # requests a day, counted in the DB; past it a call falls back to Lyzr, then script

    # Lyzr Agent Studio (primary AI when a key is set; Gemini, then rules/script, are the fallbacks).
    # Agent ids come from `python -m app.cli lyzr-setup` (saved in the database); these override them.
    lyzr_api_key: str | None = None
    lyzr_dictation_enabled: bool = False
    lyzr_dictation_daily_cap: int = Field(default=25, ge=0)
    lyzr_base_url: str = "https://agent-prod.studio.lyzr.ai"
    lyzr_timeout_s: float = 12.0
    lyzr_provider_id: str = "OpenAI"
    lyzr_credential_id: str = "lyzr_openai"
    lyzr_model: str = "gpt-4o-mini"
    lyzr_daily_run_cap: int = 400  # stop spending credits past this many runs a day; fallbacks take over
    lyzr_agent_extract: str | None = None
    lyzr_agent_note: str | None = None
    lyzr_agent_call: str | None = None
    lyzr_agent_chat: str | None = None

    # Submission default: no external WhatsApp traffic. OpenWA requires an explicit
    # WHATSAPP_PROVIDER=openwa override; credentials alone never enable it.
    # "simulator" keeps messages in the database and shows them on the demo phone.
    whatsapp_provider: Literal["simulator", "meta", "openwa"] = "simulator"
    openwa_url: str = "http://127.0.0.1:2785"
    openwa_api_key: str | None = None
    openwa_session_id: str | None = None
    openwa_webhook_secret: str | None = None
    meta_wa_token: str | None = None
    meta_wa_phone_number_id: str | None = None
    meta_wa_app_secret: str | None = None
    meta_wa_verify_token: str | None = None
    meta_graph_version: str = "v21.0"
    meta_wa_template_name: str | None = None  # used outside the 24-hour window
    meta_wa_template_lang: str = "en_US"  # legacy single approved template translation
    meta_wa_template_codes: dict[str, str] = Field(default_factory=dict)  # approved variants, e.g. {"en":"en_US"}

    # Phone calls: "browser" rings the demo phone page (keypad PIN, then the agent); "plivo" places a real call.
    telephony_provider: Literal["browser", "plivo"] = "browser"
    plivo_auth_id: str | None = None
    plivo_auth_token: str | None = None
    plivo_number: str | None = None

    # Live jury carrier is separate from the default browser simulator.
    vobiz_live_enabled: bool = False
    vobiz_auth_id: str | None = None
    vobiz_auth_token: str | None = None
    vobiz_number: str | None = None
    vobiz_webhook_token: str | None = None
    # VOBIZ_TEST_ALLOWLIST: comma-separated handsets for a test period. Empty = public (caps still apply).
    # Renamed from VOBIZ_DIAL_ALLOWLIST on 17 Dec 2026 so the old Render value no longer restricts dialing.
    vobiz_test_allowlist: str = ""
    vobiz_calls_per_number_per_day: int = Field(default=1, ge=1, le=100)
    vobiz_calls_per_day: int = Field(default=15, ge=1, le=1000)
    vobiz_min_balance_rupees: float = Field(default=10, ge=10, allow_inf_nan=False)
    vobiz_sarvam_api_key: str | None = None
    vobiz_lyzr_api_key: str | None = None
    vobiz_lyzr_agent_call: str | None = None
    vobiz_gemini_api_key: str | None = None
    jury_start_per_minute: int = 10  # practice workspaces per minute from one address
    jury_pool_size: int = Field(default=3, ge=0, le=5)  # pre-built English practice workspaces (1 per other language)
    dry_run_token: str | None = None  # DRY_RUN_TOKEN: required by POST /api/demo/phone-line/dry-run (off when unset)
    # Which model runs the agent's conversation on a call. Greeting, language, name check, PIN and lockout are always
    # code. "lyzr" (the default) falls back to Gemini when it is set up, then to the script; "gemini" falls back to
    # Lyzr, then the script, on a timeout, an error or an unusable answer.
    call_brain: Literal["lyzr", "gemini", "script"] = "lyzr"
    # A hard cut-off, in seconds, for every call on a phone line (None = no limit).
    call_max_seconds: int | None = None

    # Keypad helpline: the PIN pepper is mixed into every PIN hash. Unset = the helpline will not start (in dev a
    # stable one is kept in data/pin_pepper.key, like the dev secret). Losing it means every karigar must be reset
    # through the owner flow.
    pin_pepper: str | None = None

    # Agent guardrails
    call_hours_start: int = 9
    call_hours_end: int = 20
    call_max_attempts_per_day: int = 2
    unconfirmed_reminder_hours: int = 2
    unpaid_nudge_days: int = 1  # the karigar should not wait for his pay: the owner is reminded the next day
    scheduler_interval_s: int = 60
    scheduler_enabled: bool = False  # the agent rings people by itself when on: set SCHEDULER_ENABLED=true deliberately
    demo_nightly_reset: bool = False  # a shared public demo: wipe and re-seed every night (demo mode only)
    demo_reset_hour: int = Field(default=3, ge=0, le=23)  # local time of the nightly reset

    rate_limit_per_minute: int = 30
    public_rate_limit_per_minute: int = Field(default=60, ge=1, le=10_000)
    login_rate_limit_per_minute: int = 10

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, v):
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @model_validator(mode="after")
    def _stable_dev_secret(self):
        # Parchi links are derived from the secret, so a dev secret must survive restarts.
        if "secret_key" not in self.model_fields_set and self.app_env == "dev":
            path = BACKEND_DIR / "data" / "secret.key"
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                path.write_text(secrets.token_urlsafe(32))
                path.chmod(0o600)
            self.secret_key = path.read_text().strip()
        return self

    @model_validator(mode="after")
    def _stable_dev_pin_pepper(self):
        # The demo phone asks for the karigar's PIN before the agent says anything about a job, so a dev install
        # needs a pepper too; like the dev secret it must survive restarts, or every saved PIN stops matching.
        if not self.pin_pepper and self.app_env == "dev":  # unset or empty in .env
            path = BACKEND_DIR / "data" / "pin_pepper.key"
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                path.write_text(secrets.token_urlsafe(32))
                path.chmod(0o600)
            self.pin_pepper = path.read_text().strip()
        return self

    @model_validator(mode="after")
    def _prod_safety(self):
        if self.app_env in {"prod", "jury"}:
            if self.app_env == "prod" and self.demo_mode:
                raise ValueError("DEMO_MODE must be false in prod")
            if "secret_key" not in self.model_fields_set or len(self.secret_key.strip()) < 32:
                raise ValueError("SECRET_KEY must be set (32+ chars) in prod")
            if not self.session_cookie_secure:
                raise ValueError("SESSION_COOKIE_SECURE must be true in prod")
            for origin in (self.public_web_url, self.public_api_url, *self.cors_origins):
                url = urlsplit(origin)
                if (url.scheme != "https" or not url.hostname or "*" in origin or url.username is not None
                        or url.password is not None or url.path not in ("", "/") or url.query or url.fragment):
                    raise ValueError("Production public URLs and CORS origins must be explicit HTTPS origins")
            if self.database_admin_url or self.demo_nightly_reset:
                raise ValueError("Demo administration must be disabled in prod")
            if self.telephony_provider == "plivo" and not (self.pin_pepper and self.sarvam_api_key):
                raise ValueError("Production Plivo calls require a verified recipient PIN flow and speech audio")
        if self.app_env == "jury":
            if not self.demo_mode or self.scheduler_enabled:
                raise ValueError("Hosted jury mode requires DEMO_MODE and a paused scheduler")
            if (self.telephony_provider != "browser" or self.whatsapp_provider != "simulator"
                    or self.sarvam_enabled or self.gemini_enabled or self.gemini_api_key_secondary
                    or self.lyzr_api_key or self.meta_wa_token or self.openwa_api_key or self.plivo_auth_token):
                raise ValueError("Hosted jury mode requires offline simulators without provider credentials")
            if not self.pin_pepper or len(self.pin_pepper.strip()) < 32 or self.pin_pepper == self.secret_key:
                raise ValueError("Hosted jury mode requires a separate PIN_PEPPER of at least 32 characters")
            if self.cors_origins != [self.public_web_url]:
                raise ValueError("Hosted jury mode accepts only PUBLIC_WEB_URL as its CORS origin")
            database = urlsplit(self.database_url)
            if (database.scheme not in {"postgres", "postgresql", "postgresql+psycopg"}
                    or not database.hostname or parse_qs(database.query).get("sslmode") != ["verify-full"]):
                raise ValueError("Hosted jury mode requires certificate-verified PostgreSQL")
        if self.vobiz_live_enabled:
            import re

            if (not self.demo_mode or self.whatsapp_provider != "simulator"
                    or self.telephony_provider != "browser" or self.scheduler_enabled or self.demo_nightly_reset):
                raise ValueError("Vobiz requires isolated demo workspaces, simulator WhatsApp and paused schedulers")
            if (not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", self.vobiz_auth_id or "")
                    or not self.vobiz_auth_token or not re.fullmatch(r"\+[1-9][0-9]{6,14}", self.vobiz_number or "")
                    or not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", self.vobiz_webhook_token or "")
                    or not self.vobiz_sarvam_api_key or not self.pin_pepper):
                raise ValueError("Vobiz needs account credentials, an E.164 number, a webhook token, speech and PIN")
            if self.call_max_seconds is not None and not 1 <= self.call_max_seconds <= 180:
                raise ValueError("Vobiz CALL_MAX_SECONDS must be between 1 and 180")
            from app.telephony.vobiz import allowed_numbers

            allowed_numbers(self.vobiz_test_allowlist)
        if self.whatsapp_provider == "meta":
            missing = [k for k in ("meta_wa_token", "meta_wa_phone_number_id", "meta_wa_app_secret",
                                   "meta_wa_verify_token") if not getattr(self, k)]
            if missing:
                raise ValueError(f"WHATSAPP_PROVIDER=meta needs {', '.join(m.upper() for m in missing)}")
        if self.whatsapp_provider == "openwa":
            if not self.openwa_api_key or not self.openwa_session_id or not self.openwa_webhook_secret:
                raise ValueError("OpenWA needs OPENWA_API_KEY, OPENWA_SESSION_ID and OPENWA_WEBHOOK_SECRET")
            if len(self.openwa_webhook_secret) < 32:
                raise ValueError("OPENWA_WEBHOOK_SECRET must have at least 32 characters")
            self.openwa_session_id = str(UUID(self.openwa_session_id))
            origin = urlsplit(self.openwa_url)
            local = origin.hostname in {"localhost", "127.0.0.1", "::1"}
            if (not origin.hostname or origin.username is not None or origin.password is not None
                    or origin.path not in ("", "/") or origin.query or origin.fragment
                    or not (origin.scheme == "https" or (origin.scheme == "http" and local))):
                raise ValueError("OPENWA_URL must be an HTTPS origin or a loopback HTTP origin")
        if self.telephony_provider == "plivo":
            missing = [k for k in ("plivo_auth_id", "plivo_auth_token", "plivo_number") if not getattr(self, k)]
            if missing:
                raise ValueError(f"TELEPHONY_PROVIDER=plivo needs {', '.join(m.upper() for m in missing)}")
        return self

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def sarvam_enabled(self) -> bool:
        return bool(self.sarvam_api_key)

    @property
    def gemini_enabled(self) -> bool:
        return bool(self.gemini_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
