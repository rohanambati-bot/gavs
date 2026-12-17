"""Database schema and engine.

One append-only `events` table is the real record. Everything else is either a summary rebuilt
from it (`jobs`), personal data kept apart so it can be erased (`karigars`), or operational
state that is not part of the record (messages, calls, links, settings).

Events never hold names or phone numbers, only ids, weights, money and times. That is what lets
a karigar's personal details be erased without breaking the chain.
"""

from __future__ import annotations

import time
from pathlib import Path

from sqlalchemy import (
    JSON,
    BigInteger,
    Column,
    Connection,
    Engine,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    PrimaryKeyConstraint,
    String,
    Table,
    Text,
    UniqueConstraint,
    create_engine,
    event,
    exc,
    inspect,
    text,
)

metadata = MetaData()

request_counts = Table(
    "request_counts", metadata,
    Column("key", String(60), primary_key=True),
    Column("n", Integer, nullable=False),
)

shops = Table(
    "shops", metadata,
    Column("id", String(40), primary_key=True),
    Column("name", String(120), nullable=False),
    Column("name_local", String(120)),
    Column("owner_name", String(120)),
    Column("owner_phone", String(20)),
    Column("language", String(8), nullable=False, default="en"),
    Column("passcode_hash", String(200), nullable=False),
    Column("loss_tolerance_mg", Integer, nullable=False, default=20),
    Column("created_at", String(32), nullable=False),
    Column("gstin", String(15)),  # for the job-work challan and the ITC-04 draft
)

staff_accounts = Table(
    "staff_accounts", metadata,
    Column("id", String(40), primary_key=True),
    Column("shop_id", String(40), ForeignKey("shops.id"), nullable=False),
    Column("username", String(40), nullable=False),
    Column("name", String(120), nullable=False),
    Column("passcode_hash", String(200), nullable=False),
    Column("revoked_at", String(32)),
    UniqueConstraint("shop_id", "username", name="uq_staff_shop_username"),
)

karigars = Table(
    "karigars", metadata,
    Column("id", String(40), primary_key=True),
    Column("shop_id", String(40), ForeignKey("shops.id"), nullable=False),
    Column("name", String(120)),
    Column("name_local", String(120)),
    Column("phone", String(20)),
    Column("language", String(8), nullable=False, default="en"),
    Column("calls_consent_at", String(32)),
    Column("data_consent_at", String(32)),
    Column("portal_token_hash", String(64), unique=True),
    Column("last_inbound_at", String(32)),
    Column("created_at", String(32), nullable=False),
    Column("erased_at", String(32)),
    # Keypad helpline PIN. Hash and salt are hex; never exposed by any endpoint.
    Column("pin_hash", String(64)),
    Column("pin_salt", String(32)),
    Column("pin_set_at", String(32)),
    Column("failed_pin_attempts", Integer, nullable=False, default=0, server_default="0"),
    Column("locked_until", String(32)),
    # His UPI ID (name@bank), for paying his labour from the owner's own UPI app. Shown to the owner only.
    Column("upi_id", String(80)),
    UniqueConstraint("shop_id", "phone", name="uq_karigar_phone"),
)

pin_setup_codes = Table(
    "pin_setup_codes", metadata,
    Column("code_hash", String(64), primary_key=True),
    Column("karigar_id", String(40), ForeignKey("karigars.id"), nullable=False),
    Column("expires_at", String(32), nullable=False),
    Column("used_at", String(32)),
)

jobs = Table(
    "jobs", metadata,
    Column("id", String(40), primary_key=True),
    Column("shop_id", String(40), ForeignKey("shops.id"), nullable=False),
    Column("karigar_id", String(40), ForeignKey("karigars.id"), nullable=False),
    Column("job_no", Integer, nullable=False),
    Column("status", String(20), nullable=False),
    Column("due_date", String(10), nullable=False),
    Column("issued_mg", BigInteger, nullable=False),
    Column("state", JSON, nullable=False),
    Column("parchi_token_hash", String(64), unique=True, nullable=False),
    Column("last_seq", BigInteger, nullable=False),
    Column("updated_at", String(32), nullable=False),
    UniqueConstraint("shop_id", "job_no", name="uq_job_no"),
    Index("ix_jobs_shop_status", "shop_id", "status"),
    Index("ix_jobs_karigar", "karigar_id"),
)

events = Table(
    "events", metadata,
    Column("shop_id", String(40), ForeignKey("shops.id"), nullable=False),
    Column("seq", BigInteger, nullable=False),
    Column("job_id", String(40)),
    Column("karigar_id", String(40)),
    Column("type", String(40), nullable=False),
    Column("payload", JSON, nullable=False),
    Column("actor", String(20), nullable=False),
    Column("channel", String(20), nullable=False),
    Column("created_at", String(32), nullable=False),
    Column("prev_hash", String(64), nullable=False),
    Column("hash", String(64), nullable=False),
    PrimaryKeyConstraint("shop_id", "seq", name="pk_events"),
    UniqueConstraint("shop_id", "prev_hash", name="uq_events_prev"),  # no forks in the chain
    Index("ix_events_job", "job_id", "seq"),
    Index("ix_events_hash8", "hash"),
)

# Migration 001 adds a PostgreSQL FK to jobs. Demo reset must remove events first.
events.add_is_dependent_on(jobs)

gold_rates = Table(
    "gold_rates", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("shop_id", String(40), ForeignKey("shops.id"), nullable=False),
    Column("date", String(10), nullable=False),
    Column("karat", Integer, nullable=False),
    Column("paise_per_g", BigInteger, nullable=False),
    Column("source", String(80), nullable=False),
    Column("created_at", String(32), nullable=False),
    UniqueConstraint("shop_id", "date", "karat", name="uq_rate_day"),
)

calls = Table(
    "calls", metadata,
    Column("id", String(40), primary_key=True),
    Column("shop_id", String(40), ForeignKey("shops.id"), nullable=False),
    Column("job_id", String(40)),
    Column("karigar_id", String(40)),
    Column("direction", String(10), nullable=False),  # outbound | inbound
    Column("purpose", String(30), nullable=False),  # due_tomorrow | overdue | unconfirmed | inbound
    Column("transport", String(20), nullable=False),  # browser | plivo
    Column("status", String(20), nullable=False),  # ringing | in_progress | completed | no_answer | failed
    Column("token_hash", String(64), unique=True),
    Column("provider_call_id", String(80)),
    Column("attempt_date", String(10), nullable=False),
    Column("transcript", JSON, nullable=False, default=list),
    Column("state", JSON),  # dialogue state, so any transport can resume the call
    Column("trace", JSON),  # ordered steps with timestamps (app/agent/trace.py): never a digit, PIN or code
    Column("summary", Text),
    Column("outcome", JSON),
    Column("audio_url", String(300)),
    Column("created_at", String(32), nullable=False),
    Column("started_at", String(32)),
    Column("ended_at", String(32)),
    Index("ix_calls_job", "job_id"),
)

phone_tickets = Table(
    "phone_tickets", metadata,
    Column("call_ref", String(80), primary_key=True),
    Column("phone", String(20)),
    Column("expires_at", String(32), nullable=False),
)

messages = Table(
    "messages", metadata,
    Column("id", String(40), primary_key=True),
    Column("shop_id", String(40), ForeignKey("shops.id"), nullable=False),
    Column("karigar_id", String(40)),
    Column("to_role", String(10), nullable=False),  # karigar | owner
    Column("direction", String(4), nullable=False),  # out | in
    Column("kind", String(30), nullable=False),
    Column("body", Text, nullable=False),
    Column("buttons", JSON),
    Column("link", String(300)),
    Column("job_id", String(40)),
    Column("event_seq", BigInteger),
    Column("receipt_code", String(9)),
    Column("provider", String(20), nullable=False),
    Column("provider_message_id", String(120)),
    Column("template_text", Text),
    Column("language", String(8)),
    Column("attempted_at", String(32)),
    Column("status", String(20), nullable=False),  # queued | sent | delivered | read | failed | window_closed
    Column("error", Text),
    Column("created_at", String(32), nullable=False),
    Index("ix_messages_karigar", "karigar_id", "created_at"),
    Index("ix_messages_provider_id", "provider_message_id"),
)

pending_confirmations = Table(
    "pending_confirmations", metadata,
    Column("message_id", String(40), ForeignKey("messages.id"), primary_key=True),
    Column("job_id", String(40), ForeignKey("jobs.id"), nullable=False),
    Column("version_seq", BigInteger, nullable=False),
)

conversation_state = Table(
    "conversation_state", metadata,
    Column("karigar_id", String(40), primary_key=True),
    Column("kind", String(30), nullable=False),
    Column("data", JSON, nullable=False),
    Column("expires_at", String(32), nullable=False),
)

share_links = Table(
    "share_links", metadata,
    Column("id", String(40), primary_key=True),
    Column("karigar_id", String(40), ForeignKey("karigars.id"), nullable=False),
    Column("token_hash", String(64), unique=True, nullable=False),
    Column("created_at", String(32), nullable=False),
    Column("expires_at", String(32), nullable=False),
    Column("revoked_at", String(32)),
    Column("linked_ids", JSON),
)

# A refiner's report on the dust and sweepings of one job. The refiner opens a private link (only its hash is kept),
# enters the fine gold recovered and may attach the assay slip; nothing changes until the owner applies it, which
# adds a correction to the return (append-only, like every change) and runs the loss check again.
refiner_requests = Table(
    "refiner_requests", metadata,
    Column("id", String(40), primary_key=True),
    Column("shop_id", String(40), ForeignKey("shops.id"), nullable=False),
    Column("job_id", String(40), nullable=False),
    Column("return_seq", Integer, nullable=False),
    Column("token_hash", String(64), unique=True, nullable=False),
    Column("created_at", String(32), nullable=False),
    Column("fine_mg", Integer),
    Column("note", String(300)),
    Column("upload_id", String(40)),
    Column("reported_at", String(32)),
    Column("applied_seq", Integer),
    Column("applied_at", String(32)),
)

# One saved answer per Idempotency-Key, so an action queued on a phone while offline and sent again later is
# recorded exactly once.
idempotency_keys = Table(
    "idempotency_keys", metadata,
    Column("key", String(80), primary_key=True),
    Column("shop_id", String(40), nullable=False),
    Column("route", String(80), nullable=False),
    Column("request_hash", String(64)),
    Column("status", Integer, nullable=False),
    Column("response", JSON, nullable=False),
    Column("created_at", String(32), nullable=False),
)

anchors = Table(
    "anchors", metadata,
    Column("shop_id", String(40), ForeignKey("shops.id"), nullable=False),
    Column("day", String(10), nullable=False),
    Column("seq", BigInteger, nullable=False),
    Column("hash", String(64), nullable=False),
    Column("sent_at", String(32), nullable=False),
    PrimaryKeyConstraint("shop_id", "day", name="pk_anchors"),
)

uploads = Table(
    "uploads", metadata,
    Column("id", String(40), primary_key=True),
    Column("shop_id", String(40), ForeignKey("shops.id"), nullable=False),
    Column("kind", String(20), nullable=False),  # scale_photo | voice_note | call_audio
    Column("content_type", String(80), nullable=False),
    Column("path", String(300), nullable=False),
    Column("sha256", String(64), nullable=False),
    Column("size", Integer, nullable=False),
    Column("reading", JSON),
    Column("created_at", String(32), nullable=False),
)

app_settings = Table(
    "app_settings", metadata,
    Column("key", String(60), primary_key=True),
    Column("value", JSON, nullable=False),
)

APPEND_ONLY_MESSAGE = "events are append-only; add a correction instead"

SQLITE_TRIGGERS = [
    f"""CREATE TRIGGER IF NOT EXISTS events_no_update BEFORE UPDATE ON events
        BEGIN SELECT RAISE(ABORT, '{APPEND_ONLY_MESSAGE}'); END""",
    f"""CREATE TRIGGER IF NOT EXISTS events_no_delete BEFORE DELETE ON events
        BEGIN SELECT RAISE(ABORT, '{APPEND_ONLY_MESSAGE}'); END""",
]

POSTGRES_TRIGGERS = [
    f"""CREATE OR REPLACE FUNCTION forbid_change() RETURNS trigger AS $$
        BEGIN RAISE EXCEPTION '{APPEND_ONLY_MESSAGE}'; END; $$ LANGUAGE plpgsql""",
    "DROP TRIGGER IF EXISTS events_append_only ON events",
    """CREATE TRIGGER events_append_only BEFORE UPDATE OR DELETE ON events
        FOR EACH ROW EXECUTE FUNCTION forbid_change()""",
    # Row triggers do not fire on TRUNCATE, so that needs its own statement trigger.
    "DROP TRIGGER IF EXISTS events_no_truncate ON events",
    """CREATE TRIGGER events_no_truncate BEFORE TRUNCATE ON events
        FOR EACH STATEMENT EXECUTE FUNCTION forbid_change()""",
]


def make_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        path = url.removeprefix("sqlite:///")
        if path and path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        eng = create_engine(url, connect_args={"check_same_thread": False, "timeout": 30})

        @event.listens_for(eng, "connect")
        def _sqlite_connect(dbapi_conn, _record):
            dbapi_conn.isolation_level = None  # let SQLAlchemy's "begin" hook decide how to begin
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA busy_timeout=30000")
            cur.close()

        @event.listens_for(eng, "begin")
        def _sqlite_begin(conn):
            # Write transactions take the write lock up front, so two appends can never read the same
            # chain head. Reads stay deferred so they never wait on, or block, a writer (WAL mode).
            immediate = conn.get_execution_options().get("sqlite_immediate")
            conn.exec_driver_sql("BEGIN IMMEDIATE" if immediate else "BEGIN")

        return eng
    # Supabase supplies plain PostgreSQL URLs. Use the installed psycopg v3 driver.
    if url.startswith(("postgres://", "postgresql://")):
        url = "postgresql+psycopg://" + url.split("://", 1)[1]
    # The database is a long way from the app (Render Singapore -> Supabase Mumbai, ~90 ms a round trip), so every
    # avoidable round trip counts. TCP keepalives hold idle pooled connections open; see _ping_when_idle.
    eng = create_engine(url, pool_size=5, max_overflow=5, pool_recycle=1800, hide_parameters=True,
                        connect_args={"keepalives": 1, "keepalives_idle": 30, "keepalives_interval": 10,
                                      "keepalives_count": 3})
    _ping_when_idle(eng, IDLE_PING_S)
    return eng


IDLE_PING_S = 30.0


def read_only(engine: Engine) -> Connection:
    """A connection for reads only. On Postgres it runs in autocommit, so there is no BEGIN and no ROLLBACK: two round
    trips (~125 ms on production) saved per read. Each statement sees committed data, exactly as in the default
    READ COMMITTED transaction. Never write through it: there is no transaction to roll back."""
    conn = engine.connect()
    if engine.dialect.name == "postgresql":
        conn.execution_options(isolation_level="AUTOCOMMIT")
    return conn


def describe_link(url: str) -> str:
    """How the app reaches Postgres, for the startup log: pooler kind and port only, never the host or credentials."""
    from urllib.parse import urlsplit

    parts = urlsplit(url)
    host = parts.hostname or ""
    kind = ("supavisor transaction mode" if parts.port == 6543 else "supavisor session mode") \
        if host.endswith("pooler.supabase.com") else "direct" if host.endswith("supabase.co") else "other"
    return f"{kind} (port {parts.port or 5432})"


def time_round_trips(engine: Engine) -> dict[str, float]:
    """Milliseconds: a fresh connection (TCP + TLS + auth), SELECT 1 on that connection, and a pooled checkout plus
    SELECT 1, as a request pays it. Medians of five."""
    import statistics

    def ms(t0: float) -> float:
        return (time.perf_counter() - t0) * 1000

    t0 = time.perf_counter()
    raw = engine.raw_connection()  # at startup the pool is empty, so this is a new connection
    fresh = ms(t0)
    warm = []
    try:
        for _ in range(5):
            t0 = time.perf_counter()
            cur = raw.cursor()
            cur.execute("SELECT 1")
            cur.fetchall()
            cur.close()
            warm.append(ms(t0))
        raw.rollback()
    finally:
        raw.close()  # back to the pool
    pooled = []
    for _ in range(5):
        t0 = time.perf_counter()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1")).all()
        pooled.append(ms(t0))
    return {"fresh_connect": round(fresh), "select1_warm": round(statistics.median(warm)),
            "select1_warm_min": round(min(warm)), "pooled_checkout_select1": round(statistics.median(pooled))}


def _ping_when_idle(engine: Engine, idle_s: float) -> None:
    """pool_pre_ping costs one round trip on every checkout. Ping only a connection that sat idle long enough to have
    been dropped by the pooler or the network; a dead one raises DisconnectionError, so the pool replaces it before
    the request uses it (same safety as pool_pre_ping, without the cost when the app is busy)."""

    @event.listens_for(engine, "checkin")
    def _checkin(dbapi_conn, record):
        record.info["idle_since"] = time.monotonic()

    @event.listens_for(engine, "checkout")
    def _checkout(dbapi_conn, record, proxy):
        since = record.info.get("idle_since")
        if since is None or time.monotonic() - since < idle_s:
            return
        try:
            alive = engine.dialect.do_ping(dbapi_conn)
        except Exception as e:  # any failure means the connection cannot be trusted
            raise exc.DisconnectionError() from e
        if not alive:
            raise exc.DisconnectionError()


def write_begin(engine: Engine):
    """Begin a write transaction (BEGIN IMMEDIATE on SQLite; a normal transaction on Postgres)."""
    return engine.execution_options(sqlite_immediate=True).begin()


def install_append_only(engine: Engine) -> None:
    statements = SQLITE_TRIGGERS if engine.dialect.name == "sqlite" else POSTGRES_TRIGGERS
    with engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))


def _add_missing_columns(conn: Connection, table: Table, names: tuple[str, ...]) -> None:
    """Additive only: create_all never adds columns to a table that already exists."""
    have = {c["name"] for c in inspect(conn).get_columns(table.name)}
    missing = [table.c[n] for n in names if n not in have]
    if not missing:
        return
    for col in missing:
        ddl = f"ALTER TABLE {table.name} ADD COLUMN {col.name} {col.type.compile(conn.dialect)}"
        if not col.nullable:
            ddl += f" NOT NULL DEFAULT {col.server_default.arg}"
        conn.execute(text(ddl))


_MIGRATIONS = (Path(__file__).with_name("migrations") / "001_shop_integrity.sql",)
_HISTORY = """CREATE TABLE IF NOT EXISTS hgh_migrations (
    version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now()
)"""


def _migrate_postgres(conn: Connection) -> None:
    conn.execute(text(_HISTORY))
    applied = set(conn.scalars(text("SELECT version FROM hgh_migrations")))
    for migration in _MIGRATIONS:
        if migration.stem not in applied:
            conn.exec_driver_sql(migration.read_text(encoding="utf-8"))
            conn.execute(text("INSERT INTO hgh_migrations(version) VALUES (:v)"), {"v": migration.stem})


def init_db(engine: Engine) -> None:
    with engine.begin() as conn:
        postgres = conn.dialect.name == "postgresql"
        if postgres:
            conn.execute(text("SELECT pg_advisory_xact_lock(hashtext('hgh:migrations'))"))
        metadata.create_all(conn)
        _add_missing_columns(conn, karigars, ("pin_hash", "pin_salt", "pin_set_at", "failed_pin_attempts",
                                              "locked_until", "upi_id"))
        _add_missing_columns(conn, idempotency_keys, ("request_hash",))
        _add_missing_columns(conn, calls, ("trace",))
        _add_missing_columns(conn, messages, ("template_text", "language", "attempted_at"))
        _add_missing_columns(conn, share_links, ("linked_ids",))
        _add_missing_columns(conn, shops, ("gstin",))
        if postgres:
            _migrate_postgres(conn)
        for stmt in POSTGRES_TRIGGERS if postgres else SQLITE_TRIGGERS:
            conn.execute(text(stmt))


def verify_schema(engine: Engine) -> None:
    """Read-only startup check for a production runtime with no schema ownership."""
    with engine.connect() as conn:
        inspector = inspect(conn)
        present = set(inspector.get_table_names())
        reflected = inspector.get_multi_columns(filter_names=list(metadata.tables))
        for table in metadata.sorted_tables:
            columns = {col["name"] for col in reflected.get((None, table.name), ())}
            if set(table.c.keys()) - columns:
                raise RuntimeError(f"Schema incomplete at {table.name}. Run init-db with the migration role.")
        if conn.dialect.name == "postgresql":
            if "hgh_migrations" not in present or {m.stem for m in _MIGRATIONS} - set(
                conn.scalars(text("SELECT version FROM hgh_migrations"))
            ):
                raise RuntimeError("Schema incomplete. Run init-db with the migration role.")
            triggers = conn.execute(text(
                "SELECT tgname FROM pg_trigger WHERE tgrelid = 'events'::regclass AND tgenabled IN ('O', 'A')"
            )).scalars()
            required = {"events_append_only", "events_no_truncate"}
        else:
            triggers = conn.execute(text(
                "SELECT name FROM sqlite_master WHERE type='trigger' AND tbl_name='events'"
            )).scalars()
            required = {"events_no_update", "events_no_delete"}
        if required - set(triggers):
            raise RuntimeError("Ledger protection is missing. Inspect the database before resuming writes.")


def postgres_ddl() -> str:
    """SQL to paste into the Supabase SQL editor (tables, then the append-only lock)."""
    from sqlalchemy.dialects import postgresql
    from sqlalchemy.schema import CreateIndex, CreateTable

    dialect = postgresql.dialect()
    parts = []
    for table in metadata.sorted_tables:
        parts.append(str(CreateTable(table).compile(dialect=dialect)).strip() + ";")
        parts.extend(str(CreateIndex(ix).compile(dialect=dialect)).strip() + ";" for ix in table.indexes)
    parts.append(_HISTORY + ";")
    for migration in _MIGRATIONS:
        parts.append(migration.read_text(encoding="utf-8"))
        insert_version = text("INSERT INTO hgh_migrations(version) VALUES (:v)").bindparams(v=migration.stem)
        parts.append(str(insert_version.compile(dialect=dialect, compile_kwargs={"literal_binds": True})) + ";")
    parts.extend(s.strip() + ";" for s in POSTGRES_TRIGGERS)
    parts.append(
        "-- The app's own role must not be able to rewrite history, even without the trigger:\n"
        "-- REVOKE UPDATE, DELETE, TRUNCATE ON events FROM app_user;"
    )
    return "\n\n".join(parts)
