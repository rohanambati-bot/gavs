"""Only run with the disposable PostgreSQL instance from check_postgres.sh."""

import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.db import events, init_db, jobs, verify_schema
from app.services import ledger
from app.services.directory import create_shop
from tests.integration.test_lifecycle import issue_demo_job

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="requires disposable Postgres"),
]


def test_job_cannot_move_to_another_shop_or_missing_worker(seeded, shop_id, ramesh):
    job_id = issue_demo_job(seeded, shop_id, ramesh).job["job_id"]
    with seeded.engine.begin() as conn:
        other = create_shop(conn, seeded.clock, name="Second", passcode="synthetic")
    for values in ({"shop_id": other}, {"karigar_id": "missing"}):
        with pytest.raises(IntegrityError) as error, seeded.engine.begin() as conn:
            conn.execute(update(jobs).where(jobs.c.id == job_id).values(**values))
        assert error.value.orig.sqlstate == "23503"
    with pytest.raises(DBAPIError, match="append-only"), seeded.engine.begin() as conn:
        conn.execute(text("TRUNCATE events"))
    assert ledger.verify(seeded, shop_id)["ok"]


def test_concurrent_issues_keep_one_contiguous_chain(seeded, shop_id, ramesh):
    start = Barrier(4)

    def issue(_):
        start.wait(timeout=10)
        return issue_demo_job(seeded, shop_id, ramesh).event

    with ThreadPoolExecutor(max_workers=4) as pool:
        issued = list(pool.map(issue, range(4)))
    numbers = sorted(e["payload"]["job_no"] for e in issued)
    assert numbers == list(range(numbers[0], numbers[0] + 4))
    assert len({e["seq"] for e in issued}) == 4
    assert ledger.verify(seeded, shop_id)["ok"]


def test_upgrade_keeps_existing_ledger(seeded, shop_id):
    expected = select(events.c.seq, events.c.hash).order_by(events.c.seq)
    with seeded.engine.begin() as conn:
        before = conn.execute(expected).all()
        # Reproduce the pre-migration schema on the synthetic fixture only.
        conn.execute(text("ALTER TABLE events DROP CONSTRAINT fk_events_worker, DROP CONSTRAINT fk_events_job, "
                          "DROP CONSTRAINT ck_events_job_has_worker"))
        conn.execute(text("ALTER TABLE jobs DROP CONSTRAINT fk_jobs_worker, DROP CONSTRAINT uq_jobs_shop_worker_id"))
        conn.execute(text("ALTER TABLE karigars DROP CONSTRAINT uq_karigars_shop_id"))
        conn.execute(text("DROP TABLE hgh_migrations"))
    with pytest.raises(RuntimeError, match="Schema incomplete"):
        verify_schema(seeded.engine)
    init_db(seeded.engine)
    init_db(seeded.engine)
    verify_schema(seeded.engine)
    with seeded.engine.connect() as conn:
        assert before and conn.execute(expected).all() == before
    assert ledger.verify(seeded, shop_id)["ok"]
