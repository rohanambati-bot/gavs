"""The browser keypad helpline: the real Bridge and HelplineSession over /api/telephony/browser/helpline."""

import pytest
from starlette.websockets import WebSocketDisconnect

from app.seed import DEMO_SHOP_ID, SALIM
from app.services import pin
from app.services.links import portal_token

PIN = "7391"
START = {"event": "start", "start": {"callId": "browser", "streamId": "b"}}


def dtmf(d):
    return {"event": "dtmf", "dtmf": {"digit": d}}


def captions(ws, until: str, limit: int = 40):
    """Read frames until the caption for `until`; return the caption keys seen."""
    seen = []
    for _ in range(limit):
        f = ws.receive_json()
        if f["event"] == "caption":
            seen.append(f["key"])
            if f["key"] == until:
                return seen
    raise AssertionError(f"never saw {until}; saw {seen}")


@pytest.fixture
def phone(client, app_ctx, ramesh):
    app_ctx.settings.pin_pepper = "test-pepper-0123456789abcdef"
    code, _ = pin.issue_setup_code(app_ctx, DEMO_SHOP_ID, ramesh)
    assert pin.redeem_setup_code(app_ctx, ramesh, code, call_ref="t") == "ok"
    pin.set_pin(app_ctx, ramesh, PIN, call_ref="t")
    return client, portal_token(app_ctx.settings, ramesh)


def test_walk_wrong_pin_then_right_pin_then_menu_keys(phone):
    client, token = phone
    with client.websocket_connect(f"/api/telephony/browser/helpline?token={token}") as ws:
        ws.send_json(START)
        ws.send_json(dtmf("2"))  # language: Hindi
        ws.send_json(dtmf("1"))  # yes, that is me
        assert captions(ws, "enter_pin")
        for d in "2468#":
            ws.send_json(dtmf(d))
        assert captions(ws, "wrong_pin_2")[-1] == "wrong_pin_2"
        for d in "7391#":
            ws.send_json(dtmf(d))
        assert "menu" in captions(ws, "menu")
        ws.send_json(dtmf("1"))
        assert captions(ws, "menu")  # job list read out, then the menu again after a key press elsewhere
        ws.send_json(dtmf("0"))
        assert captions(ws, "menu")


def test_caption_says_when_there_is_no_audio_so_the_page_speaks_it(phone):
    client, token = phone
    with client.websocket_connect(f"/api/telephony/browser/helpline?token={token}") as ws:
        ws.send_json(START)
        f = ws.receive_json()
    assert f["event"] == "caption" and f["audio"] is False and f["text"]  # no Sarvam key in tests


def test_a_bad_token_is_refused(client):
    with pytest.raises(WebSocketDisconnect) as e, client.websocket_connect(
            "/api/telephony/browser/helpline?token=nope") as ws:
        ws.receive_json()
    assert e.value.code == 4403


def test_the_helpline_is_off_without_a_pepper(client, app_ctx, ramesh):
    app_ctx.settings.pin_pepper = None
    with pytest.raises(WebSocketDisconnect) as e, client.websocket_connect(
            f"/api/telephony/browser/helpline?token={portal_token(app_ctx.settings, ramesh)}") as ws:
        ws.receive_json()
    assert e.value.code == 4503


def test_call_as_another_karigar_is_demo_only_and_stays_in_the_shop(client, app_ctx, ramesh):
    app_ctx.settings.pin_pepper = "test-pepper-0123456789abcdef"
    token = portal_token(app_ctx.settings, ramesh)
    callers = client.get(f"/api/k/{token}/helpline/callers").json()
    assert callers["demo"] and SALIM in {c["id"] for c in callers["callers"]} and "phone" not in str(callers)
    with client.websocket_connect(f"/api/telephony/browser/helpline?token={token}&as={SALIM}") as ws:
        ws.send_json(START)
        ws.send_json(dtmf("2"))
        ws.send_json(dtmf("1"))
        assert captions(ws, "setup_code")  # Salim has no PIN yet: his own first-time flow, not Ramesh's
    with pytest.raises(WebSocketDisconnect) as e, client.websocket_connect(
            f"/api/telephony/browser/helpline?token={token}&as=kar_other") as ws:
        ws.receive_json()
    assert e.value.code == 4403
    app_ctx.settings.demo_mode = False
    assert client.get(f"/api/k/{token}/helpline/callers").json()["callers"] == []
    with pytest.raises(WebSocketDisconnect) as e, client.websocket_connect(
            f"/api/telephony/browser/helpline?token={token}&as={SALIM}") as ws:
        ws.receive_json()
    assert e.value.code == 4403


def test_other_providers_do_not_expose_the_browser_line(client, app_ctx, ramesh):
    app_ctx.settings.telephony_provider = "plivo"
    with pytest.raises(WebSocketDisconnect) as e, client.websocket_connect(
            f"/api/telephony/browser/helpline?token={portal_token(app_ctx.settings, ramesh)}") as ws:
        ws.receive_json()
    assert e.value.code == 4403
