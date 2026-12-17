"""Production's database is ~90 ms away per round trip: guard the number of statements a karigar's tap costs, and the
idle-connection check that replaced pool_pre_ping."""
from sqlalchemy import create_engine, event, text

from app import db


def test_a_connection_idle_past_the_limit_is_checked_and_a_dead_one_replaced(monkeypatch):
    engine = create_engine("sqlite://")
    db._ping_when_idle(engine, idle_s=0.0)
    pings = []

    def dead_once(dbapi_conn):
        pings.append(dbapi_conn)
        if len(pings) == 1:
            raise RuntimeError("server closed the connection")
        return True

    monkeypatch.setattr(engine.dialect, "do_ping", dead_once)
    with engine.connect() as conn:  # brand new: no ping
        first = conn.connection.dbapi_connection
    assert pings == []
    with engine.connect() as conn:  # idle (limit 0): pinged, found dead, replaced by a fresh connection
        assert conn.execute(text("SELECT 1")).scalar() == 1
        assert conn.connection.dbapi_connection is not first
    assert pings == [first]


def test_a_busy_connection_is_not_pinged(monkeypatch):
    engine = create_engine("sqlite://")
    db._ping_when_idle(engine, idle_s=60.0)
    monkeypatch.setattr(engine.dialect, "do_ping", lambda c: (_ for _ in ()).throw(AssertionError("pinged")))
    for _ in range(3):
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))


def test_describe_link_names_the_pooler_mode_without_the_host():
    assert db.describe_link("postgresql://u:secret@aws-0-ap-south-1.pooler.supabase.com:6543/postgres") \
        == "supavisor transaction mode (port 6543)"
    assert db.describe_link("postgresql://u:secret@aws-0-ap-south-1.pooler.supabase.com:5432/postgres") \
        == "supavisor session mode (port 5432)"
    assert "secret" not in db.describe_link("postgresql://u:secret@db.x.supabase.co:5432/postgres")


def test_a_karigar_dispute_stays_within_its_round_trip_budget(app_ctx):
    from app.services import jobs, jury_pool

    app_ctx.settings.pin_pepper = "p" * 40
    shop = jury_pool.build(app_ctx, "en", crew=False)
    statements = []
    commits = []
    event.listen(app_ctx.engine, "before_cursor_execute", lambda *a, **k: statements.append(a[2]))
    event.listen(app_ctx.engine, "commit", lambda *a: commits.append(len(statements)))
    jobs.karigar_dispute(app_ctx, job_id=shop["job_id"], version_seq=None, text="wrong weight", channel="parchi_link")
    # The command's own transaction (what the karigar waits for on production; message sends happen after it).
    assert commits and commits[0] <= 9, statements[:commits[0]]


def test_the_owner_live_message_carries_the_job_and_karigar_streams_never_do(app_ctx, owner):
    from app.core.realtime import job_topic, karigar_topic, shop_topic
    from app.services import jobs, jury_pool

    app_ctx.settings.pin_pepper = "p" * 40
    shop = jury_pool.build(app_ctx, "en", crew=False)
    sent: list[tuple[str, dict]] = []
    app_ctx.hub.listening = lambda topic: topic == shop_topic(shop["shop_id"])  # an owner screen is open
    app_ctx.hub.publish = lambda topic, msg: sent.append((topic, msg))
    jobs.karigar_dispute(app_ctx, job_id=shop["job_id"], version_seq=None, text="wrong weight", channel="parchi_link")
    events = [(topic, m) for topic, m in sent if m.get("kind") == "event"]
    pushed = next(m for topic, m in events if topic == shop_topic(shop["shop_id"]))["job"]
    assert pushed["state"]["status"] == "disputed" and pushed["id"] == shop["job_id"]
    assert "wrong weight" in str(pushed)
    karigar_side = [m for topic, m in sent if topic in (job_topic(shop["job_id"]), karigar_topic(shop["karigar_id"]))]
    assert karigar_side and all("job" not in m for m in karigar_side)  # parchi and home streams: bare notice only


def test_no_snapshot_is_read_when_no_owner_is_listening(app_ctx):
    from app.services import jobs, jury_pool, views

    app_ctx.settings.pin_pepper = "p" * 40
    shop = jury_pool.build(app_ctx, "en", crew=False)
    calls = []
    original = views.owner_job_detail
    views.owner_job_detail = lambda *a, **k: calls.append(1) or original(*a, **k)
    try:
        jobs.karigar_dispute(app_ctx, job_id=shop["job_id"], version_seq=None, text="x", channel="parchi_link")
    finally:
        views.owner_job_detail = original
    assert calls == []
