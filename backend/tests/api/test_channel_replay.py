"""Reopen the fixture database with fresh services. All provider traffic stays local."""

import hashlib
import hmac
import json
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.agent.calls import place_call
from app.context import build_context
from app.db import messages, write_begin
from app.helpline.ports import Verified
from app.helpline.service import make_outbound_session, make_session
from app.integrations.openwa import OpenWA
from app.integrations.whatsapp import InboundMessage, MetaWhatsApp, SendResult, StatusUpdate
from app.main import create_app
from app.services import directory, inbound, notify, pin
from app.services.store import unit_of_work
from tests.conftest import karigar_messages


@pytest.fixture
def reopen(settings):
    contexts = []

    def fresh():
        ctx = build_context(settings.model_copy(deep=True))
        contexts.append(ctx)
        return ctx

    yield fresh
    for ctx in contexts:
        ctx.engine.dispose()


@pytest.mark.parametrize("outgoing_first", [False, True])
def test_verified_telugu_keypad_choice_survives_restart(app_ctx, demo_job, ramesh, reopen, outgoing_first):
    app_ctx.settings.pin_pepper = "fixture-only-pepper-for-keypad-replay"
    pin.set_pin(app_ctx, ramesh, "7391", call_ref="fixture")
    with write_begin(app_ctx.engine) as conn:
        directory.set_call_consent(conn, app_ctx.clock, ramesh, True)
        phone = directory.get_karigar(conn, ramesh)["phone"]

    for first, outgoing in [(True, outgoing_first), (False, not outgoing_first)]:
        ctx = app_ctx if first else reopen()
        if outgoing:
            call = place_call(ctx, job_id=demo_job["id"], purpose="manual", enforce_hours=False)
            assert call["transport"] == "browser"
            session = make_outbound_session(ctx, call["call_id"], now=ctx.clock.local_now)
        else:
            session = make_session(ctx, from_phone=phone, call_ref="incoming", now=ctx.clock.local_now)
        prompts = session.on_start()
        if first:
            assert "lang_option" in [p.key for p in prompts]
            assert session.on_digit("3")[-1].key == "confirm_identity"
            assert not ctx.setting(f"lang_chosen:{ramesh}")
        else:
            assert [p.key for p in prompts] == ["lang_greet", "lang_hint", "confirm_identity"]
            assert prompts[0].lang == "te"
        assert session.lang == "te"
        assert session.on_digit("1")[-1].key == "enter_pin"
        for digit in "7391":
            assert not any(isinstance(event, Verified) for event in session.on_digit(digit))
        result = session.on_digit("#")
        if outgoing:
            assert isinstance(result[-1], Verified)
        else:
            assert result[-1].key == "menu"
        session.on_hangup()


def test_simulator_repeat_tap_preserves_confirmation(owner, anon, demo_job, ramesh_portal, reopen):
    path = f"/api/sim/whatsapp/{ramesh_portal}/send"
    button = {"button_id": f"c:{demo_job['id']}:{demo_job['state']['version_seq']}"}
    assert anon.post(path, json=button).json()["result"] == "confirmed"
    job_path = f"/api/jobs/{demo_job['id']}"
    confirmed = owner.get(job_path).json()
    ctx = reopen()
    with TestClient(create_app(ctx.settings, ctx=ctx)) as client:
        assert client.post(path, json=button).json()["result"] == "already_confirmed"
    assert owner.get(job_path).json()["timeline"] == confirmed["timeline"]
    assert owner.get("/api/ledger/verify").json()["ok"]


def test_simulator_confirmation_replays_without_a_second_chat_message(
    owner, anon, demo_job, ramesh_portal, reopen
):
    path = f"/api/sim/whatsapp/{ramesh_portal}"
    job_path = f"/api/jobs/{demo_job['id']}"
    button = {"button_id": f"c:{demo_job['id']}:{demo_job['state']['version_seq']}"}
    headers = {"Idempotency-Key": "sim-confirmation-fixture"}
    first = anon.post(f"{path}/send", json=button, headers=headers)
    assert first.status_code == 200
    assert first.json() == {"result": "confirmed"}
    confirmed = owner.get(job_path).json()["timeline"]
    thread = anon.get(path).json()["messages"]
    assert sum(m["direction"] == "in" and m.get("buttons", [{}])[0]["id"] == button["button_id"]
               for m in thread if m.get("buttons")) == 1
    ctx = reopen()
    with TestClient(create_app(ctx.settings, ctx=ctx)) as client:
        replay = client.post(f"{path}/send", json=button, headers=headers)
        assert replay.status_code == 200
        assert replay.headers["Idempotent-Replay"] == "true"
        assert replay.json() == first.json()
        assert client.get(path).json()["messages"] == thread
        conflict = client.post(f"{path}/send", json={**button, "button_title": "different"}, headers=headers)
        assert conflict.status_code == 409
    assert owner.get(job_path).json()["timeline"] == confirmed


@pytest.mark.parametrize("legacy", [False, True])
def test_signed_meta_webhook_replay_does_not_repeat_reply(app_ctx, ramesh, reopen, legacy):
    gateway = Mock()
    gateway.name = "meta"
    gateway.send.return_value = SendResult("accepted", "remote-id")
    app_ctx.settings.meta_wa_app_secret = "fixture-only"
    with app_ctx.engine.connect() as conn:
        phone = directory.get_karigar(conn, ramesh)["phone"]
    message = {"from": phone.lstrip("+"), "id": "wamid.fixture", "type": "text", "text": {"body": "తెలుగు"}}
    body = json.dumps({"entry": [{"changes": [{"value": {"messages": [message]}}]}]}).encode()
    signature = hmac.new(b"fixture-only", body, hashlib.sha256).hexdigest()
    path = "/api/whatsapp/webhook"
    before = {m["id"] for m in karigar_messages(app_ctx, ramesh)}
    for first in [True, False]:
        ctx = app_ctx if first else reopen()
        ctx.whatsapp = gateway
        with TestClient(create_app(ctx.settings, ctx=ctx)) as client:
            if first:
                assert client.post(path, content=body).status_code == 401
                assert {m["id"] for m in karigar_messages(ctx, ramesh)} == before
            result = client.post(path, content=body, headers={"X-Hub-Signature-256": f"sha256={signature}"})
            assert result.json() == {"ok": True}
        new = [m for m in karigar_messages(ctx, ramesh) if m["id"] not in before]
        directions = sorted(m["direction"] for m in new)
        assert directions == ["in", "out"]
        assert next(m for m in new if m["direction"] == "out")["language"] == "te"
        if first and legacy:
            # Simulate the random primary key used before Meta replay protection.
            with write_begin(ctx.engine) as conn:
                conn.execute(update(messages).where(messages.c.provider_message_id == message["id"])
                             .values(id="msg_legacy"))


@pytest.fixture(params=[MetaWhatsApp, OpenWA])
def timeout_gateway(request, settings):
    settings.meta_wa_template_name = "fixture_notice"
    settings.meta_wa_template_codes = {"hi": "hi"}
    transport = Mock(side_effect=httpx.ReadTimeout("fixture timeout"))
    with httpx.Client(transport=httpx.MockTransport(transport)) as http:
        yield request.param(settings, http), transport


def test_dispatch_does_not_resend_after_timeout(seeded, shop_id, ramesh, reopen, timeout_gateway):
    gateway, transport = timeout_gateway
    seeded.whatsapp = gateway
    with unit_of_work(seeded.engine) as uow:
        mid = notify.queue(uow, seeded, shop_id=shop_id, karigar_id=ramesh, to_role="karigar",
                           kind="reply", body="fixture")
    ctx = reopen()
    ctx.whatsapp = gateway
    status = select(messages.c.status, messages.c.provider_message_id).where(messages.c.id == mid)
    with ctx.engine.connect() as conn:
        assert conn.execute(status).one() == ("unknown", None)
    notify.dispatch(ctx, mid)
    if gateway.name == "meta":
        for state in ["delivered", "delivered", "sent"]:
            notify.apply_status(ctx, StatusUpdate("remote-fixture", state, mid))
        expected = ("delivered", "remote-fixture")
    else:
        # OpenWA receipts lack a callback reference. An unlinked receipt cannot resolve a timeout.
        notify.openwa_receipt(ctx, StatusUpdate("remote-fixture", "delivered"))
        expected = ("unknown", None)
    notify.dispatch(ctx, mid)
    transport.assert_called_once()
    with ctx.engine.connect() as conn:
        assert conn.execute(status).one() == expected


def test_meta_confirmation_recovery_is_scoped_to_gateway(owner, app_ctx, demo_job, ramesh, reopen, monkeypatch):
    with app_ctx.engine.connect() as conn:
        phone = directory.get_karigar(conn, ramesh)["phone"]
    job_id = demo_job["id"]
    path = f"/api/jobs/{job_id}"
    message = InboundMessage(phone, "same-id", "button", button_id=f"c:{job_id}")
    app_ctx.whatsapp = Mock()
    app_ctx.whatsapp.name = "meta"
    with monkeypatch.context() as patch:
        patch.setattr(inbound, "complete_confirmation", lambda ctx, mid: {"pending": mid})
        assert "pending" in inbound.handle_inbound(app_ctx, message)

    ctx = reopen()
    ctx.whatsapp = Mock()
    ctx.whatsapp.name = "openwa"
    ctx.whatsapp.send.return_value = SendResult("accepted", "fixture-receipt")
    notify.Outbox(ctx)._recover_confirmations()
    assert owner.get(path).json()["status"] == "issued"
    # Equal IDs from different providers must remain independent.
    text = InboundMessage(phone, "same-id", "text", text="తెలుగు")
    assert inbound.handle_inbound(ctx, text)["result"] == "language_changed"

    ctx.whatsapp.name = "meta"
    assert inbound.handle_inbound(ctx, message)["result"] == "duplicate"
    notify.Outbox(ctx)._recover_confirmations()
    confirmed = owner.get(path).json()
    assert confirmed["status"] == "confirmed"
    notify.Outbox(ctx)._recover_confirmations()
    assert inbound.handle_inbound(ctx, message)["result"] == "duplicate"
    assert owner.get(path).json()["timeline"] == confirmed["timeline"]
    assert owner.get("/api/ledger/verify").json()["ok"]
