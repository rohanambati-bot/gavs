from threading import Event
from time import monotonic, sleep

from fastapi.testclient import TestClient
from plivo.utils.signature_v3 import construct_post_url, get_signature_v3
from sqlalchemy import select

from app.db import messages
from app.integrations.whatsapp import MetaWhatsApp, OutboundMessage, SendResult, StatusUpdate
from app.main import create_app
from app.services import notify
from app.telephony.plivo import PlivoProvider, stream_sig, take_inbound_ticket


def test_meta_claim_returns_while_provider_is_slow_and_callbacks_do_not_go_backwards(app_ctx, passcode, shop_id, ramesh):
    started, release = Event(), Event()

    class Meta:
        name = "meta"

        def send(self, msg, *, window_open):
            started.set()
            if not release.wait(3):
                raise RuntimeError("request blocked on the provider")
            notify.apply_status(app_ctx, StatusUpdate("remote-id", "read", msg.callback_ref))
            return SendResult("accepted", "remote-id")

    app_ctx.whatsapp = Meta()
    try:
        with TestClient(create_app(app_ctx.settings, ctx=app_ctx)) as client:
            assert client.post("/api/auth/login", json={"shop_id": shop_id, "passcode": passcode}).is_success
            response = client.post("/api/jobs", json={
                "karigar_id": ramesh, "item": "chain", "karat": 22, "weight_g": "12",
                "wastage_pct": "5", "due_date": app_ctx.clock.today().isoformat(),
            })
            assert response.status_code == 201, response.text
            assert started.wait(2)
            job = response.json()
            assert job["messages"][0]["status"] in ("queued", "sending")
            release.set()
            end = monotonic() + 2
            while monotonic() < end:
                result = client.get(f"/api/jobs/{job['id']}").json()["messages"][0]
                if result["status"] == "read":
                    break
                sleep(0.02)
            notify.apply_status(app_ctx, StatusUpdate("remote-id", "delivered"))
            notify.apply_status(app_ctx, StatusUpdate("remote-id", "failed", error="test"))
            with app_ctx.engine.connect() as conn:
                row = conn.execute(select(messages.c.status, messages.c.error).where(messages.c.id == result["id"])).one()
            assert row == ("read", None)
    finally:
        release.set()


def test_template_respects_worker_language_and_keeps_notice(settings):
    settings.meta_wa_template_name = "shop_update"
    settings.meta_wa_template_codes = {"kn": "kn"}
    provider = MetaWhatsApp(settings)
    message = OutboundMessage("+919876543210", "ಕೆಲಸ #5\nಚಿನ್ನ 12 ಗ್ರಾಂ", language="kn", callback_ref="msg_test")
    payload = provider.build_payload(message, window_open=False)
    assert payload["template"]["language"]["code"] == "kn"
    assert payload["template"]["components"][0]["parameters"][0]["text"] == "ಕೆಲಸ #5 ಚಿನ್ನ 12 ಗ್ರಾಂ"
    assert payload["biz_opaque_callback_data"] == "msg_test"
    message.language = "te"
    assert provider.build_payload(message, window_open=False) is None


def test_signed_inbound_creates_a_single_use_carrier_connection(client, app_ctx):
    settings = app_ctx.settings
    settings.telephony_provider = "plivo"
    settings.plivo_auth_token = "fixture-key"
    settings.plivo_number = "+919876543210"
    settings.pin_pepper = "fixture-pin-pepper-at-least-32-bytes"
    settings.sarvam_api_key = "fixture-speech-key"
    path = "/api/telephony/plivo/inbound"
    call_ref = "fixture-inbound-call"
    body = {"From": "919988776655", "To": "919876543210", "CallUUID": call_ref}
    nonce = "fixture-nonce"
    signed = construct_post_url(settings.public_api_url + path, body).decode()
    signature = get_signature_v3(settings.plivo_auth_token, signed, nonce).decode()
    assert client.post(path, data=body).status_code == 403
    headers = {"X-Plivo-Signature-V3": signature, "X-Plivo-Signature-V3-Nonce": nonce}
    response = client.post(path, data=body, headers=headers)
    assert response.status_code == 200 and "inbound-stream" in response.text
    ticket = stream_sig(app_ctx, f"inbound:{call_ref}")
    assert take_inbound_ticket(app_ctx, call_ref, "bad") is None
    assert take_inbound_ticket(app_ctx, call_ref, ticket) == "+919988776655"
    assert client.post(path, data=body, headers=headers).status_code == 200
    assert take_inbound_ticket(app_ctx, call_ref, ticket) is None
    provider = PlivoProvider()
    frame = provider.parse_frame('{"event":"dtmf","streamId":"sample","dtmf":{"digit":"7"}}')
    assert frame.kind == "dtmf" and frame.digit == "7"


def test_whatsapp_language_choice_changes_the_next_receipt(owner, anon, app_ctx, demo_job, ramesh_portal):
    reply = anon.post(f"/api/sim/whatsapp/{ramesh_portal}/send", json={"text": "ಕನ್ನಡ"})
    assert reply.json() == {"result": "language_changed", "language": "kn"}
    path = f"/api/sim/whatsapp/{ramesh_portal}"
    assert anon.get(path).json()["language_chosen"]
    assert anon.post(f"{path}/send", json={"text": "ಕೆಲಸ"}).json()["result"] == "jobs"
    top_up = owner.post(f"/api/jobs/{demo_job['id']}/top-up", json={"weight_g": "2.00"})
    assert top_up.status_code == 200, top_up.text
    latest = next(m for m in reversed(anon.get(path).json()["messages"]) if m["kind"] == "parchi_top_up")
    assert "ಇನ್ನಷ್ಟು ಚಿನ್ನ" in latest["body"] and "ರಸೀದಿ ಕೋಡ್" in latest["body"]


def test_pin_keypad_settles_and_confirms_payment_without_a_web_link(owner, anon, demo_job, app_ctx, ramesh):
    from app.helpline import service
    from app.services import directory, pin
    from tests.api.test_pilot_workflows import proposal

    app_ctx.settings.pin_pepper = "fixture-keypad-pepper-for-this-test"
    with app_ctx.engine.connect() as conn:
        worker_phone = directory.get_karigar(conn, ramesh)["phone"]
    pin.set_pin(app_ctx, ramesh, "2468", call_ref="fixture_setup")
    proposal(owner, anon, demo_job)
    session = service.make_session(app_ctx, from_phone=worker_phone, call_ref="keypad_fixture",
                                   now=app_ctx.clock.local_now)
    assert session.on_start()[0].lang == "hi"

    def enter(digits):
        outs = []
        for digit in digits:
            outs = session.on_digit(digit)
        return outs

    assert enter("1")[0].key == "confirm_identity"
    assert not app_ctx.setting(f"lang_chosen:{ramesh}")
    enter("12468#")
    assert app_ctx.setting(f"lang_chosen:{ramesh}")
    assert enter(f"5{demo_job['job_no']}#")[0].key == "readback_settlement"
    assert enter("1")[0].key == "done_settlement"
    item = f"/api/jobs/{demo_job['id']}"
    result = owner.post(f"{item}/payments", json={"amount_rupees": "250.94", "method": "upi",
                                                 "date": app_ctx.clock.today().isoformat()})
    assert result.status_code == 200
    spoken = enter(f"7{demo_job['job_no']}#")[0]
    assert spoken.key == "readback_payment" and spoken.vars["owed_paise"] == 25094
    assert enter("1")[0].key == "done_payment"
    timeline = owner.get(item).json()["timeline"]
    assert any(e["type"] == "payment_confirmed" and e["channel"] == "keypad" for e in timeline)
    assert enter("84")[0].key == "menu"
    assert session.lang == "kn"
