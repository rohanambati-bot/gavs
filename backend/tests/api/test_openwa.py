import hashlib
import hmac
import json
from time import perf_counter

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.db import karigars, messages, write_begin
from app.integrations.openwa import OpenWA
from app.integrations.whatsapp import OutboundMessage
from app.main import create_app
from app.services import notify
from app.services.store import unit_of_work

SESSION = "0aa15c15-4069-4a2a-8546-ac9d2092b42a"
SECRET = "test-only-webhook-secret-0000000000"


def test_openwa_send_maps_notice_to_text_and_preserves_idempotency(settings):
    settings.openwa_session_id = SESSION
    settings.openwa_api_key = "test-key"

    def send(request):
        assert request.url.path == f"/api/sessions/{SESSION}/messages/send-text"
        assert request.headers["X-API-Key"] == "test-key"
        assert request.headers["Idempotency-Key"] == "msg_test"
        assert json.loads(request.content) == {
            "chatId": "919876543210@c.us", "text": "Job no. 5\n\nConfirm → reply c:job_123456789abc:3",
            "linkPreview": False,
        }
        return httpx.Response(201, json={"messageId": "test-remote-id"})

    with httpx.Client(transport=httpx.MockTransport(send)) as client:
        gateway = OpenWA(settings, client)
        result = gateway.send(OutboundMessage("+919876543210", "Job no. 5",
                              [("c:job_123456789abc:3", "Confirm")], callback_ref="msg_test"), window_open=False)
    assert result.status == "accepted" and result.provider_message_id == "test-remote-id"


def test_openwa_webhook_deduplicates_messages_and_applies_receipts(app_ctx, ramesh, shop_id):
    app_ctx.settings.openwa_session_id = SESSION
    app_ctx.settings.openwa_webhook_secret = SECRET
    app_ctx.settings.openwa_api_key = "test-key"
    with app_ctx.engine.connect() as conn:
        phone = conn.scalar(select(karigars.c.phone).where(karigars.c.id == ramesh))

    received_sends = {}

    def send(request):
        if request.method == "GET":
            assert request.url.path.endswith("/contacts/123456789@lid/phone")
            return httpx.Response(200, json={"phone": phone.lstrip("+")})
        key = request.headers["Idempotency-Key"]
        provider_id = received_sends.setdefault(key, f"test-remote-{len(received_sends)}")
        return httpx.Response(201, json={"messageId": provider_id})

    with httpx.Client(transport=httpx.MockTransport(send)) as http:
        app_ctx.whatsapp = OpenWA(app_ctx.settings, http)
        with unit_of_work(app_ctx.engine) as uow:
            outgoing = notify.queue(uow, app_ctx, shop_id=shop_id, to_role="karigar", karigar_id=ramesh,
                                    kind="test", body="Test notice")
        provider_id = received_sends[outgoing]

        with TestClient(create_app(app_ctx.settings, ctx=app_ctx)) as client:
            def post(event, data, *, session_id=SESSION, signing_key=SECRET):
                body = json.dumps({"sessionId": session_id, "event": event, "data": data}).encode()
                signature = hmac.new(signing_key.encode(), body, hashlib.sha256).hexdigest()
                return client.post("/api/whatsapp/openwa/webhook", content=body,
                                   headers={"X-OpenWA-Signature": f"sha256={signature}"})

            incoming = {"id": "inbound-event", "type": "text", "from": "123456789@lid",
                        "kind": "individual", "body": "ಕನ್ನಡ"}
            assert post("message.received", incoming, signing_key="wrong").status_code == 401
            assert post("message.received", incoming, session_id="other").status_code == 403
            assert post("message.received", dict(incoming, isGroup=True)).status_code == 200
            assert post("message.received", incoming).status_code == 200
            assert post("message.received", incoming).status_code == 200
            with write_begin(app_ctx.engine) as conn:
                conn.execute(update(messages).where(messages.c.id == outgoing).values(
                    status="sending", provider_message_id=None,
                ))
            assert post("message.ack", {"messageId": provider_id, "status": "read"}).status_code == 503
            with write_begin(app_ctx.engine) as conn:
                conn.execute(update(messages).where(messages.c.id == outgoing).values(
                    status="accepted", provider_message_id=provider_id,
                ))
            for status in ("read", "delivered"):
                assert post("message.ack", {"messageId": provider_id, "status": status}).status_code == 200
            with app_ctx.engine.connect() as conn:
                assert conn.scalar(select(messages.c.status).where(messages.c.id == outgoing)) == "read"
                assert len(conn.execute(select(messages.c.id).where(
                    messages.c.provider_message_id == "inbound-event",
                )).all()) == 1
                assert conn.scalar(select(karigars.c.language).where(karigars.c.id == ramesh)) == "kn"


def test_openwa_confirmation_updates_owner_job_once(app_ctx, passcode, ramesh, shop_id, record_property):
    app_ctx.settings.openwa_session_id = SESSION
    app_ctx.settings.openwa_webhook_secret = SECRET
    app_ctx.settings.openwa_api_key = "test-key"
    with app_ctx.engine.connect() as conn:
        phone = conn.scalar(select(karigars.c.phone).where(karigars.c.id == ramesh))

    def send(request):
        return httpx.Response(201, json={"messageId": request.headers["Idempotency-Key"]})

    with httpx.Client(transport=httpx.MockTransport(send)) as http:
        app_ctx.whatsapp = OpenWA(app_ctx.settings, http)
        with TestClient(create_app(app_ctx.settings, ctx=app_ctx)) as client:
            assert client.post("/api/auth/login", json={"shop_id": shop_id, "passcode": passcode}).is_success
            issued = client.post("/api/jobs", json={
                "karigar_id": ramesh, "item": "chain", "karat": 22, "weight_g": "1",
                "wastage_pct": "5", "due_date": app_ctx.clock.today().isoformat(),
            })
            assert issued.status_code == 201
            job = issued.json()
            with app_ctx.engine.connect() as conn:
                buttons = conn.scalar(select(messages.c.buttons).where(messages.c.id == job["messages"][0]["id"]))
            action = buttons[0]["id"]
            job_path = f"/api/jobs/{job['id']}"

            def reply(*, from_me):
                body = json.dumps({"sessionId": SESSION, "event": "message.received", "data": {
                    "id": "test-confirmation", "from": f"{phone.lstrip('+')}@c.us", "type": "text",
                    "kind": "individual", "fromMe": from_me, "body": f"reply {action}",
                }}).encode()
                signature = hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
                return client.post("/api/whatsapp/openwa/webhook", content=body,
                                   headers={"X-OpenWA-Signature": f"sha256={signature}"})

            assert reply(from_me=True).is_success
            assert client.get(job_path).json()["status"] == "issued"
            started = perf_counter()
            assert reply(from_me=False).is_success
            confirmed = client.get(job_path).json()
            record_property("webhook_to_owner_read_ms", round((perf_counter() - started) * 1000, 1))
            assert confirmed["status"] == "confirmed"
            assert reply(from_me=False).is_success
            assert client.get(job_path).json()["timeline"] == confirmed["timeline"]
