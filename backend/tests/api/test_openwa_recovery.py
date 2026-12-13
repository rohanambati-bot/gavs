"""Restart the real webhook server on a disposable database. Only the outbound gateway is substituted."""

import hashlib
import hmac
import json
import multiprocessing
import os
import socket
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from time import monotonic, sleep

import httpx
import pytest
import uvicorn
from sqlalchemy import func, select

from app.context import build_context
from app.db import events, karigars, messages, pending_confirmations
from app.domain.units import receipt_code
from app.integrations.openwa import OpenWA
from app.integrations.whatsapp import InboundMessage
from app.main import create_app
from app.services import inbound
from app.services import jobs as commands
from app.services.ledger import verify
from tests.api.test_openwa import SECRET, SESSION

INCOMING_ID = "pilot-confirmation-recovery"
CRASH_EXIT = 86


def _gateway(request):
    return httpx.Response(201, json={"messageId": request.headers["Idempotency-Key"]})


def _serve(settings, sock, crash):
    ctx = build_context(settings)
    with httpx.Client(transport=httpx.MockTransport(_gateway)) as gateway:
        ctx.whatsapp = OpenWA(settings, gateway)
        if crash:
            confirm = commands.karigar_confirm

            def interrupted(*args, **kwargs):
                result = confirm(*args, **kwargs)
                # Both the event and receipt have been written to the transaction here.
                if crash == "before_commit":
                    os._exit(CRASH_EXIT)
                kwargs["transaction"].after_commit(lambda: os._exit(CRASH_EXIT))
                return result

            commands.karigar_confirm = interrupted
        config = uvicorn.Config(create_app(settings, ctx=ctx), log_level="error", access_log=False)
        uvicorn.Server(config).run(sockets=[sock])


@contextmanager
def _server(settings, crash=None):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        proc = multiprocessing.get_context("spawn").Process(target=_serve, args=(settings, sock, crash))
        proc.start()
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=5, trust_env=False) as client:
            deadline = monotonic() + 15
            while proc.is_alive() and monotonic() < deadline:
                try:
                    if client.get("/api/health").is_success:
                        break
                except httpx.TransportError:
                    pass
                sleep(0.05)
            else:
                pytest.fail(f"test server did not start (exit {proc.exitcode})")
            yield client, proc
    finally:
        if proc.is_alive():
            proc.terminate()
        proc.join(10)
        if proc.is_alive():
            proc.kill()
            proc.join(5)
        proc.close()


@pytest.mark.parametrize("crash", ["before_commit", "after_commit"])
def test_confirmation_survives_server_exit(app_ctx, demo_job, shop_id, passcode, ramesh, crash):
    settings = app_ctx.settings
    settings.openwa_session_id = SESSION
    settings.openwa_webhook_secret = SECRET
    job_id = demo_job["id"]
    with app_ctx.engine.connect() as conn:
        phone = conn.scalar(select(karigars.c.phone).where(karigars.c.id == ramesh))
    body = json.dumps({"sessionId": SESSION, "event": "message.received", "data": {
        "id": INCOMING_ID, "from": phone.lstrip("+") + "@c.us", "kind": "individual", "type": "text",
        "body": f"reply c:{job_id}:{demo_job['state']['version_seq']}",
    }}).encode()
    signature = hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()

    def deliver(client):
        return client.post("/api/whatsapp/openwa/webhook", content=body,
                           headers={"X-OpenWA-Signature": "sha256=" + signature})

    with _server(settings, crash) as (server, proc):
        with pytest.raises(httpx.TransportError):
            deliver(server)
        proc.join(5)
        assert proc.exitcode == CRASH_EXIT

    confirmation = select(events.c.seq, events.c.hash).where(events.c.job_id == job_id,
                                                             events.c.type == "karigar_confirmed")
    acknowledgement = select(messages.c.event_seq, messages.c.receipt_code).where(
        messages.c.job_id == job_id, messages.c.kind == "confirm_ack")
    with app_ctx.engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(pending_confirmations)) == int(crash == "before_commit")
        assert len(conn.execute(confirmation).all()) == len(conn.execute(acknowledgement).all()) == int(
            crash == "after_commit")

    with _server(settings) as (server, _):
        assert server.post("/api/auth/login", json={"shop_id": shop_id, "passcode": passcode}).is_success
        deadline = monotonic() + 8
        while monotonic() < deadline:
            job = server.get("/api/jobs/" + job_id).json()
            if job["status"] == "confirmed":
                break
            sleep(0.05)
        else:
            pytest.fail("startup did not recover the confirmation before redelivery")
        with ThreadPoolExecutor(max_workers=4) as pool:
            assert all(r.is_success for r in pool.map(deliver, [server] * 4))
        assert server.get("/api/jobs/" + job_id).json()["timeline"] == job["timeline"]

    with app_ctx.engine.connect() as conn:
        seq, event_hash = conn.execute(confirmation).one()
        assert tuple(conn.execute(acknowledgement).one()) == (seq, receipt_code(event_hash))
        assert conn.scalar(select(func.count()).select_from(pending_confirmations)) == 0
        assert conn.execute(select(messages.c.id).where(messages.c.direction == "in",
                            messages.c.provider_message_id == INCOMING_ID)).one()
    assert verify(app_ctx, shop_id)["ok"]


@pytest.mark.parametrize("intervening_change", ["correct_parchi", "erase_worker"])
def test_pending_confirmation_still_checks_the_worker_and_slip(owner, app_ctx, demo_job, ramesh, monkeypatch,
                                                              intervening_change):
    job_id = demo_job["id"]
    with app_ctx.engine.connect() as conn:
        phone = conn.scalar(select(karigars.c.phone).where(karigars.c.id == ramesh))
    with httpx.Client(transport=httpx.MockTransport(_gateway)) as gateway:
        app_ctx.whatsapp = OpenWA(app_ctx.settings, gateway)
        # Separate intake from execution, as happens across a restart.
        apply_command = inbound.complete_confirmation
        monkeypatch.setattr(inbound, "complete_confirmation", lambda ctx, mid: {"pending": mid})
        pending = inbound.handle_inbound(app_ctx, InboundMessage(phone, INCOMING_ID, "button", button_id=f"c:{job_id}"))
        if intervening_change == "correct_parchi":
            reason = {"target_seq": demo_job["state"]["version_seq"], "weight_g": "61.5", "reason": "scale reweighed"}
            assert owner.post(f"/api/jobs/{job_id}/corrections", json=reason).is_success
            expected = "stale_version"
        else:
            assert owner.delete(f"/api/karigars/{ramesh}/personal-data").is_success
            expected = "unknown_sender"
        assert apply_command(app_ctx, pending["pending"])["result"] == expected
        assert apply_command(app_ctx, pending["pending"])["result"] == "duplicate"
        assert owner.get(f"/api/jobs/{job_id}").json()["status"] == "issued"
