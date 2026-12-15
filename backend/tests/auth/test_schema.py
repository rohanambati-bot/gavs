"""PIN columns: fresh DB, and an old DB built from the pre-change karigars table."""

from __future__ import annotations

from sqlalchemy import (
    Column,
    ForeignKey,
    MetaData,
    String,
    Table,
    UniqueConstraint,
    create_engine,
    insert,
    inspect,
    select,
    text,
)

from app.db import init_db, karigars, make_engine

NEW_COLS = {"pin_hash", "pin_salt", "pin_set_at", "failed_pin_attempts", "locked_until"}


def _old_karigars(md: MetaData) -> None:
    """The karigars table as of main@39308c0 (before the PIN columns)."""
    Table("shops", md, Column("id", String(40), primary_key=True))
    Table(
        "karigars", md,
        Column("id", String(40), primary_key=True),
        Column("shop_id", String(40), ForeignKey("shops.id"), nullable=False),
        Column("name", String(120)),
        Column("name_local", String(120)),
        Column("phone", String(20)),
        Column("language", String(8), nullable=False, default="hi"),
        Column("calls_consent_at", String(32)),
        Column("data_consent_at", String(32)),
        Column("portal_token_hash", String(64), unique=True),
        Column("last_inbound_at", String(32)),
        Column("created_at", String(32), nullable=False),
        Column("erased_at", String(32)),
        UniqueConstraint("shop_id", "phone", name="uq_karigar_phone"),
    )


def test_fresh_db_has_pin_columns_and_code_table(tmp_path):
    eng = make_engine(f"sqlite:///{tmp_path / 'f.db'}")
    init_db(eng)
    insp = inspect(eng)
    assert {c["name"] for c in insp.get_columns("karigars")} >= NEW_COLS
    assert {"code_hash", "karigar_id", "expires_at", "used_at"} <= {
        c["name"] for c in insp.get_columns("pin_setup_codes")}
    init_db(eng)  # second run is a no-op


def test_old_db_gains_columns_and_keeps_rows(tmp_path):
    url = f"sqlite:///{tmp_path / 'old.db'}"
    raw = create_engine(url)
    md = MetaData()
    _old_karigars(md)
    md.create_all(raw)
    with raw.begin() as c:
        c.execute(insert(md.tables["shops"]).values(id="s1"))
        c.execute(insert(md.tables["karigars"]).values(
            id="k1", shop_id="s1", name="Ramesh", phone="+911", language="hi", created_at="2026-01-01"))
    raw.dispose()

    eng = make_engine(url)
    init_db(eng)
    assert {c["name"] for c in inspect(eng).get_columns("karigars")} >= NEW_COLS
    with eng.connect() as c:
        row = c.execute(select(karigars)).mappings().one()
    assert row["name"] == "Ramesh" and row["failed_pin_attempts"] == 0 and row["pin_hash"] is None
    init_db(eng)
    with eng.connect() as c:
        assert c.execute(text("select count(*) from karigars")).scalar() == 1


def test_postgres_fixtures_refuse_hosted_and_shared_databases(tmp_path, monkeypatch):
    import pytest

    from tests.conftest import make_settings

    for url in ("postgresql+psycopg://hosted.example/hgh_test", "postgres://localhost/postgres",
                "postgresql://localhost/hgh_test?host=remote.example"):
        monkeypatch.setenv("TEST_DATABASE_URL", url)
        with pytest.raises(RuntimeError, match="disposable local"):
            make_settings(tmp_path)
