"""The agent's call on the browser demo phone: language, name check and keypad PIN over the WebSocket, then the
call screen continues the very same call over HTTP (no audio stream, no Sarvam key)."""

import pytest
from starlette.websockets import WebSocketDisconnect

from app.agent import calls as agent_calls
from app.db import write_begin
from app.seed import DEMO_SHOP_ID
from app.services import directory, pin
from app.services.links import portal_token

PIN = "7391"
START = {"event": "start", "start": {"callId": "browser", "streamId": "b"}}


def dtmf(d):
    return {"event": "dtmf", "dtmf": {"digit": d}}


def frames_until(ws, event: str, key: str | None = None, limit: int = 60):
    """Read frames until one with this event (and caption key); return the captions seen and that frame."""
    seen = []
    for _ in range(limit):
        f = ws.receive_json()
        if f["event"] == "caption":
            seen.append(f["key"])
        if f["event"] == event and (key is None or f.get("key") == key):
            return seen, f
    raise AssertionError(f"never saw {event} {key or ''}; saw {seen}")


@pytest.fixture
def ringing(client, app_ctx, demo_job, ramesh):
    """The agent rings Ramesh's demo phone about the slide-6 job; he has a PIN."""
    app_ctx.settings.pin_pepper = "test-pepper-0123456789abcdef"
    code, _ = pin.issue_setup_code(app_ctx, DEMO_SHOP_ID, ramesh)
    assert pin.redeem_setup_code(app_ctx, ramesh, code, call_ref="t") == "ok"
    pin.set_pin(app_ctx, ramesh, PIN, call_ref="t")
    with write_begin(app_ctx.engine) as conn:
        directory.set_call_consent(conn, app_ctx.clock, ramesh, True)
    placed = agent_calls.place_call(app_ctx, job_id=demo_job["id"], purpose="due_tomorrow", enforce_hours=False)
    return client, placed["call_id"], placed["token"]


def test_answering_runs_language_name_and_pin_then_the_call_screen_takes_over(ringing, app_ctx):
    client, cid, token = ringing
    with client.websocket_connect(f"/api/telephony/browser/call/{cid}?token={token}") as ws:
        ws.send_json(START)
        seen, _ = frames_until(ws, "caption", "lang_option")
        assert "lang_greet" in seen  # the language menu comes first
        ws.send_json(dtmf("2"))  # Hindi
        frames_until(ws, "caption", "confirm_identity")  # then "am I speaking with Ramesh?"
        ws.send_json(dtmf("1"))
        seen, _ = frames_until(ws, "caption", "enter_pin")
        assert "62.4" not in str(seen)  # nothing about the job before the PIN
        for d in PIN + "#":
            ws.send_json(dtmf(d))
        _, ai = frames_until(ws, "ai")
    assert ai["call_id"] == cid and ai["token"] == token and ai["opening"]["lang"] == "hi"
    assert any("62.4" in line for line in ai["opening"]["lines"])  # only now the agent speaks the job
    call = agent_calls._load(app_ctx, cid)
    assert call["status"] == "in_progress" and call["state"]["verified"]  # the call stays open for the call screen
    turn = client.post(f"/api/calls/{cid}/say?token={token}", json={"text": "haan ji ho jayega"})
    assert turn.status_code == 200 and turn.json()["lines"]


def test_the_wrong_pin_never_reaches_the_job(ringing, app_ctx):
    client, cid, token = ringing
    with client.websocket_connect(f"/api/telephony/browser/call/{cid}?token={token}") as ws:
        ws.send_json(START)
        frames_until(ws, "caption", "lang_option")
        ws.send_json(dtmf("2"))
        frames_until(ws, "caption", "confirm_identity")
        ws.send_json(dtmf("1"))
        frames_until(ws, "caption", "enter_pin")
        for d in "0000#":
            ws.send_json(dtmf(d))
        seen, _ = frames_until(ws, "caption", "enter_pin")
    assert any(k.startswith("wrong_pin") for k in seen)
    turn = client.post(f"/api/calls/{cid}/say?token={token}", json={"text": "yes"})
    assert turn.status_code == 409 and "PIN" in turn.json()["error"]["message"]
    audio = client.post(f"/api/calls/{cid}/say-audio", params={"token": token},
                        files={"audio": ("note.ogg", b"OggSsynthetic", "audio/ogg")})
    assert audio.status_code == 409 and audio.json()["error"]["code"] == "pin_required"


def test_a_wrong_call_token_or_a_missing_pepper_is_refused(ringing, app_ctx):
    client, cid, token = ringing
    with pytest.raises(WebSocketDisconnect) as e, client.websocket_connect(
            f"/api/telephony/browser/call/{cid}?token=nope") as ws:
        ws.receive_json()
    assert e.value.code == 4403
    app_ctx.settings.pin_pepper = None
    with pytest.raises(WebSocketDisconnect) as e, client.websocket_connect(
            f"/api/telephony/browser/call/{cid}?token={token}") as ws:
        ws.receive_json()
    assert e.value.code == 4503


def test_key_9_on_the_keypad_helpline_hands_the_assistant_to_the_call_screen(client, app_ctx, ramesh):
    app_ctx.settings.pin_pepper = "test-pepper-0123456789abcdef"
    code, _ = pin.issue_setup_code(app_ctx, DEMO_SHOP_ID, ramesh)
    assert pin.redeem_setup_code(app_ctx, ramesh, code, call_ref="t") == "ok"
    pin.set_pin(app_ctx, ramesh, PIN, call_ref="t")
    with client.websocket_connect(f"/api/telephony/browser/helpline?token={portal_token(app_ctx.settings, ramesh)}") \
            as ws:
        ws.send_json(START)
        ws.send_json(dtmf("2"))
        ws.send_json(dtmf("1"))
        frames_until(ws, "caption", "enter_pin")
        for d in PIN + "#":
            ws.send_json(dtmf(d))
        frames_until(ws, "caption", "menu")
        ws.send_json(dtmf("9"))
        _, ai = frames_until(ws, "ai")
    assert ai["purpose"] == "inbound" and ai["opening"]["lines"]
    turn = client.post(f"/api/calls/{ai['call_id']}/say?token={ai['token']}", json={"text": "mera kitna baaki hai"})
    assert turn.status_code == 200 and turn.json()["lines"]
