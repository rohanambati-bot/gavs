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


def test_telugu_selected_on_an_incoming_call_is_recalled_for_an_outgoing_call(phone, app_ctx, demo_job, ramesh):
    from app.agent.calls import place_call
    from app.db import write_begin
    from app.helpline.ports import Verified
    from app.helpline.service import make_outbound_session
    from app.services.directory import set_call_consent

    client, token = phone
    with client.websocket_connect(f"/api/telephony/browser/helpline?token={token}") as ws:
        ws.send_json(START)
        assert "lang_option" in captions(ws, "lang_option")
        for digit in "31" + PIN + "#":
            ws.send_json(dtmf(digit))
        assert captions(ws, "menu")[-1] == "menu"

    with write_begin(app_ctx.engine) as connection:
        set_call_consent(connection, app_ctx.clock, ramesh, True)
    call = place_call(app_ctx, job_id=demo_job["id"], purpose="manual", enforce_hours=False)
    assert call["transport"] == "browser"
    outgoing = make_outbound_session(app_ctx, call["call_id"], now=app_ctx.clock.now)
    prompts = outgoing.on_start()
    assert outgoing.lang == "te"
    assert [prompt.key for prompt in prompts] == ["lang_greet", "lang_hint", "confirm_identity"]
    assert outgoing.on_digit("1")[-1].key == "enter_pin"
    for digit in PIN:
        assert not any(isinstance(event, Verified) for event in outgoing.on_digit(digit))
    assert any(isinstance(event, Verified) for event in outgoing.on_digit("#"))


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


def caption(ws, key):
    for _ in range(50):
        frame = ws.receive_json()
        if frame["event"] == "caption" and frame["key"] == key:
            return frame["text"]
    raise AssertionError(f"never heard {key}")


def keypad(ws, digits):
    for digit in digits:
        ws.send_json(dtmf(digit))


@pytest.mark.parametrize("language_key", ["1", "2", "3", "4"])
def test_keypad_terms_topup_reject_then_approve_requires_pin_and_explicit_decision(
        phone, owner, app_ctx, demo_job, ramesh, language_key):
    from app.services import jobs

    client, token = phone
    jid, job_no = demo_job["id"], demo_job["job_no"]
    jobs.karigar_confirm(app_ctx, job_id=jid, version_seq=None, channel="test_setup", karigar_id=ramesh)
    old_held = owner.get(f"/api/jobs/{jid}").json()["gold_held_mg"]

    def propose():
        result = owner.post(f"/api/jobs/{jid}/top-up", json={"weight_g": "2"})
        assert result.is_success
        return result.json()["state"]["term_changes"][-1]["seq"]

    seq = propose()
    with client.websocket_connect(f"/api/telephony/browser/helpline?token={token}") as ws:
        ws.send_json(START)
        keypad(ws, language_key + "1")
        caption(ws, "enter_pin")
        # Menu digits before a valid PIN are treated as a wrong PIN, with no agreement change.
        keypad(ws, "5#")
        caption(ws, "wrong_pin_2")
        assert owner.get(f"/api/jobs/{jid}").json()["gold_held_mg"] == old_held
        keypad(ws, PIN + "#")
        caption(ws, "menu")
        keypad(ws, f"5{job_no}#")
        text = caption(ws, "readback_terms")
        assert "62.400" in text and "64.400" in text and "2.000" in text
        assert owner.get(f"/api/jobs/{jid}").json()["gold_held_mg"] == old_held
        keypad(ws, "3")
        caption(ws, "review_saved")
        rejected = owner.get(f"/api/jobs/{jid}").json()
        assert rejected["gold_held_mg"] == old_held
        assert rejected["state"]["term_changes"][-1]["status"] == "rejected"
        assert propose() != seq
        caption(ws, "menu")
        keypad(ws, f"5{job_no}#")
        caption(ws, "readback_terms")
        assert owner.get(f"/api/jobs/{jid}").json()["gold_held_mg"] == old_held
        keypad(ws, "1")
        caption(ws, "done_terms")
    assert owner.get(f"/api/jobs/{jid}").json()["gold_held_mg"] == old_held + 2000
    assert owner.get("/api/ledger/verify").json()["ok"]


def test_keypad_cannot_approve_a_replaced_terms_proposal_without_fresh_readback(phone, owner, app_ctx, demo_job, ramesh):
    from app.services import jobs

    client, token = phone
    jid, job_no = demo_job["id"], demo_job["job_no"]
    jobs.karigar_confirm(app_ctx, job_id=jid, version_seq=None, channel="test_setup", karigar_id=ramesh)
    pending = owner.post(f"/api/jobs/{jid}/top-up", json={"weight_g": "2"}).json()
    seq = pending["state"]["term_changes"][-1]["seq"]
    with client.websocket_connect(f"/api/telephony/browser/helpline?token={token}") as ws:
        ws.send_json(START)
        keypad(ws, "11" + PIN + "#")
        caption(ws, "menu")
        keypad(ws, f"5{job_no}#")
        caption(ws, "readback_terms")
        assert owner.post(f"/api/jobs/{jid}/term-change", json={"proposal_seq": seq, "approve": False}).is_success
        assert owner.post(f"/api/jobs/{jid}/top-up", json={"weight_g": "3"}).is_success
        keypad(ws, "1")
        caption(ws, "changed")
        assert "65.400" in caption(ws, "readback_terms")
        assert owner.get(f"/api/jobs/{jid}").json()["issued_mg"] == 62400
        keypad(ws, "1")
        caption(ws, "done_terms")
    assert owner.get(f"/api/jobs/{jid}").json()["issued_mg"] == 65400
