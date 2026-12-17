"""Exercise carrier routes against a disposable workspace and an HTTP mock, never the provider."""

import base64
import hmac
import json
import re
import secrets
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
import pytest
from starlette.websockets import WebSocketDisconnect

from app.helpline import service
from app.helpline.carrier_gate import CarrierGate
from app.telephony import vobiz_state as store
from app.telephony.vobiz import PREFIX, VobizProvider, digest, normalize_indian_mobile

CALLER = "+919000000011"
OTHER = "+919000000012"
LINE = "+919000000013"
REF = "carrier-reference-001"
CARD = "/api/demo/phone-line"


@pytest.fixture
def carrier(app_ctx, monkeypatch):
    s = app_ctx.settings
    s.pin_pepper = secrets.token_urlsafe(32)
    s.vobiz_live_enabled = True
    s.vobiz_auth_id = secrets.token_hex(10)
    s.vobiz_auth_token = secrets.token_urlsafe(32)
    s.vobiz_webhook_token = secrets.token_urlsafe(32)
    s.vobiz_number = LINE
    mock = {"available": 50, "outbound": [], "timeout": False, "hangups": []}

    def request(req):
        if req.method == "GET" and req.url.path.endswith("/balance/INR"):
            assert req.headers["x-auth-token"] == s.vobiz_auth_token
            if mock["available"] is None:
                raise httpx.ReadTimeout("fixture", request=req)
            return httpx.Response(200, json={"available_balance": mock["available"], "currency": "INR", "status": "active"})
        if req.method == "POST" and req.url.path.endswith("/Call/"):
            mock["outbound"].append(json.loads(req.content))
            if mock["timeout"]:
                raise httpx.ReadTimeout("fixture", request=req)
            return httpx.Response(201, json={"request_uuid": "carrier-request-001"})
        if req.method == "DELETE":
            mock["hangups"].append(req.url.path)
            return httpx.Response(204)
        raise AssertionError("Unexpected carrier API route")

    with httpx.Client(transport=httpx.MockTransport(request)) as http:
        app_ctx.vobiz = VobizProvider(http)
        app_ctx.carrier_ctx = app_ctx
        monkeypatch.setattr(service, "prompt_audio", lambda ctx, key, variables, lang: key.encode())
        yield mock


def practice(browser):
    response = browser.post("/api/demo/jury/enter", json={"language": "en"})
    assert response.status_code == 201
    return response.json()


def submission(browser, phone=CALLER, **extra):
    payload = {"phone": phone, "language": "te", "consent": True, "attempt": str(uuid4()), **extra}
    return browser.post(CARD, json=payload)


def call_id(mock):
    return parse_qs(urlsplit(mock["outbound"][-1]["answer_url"]).query)["call_id"][0]


def webhook(browser, ctx, event, *, ref=REF, caller=CALLER, callee=LINE, callback=None, nonce=None,
            token=True, signature=True, form_signature=True, binding=True):
    path = PREFIX + "/" + event
    nonce = nonce or secrets.token_hex(12)
    expected_url = ctx.settings.public_api_url.rstrip("/") + path
    proof = base64.b64encode(hmac.digest(ctx.settings.vobiz_auth_token.encode(), f"{expected_url}.{nonce}".encode(),
                                         "sha256")).decode()
    query = {"k": ctx.settings.vobiz_webhook_token} if token else {}
    if callback:
        query["call_id"] = callback
        if binding:
            query["sig"] = digest(ctx, "callback", callback)
    form = {"CallUUID": ref, "From": caller, "To": callee}
    fields = "&".join(f"{key}={form[key]}" for key in sorted(form))
    headers = {"x-vobiz-signature-v3-nonce": nonce}
    if signature:
        headers["x-vobiz-signature-v3"] = proof
    if form_signature:
        headers["x-vobiz-signature"] = base64.b64encode(hmac.digest(
            ctx.settings.vobiz_auth_token.encode(), (expected_url + fields).encode(), "sha1",
        )).decode()
    return browser.post(path, params=query, headers=headers, data=form)


def stream_path(response):
    match = re.search(r"<Stream[^>]*>([^<]+)</Stream>", response.text)
    assert match is not None
    url = urlsplit(match[1])
    return url.path + "?" + url.query


def send_start(socket, ref=REF):
    socket.send_json({"event": "start", "start": {"callId": ref, "streamId": "mock-stream", "mediaFormat": {
        "sampleRate": 8000, "encoding": "audio/x-mulaw",
    }}})


KEYS = {"en": "1", "hi": "2", "te": "3", "kn": "4"}


def pick(gate, lang="en"):
    """Answer the language menu with its key; the PIN prompt follows."""
    gate.prompt_done()
    gate.on_digit(KEYS[lang])
    gate.prompt_done()


def heard(socket):
    while True:
        frame = socket.receive_json()
        if frame["event"] == "playAudio":
            return base64.b64decode(frame["media"]["payload"]).decode()


@pytest.mark.parametrize("raw", [
    "9876543210", "09876543210", "919876543210", "+919876543210", "+91 98765 43210",
    "+91 98765-43210", "98765-43210", "(+91) 98765 43210", "(98765).43210", "[98765] 43210",
])
def test_normalizes_common_indian_mobile_formats(raw):
    assert normalize_indian_mobile(raw) == "+919876543210"


@pytest.mark.parametrize("raw", ["987654321", "5876543210", "98ABC43210", "+91 11 2345 6789", "++919876543210"])
def test_rejects_invalid_mobile_formats(raw):
    with pytest.raises(ValueError):
        normalize_indian_mobile(raw)


def test_outbound_requires_an_isolated_session_valid_number_and_explicit_consent(client, anon, carrier):
    ordinary = submission(client)
    assert ordinary.status_code in (401, 403)
    assert submission(anon).status_code == 401
    practice(client)
    assert submission(client, consent=False).json()["error"]["code"] == "consent_required"
    assert submission(client, phone="+91 11 2345 6789").json()["error"]["code"] == "bad_number"
    assert carrier["outbound"] == []


def test_outbound_dial_is_normalized_signed_and_idempotent(client, app_ctx, carrier):
    practice(client)
    attempt = str(uuid4())
    for phone in ("(+91) 90000-00011", "09000000011"):
        assert submission(client, phone, attempt=attempt).json() == {"status": "ringing"}
    assert submission(client, OTHER, attempt=attempt).json()["error"]["code"] == "request_conflict"
    assert len(carrier["outbound"]) == 1
    placed, = carrier["outbound"]
    assert placed["to"] == CALLER and placed["time_limit"] == 180
    for name in ("answer", "hangup"):
        url = urlsplit(placed[name + "_url"])
        assert url.path == f"{PREFIX}/{name}"
        assert parse_qs(url.query)["k"] == [app_ctx.settings.vobiz_webhook_token]
        assert placed[name + "_method"] == "POST"
    assert CALLER not in repr(store.read(app_ctx))


@pytest.mark.parametrize(("available", "reason"), [(9, "low_balance"), (None, "balance_unavailable")])
def test_outbound_balance_gate_fails_closed(client, carrier, available, reason):
    carrier["available"] = available
    practice(client)
    assert client.get(CARD).json()["reason"] == reason
    assert submission(client).json()["error"]["code"] == reason
    assert carrier["outbound"] == []


def test_caps_apply_across_workspaces_and_equivalent_numbers(client, anon, app_ctx, carrier):
    practice(client)
    practice(anon)
    assert submission(client).status_code == 200
    assert submission(anon, "(+91) 90000.00011").json()["error"]["code"] == "number_cap"
    app_ctx.settings.vobiz_calls_per_day = 1
    assert anon.get(CARD).json()["reason"] == "daily_cap"
    assert submission(anon, OTHER).json()["error"]["code"] == "daily_cap"
    assert len(carrier["outbound"]) == 1


def test_call_submissions_are_limited_by_workspace_and_source_ip(client, carrier):
    practice(client)
    for _ in range(3):
        assert submission(client, consent=False).status_code == 400
    assert submission(client).status_code == 429
    practice(client)
    assert submission(client, consent=False).status_code == 400
    assert submission(client).status_code == 429
    assert carrier["outbound"] == []


def test_dial_allowlist_accepts_equivalent_input_and_blocks_other_numbers(client, app_ctx, carrier):
    practice(client)
    app_ctx.settings.vobiz_test_allowlist = "(+91) 90000.00011"
    assert submission(client, OTHER).json()["error"]["code"] == "test_number"
    assert submission(client).status_code == 200
    assert len(carrier["outbound"]) == 1


def test_carrier_timeout_returns_failed_and_retries_do_not_redial(client, carrier):
    carrier["timeout"] = True
    practice(client)
    attempt = str(uuid4())
    assert submission(client, attempt=attempt).json() == {"status": "failed"}
    assert submission(client, attempt=attempt).json() == {"status": "failed"}
    assert client.get(CARD).json()["status"] == "failed"
    assert len(carrier["outbound"]) == 1


def test_signed_outbound_only_callbacks_and_out_of_order_hangup(client, app_ctx, carrier):
    practice(client)
    assert submission(client).status_code == 200
    ident = call_id(carrier)
    valid = dict(caller=LINE, callee=CALLER, callback=ident)
    assert webhook(client, app_ctx, "answer").status_code == 400
    for field in ("token", "signature", "form_signature", "binding"):
        assert webhook(client, app_ctx, "answer", **valid, **{field: False}).status_code == 403
    assert webhook(client, app_ctx, "answer", caller=LINE, callee=OTHER, callback=ident).text == (
        "<Response><Hangup/></Response>"
    )
    assert webhook(client, app_ctx, "hangup", **valid).status_code == 200
    assert webhook(client, app_ctx, "hangup", **valid).status_code == 200
    assert "<Hangup/>" in webhook(client, app_ctx, "answer", **valid).text
    assert client.get(CARD).json()["status"] == "ended"


def test_outbound_telugu_call_posts_extension_and_labour_objection_in_order(
    client, anon, app_ctx, carrier, monkeypatch,
):
    import time
    from datetime import date, timedelta
    from types import SimpleNamespace

    from app.core.realtime import shop_topic
    from app.telephony.bridge import Bridge, EndOfUtterance

    room = practice(client)
    other = practice(anon)
    pin = client.get(CARD).json()["pin"]
    assert len(pin) == 4
    sent = []
    monkeypatch.setattr(app_ctx.hub, "publish", lambda topic, msg: sent.append((topic, msg)))
    assert submission(client).json()["status"] == "ringing"
    assert anon.get(CARD).json()["status"] == "idle"
    assert submission(anon).status_code == 409
    ident = call_id(carrier)
    valid = dict(caller=LINE, callee=CALLER, callback=ident, nonce="same-signed-nonce")
    response = webhook(client, app_ctx, "answer", **valid)
    assert response.text == webhook(client, app_ctx, "answer", **valid).text
    path = stream_path(response)
    spoken = iter(("కాదు", "నాకు ఇంకా రెండు రోజులు కావాలి", "అవును", "అర్థం కాలేదు", "మళ్ళీ చెప్పండి"))
    monkeypatch.setattr(EndOfUtterance, "feed", lambda *_: b"\x00\x00" * 80)

    def transcribe(*args, language):
        assert language == "te"
        return SimpleNamespace(text=next(spoken))

    monkeypatch.setattr(app_ctx.sarvam, "transcribe", transcribe)

    async def speak(bridge, lines):
        await bridge.ws.send_json({"event": "mockSpeech", "lines": lines})

    monkeypatch.setattr(Bridge, "speak", speak)

    job_url = f"/api/jobs/{room['job_id']}"
    original = client.get(job_url).json()["due_date"]
    with client.websocket_connect(path) as socket:
        send_start(socket)
        assert [heard(socket) for _ in range(5)] == ["menu_greet"] + ["menu_option"] * 4
        with pytest.raises(WebSocketDisconnect), client.websocket_connect(path):
            pass
        time.sleep(1.2)
        socket.send_json({"event": "dtmf", "dtmf": {"digit": "3"}})  # Telugu from the menu
        assert heard(socket) == "lang_chosen" and heard(socket) == "enter_pin"
        time.sleep(1.2)
        for digit in pin + "#":
            socket.send_json({"event": "dtmf", "dtmf": {"digit": digit}})
        opening = socket.receive_json()
        assert opening["event"] == "mockSpeech" and "అయిపోతుందా" in opening["lines"][-1]
        active = client.get(CARD).json()
        assert active["status"] == "connected"
        agent_call = active["call_id"]
        assert anon.get(CARD).json()["status"] == "idle"
        assert anon.get(f"/api/calls/{agent_call}").status_code == 404

        for expected in ("ఎన్ని రోజులు", "కొత్త తేదీ", "కూలి", "కూలి", "నొక్కండి"):
            socket.send_json({"event": "media", "media": {"payload": "/w=="}})
            assert any(expected in line for line in socket.receive_json()["lines"])
        job = client.get(job_url).json()
        assert job["due_date"] == original
        pending = job["state"]["due_proposals"][-1]
        assert pending["new_date"] == (date.fromisoformat(original) + timedelta(days=2)).isoformat()
        assert pending["call_id"] == agent_call and pending["status"] == "pending"

        socket.send_json({"event": "dtmf", "dtmf": {"digit": "2"}})
        assert any("యజమాని ఖరారు" in line for line in socket.receive_json()["lines"])  # the closing

    panel = client.get(f"/api/calls/{agent_call}").json()
    assert panel["status"] == "completed" and panel["lang"] == "te" and panel["job_id"] == room["job_id"]
    assert "Says the labour charge is wrong." in [line["english"] for line in panel["transcript"]]
    assert [entry["tool"] for entry in panel["live_feed"] if entry["kind"] == "action"] == [
        "propose_due_date", "report_problem",
    ]
    assert client.get(job_url).json()["state"]["problems"][-1]["text"].startswith("Karigar objects")
    owner_events = [event["type"] for topic, event in sent
                    if topic == shop_topic(room["shop_id"]) and event["kind"] == "event"]
    assert owner_events.index("due_date_proposed") < owner_events.index("problem_reported")
    assert all(topic != shop_topic(other["shop_id"]) for topic, _ in sent)
    approved = client.post(job_url + "/due-date/decision", json={"proposal_id": pending["proposal_id"], "approve": True})
    assert approved.json()["due_date"] == pending["new_date"]


def test_outbound_yes_records_on_track_and_labour_confirmation_without_proposal(client, app_ctx, carrier):
    from app.agent import calls

    room = practice(client)
    assert submission(client, language="en").status_code == 200
    ident = call_id(carrier)
    assert webhook(client, app_ctx, "answer", caller=LINE, callee=CALLER, callback=ident).status_code == 200
    row = store.take_stream(app_ctx, ident)
    gate = CarrierGate(app_ctx, ident, row)
    pick(gate)
    for digit in store.workspace_pin(app_ctx, room["shop_id"]):
        gate.on_digit(digit)
    handoff, = gate.on_digit("#")
    calls.say(app_ctx, handoff.call_id, "yes")
    assert calls.say(app_ctx, handoff.call_id, "yes").end
    job = client.get(f"/api/jobs/{room['job_id']}").json()["state"]
    assert not job["due_proposals"] and not job["problems"]
    assert "on track" in job["notes"][-2]["text"]
    assert "confirmed the labour" in job["notes"][-1]["text"]


def test_wrong_workspace_pin_ends_call_after_three_tries(client, app_ctx, carrier):
    room = practice(client)
    assert submission(client).status_code == 200
    ident = call_id(carrier)
    gate = CarrierGate(app_ctx, ident, store.read(app_ctx)["calls"][ident])
    wrong = str((int(store.workspace_pin(app_ctx, room["shop_id"])) + 1) % 10000).zfill(4)
    pick(gate)
    for _ in range(3):
        gate.prompt_done()
        for digit in wrong:
            gate.on_digit(digit)
        result = gate.on_digit("#")
    assert result[-1].reason == "practice_pin"


def test_vobiz_lyzr_can_fall_through_to_gemini_without_duplicate_turn(app_ctx, carrier, monkeypatch):
    from types import SimpleNamespace

    from app.agent import calls
    from app.agent.brain import BrainPolicy
    from app.agent.policy import Facts, Reply
    from app.integrations.gemini import LLMUnavailable

    class OfflineLyzr:
        @staticmethod
        def ready(task):
            return task == "call"

        @staticmethod
        def chat_json(task, message):
            raise LLMUnavailable("fixture unavailable")

    seen = []

    def gemini(self, state, facts, text, tools):
        seen.append((text, list(state["history"]), self.fallback.name))
        return Reply(["The fallback answered."])

    monkeypatch.setattr(BrainPolicy, "respond", gemini)
    app_ctx.lyzr = OfflineLyzr()
    app_ctx.gemini = SimpleNamespace(enabled=True)
    app_ctx.carrier_voice = True
    state = {"history": [{"who": "agent", "text": "Hello"}]}
    policy = calls._policy(app_ctx, state)
    facts = Facts("en", "inbound", "Practice worker", "Practice shop", app_ctx.clock.today())
    result = policy.respond(state, facts, "I need two days", SimpleNamespace(call_id="fixture"))
    assert result.lines == ["The fallback answered."]
    assert seen == [("I need two days", [{"who": "agent", "text": "Hello"}], "scripted")]
    assert state["lyzr_fallback"]


def test_vobiz_switch_off_keeps_browser_only_and_blocks_all_carrier_traffic(client, app_ctx, monkeypatch):
    assert app_ctx.settings.vobiz_live_enabled is False
    assert app_ctx.vobiz is None and app_ctx.carrier_ctx is None
    # Even a leftover client and credentials must stay unused with the switch off.
    calls = []
    app_ctx.settings.pin_pepper = secrets.token_urlsafe(32)
    app_ctx.settings.vobiz_webhook_token = secrets.token_urlsafe(32)
    app_ctx.settings.vobiz_auth_token = secrets.token_urlsafe(32)

    def never_request(request):
        calls.append(request.method)
        raise AssertionError("Disabled carrier requested network access")

    with httpx.Client(transport=httpx.MockTransport(never_request)) as http:
        monkeypatch.setattr(app_ctx, "vobiz", VobizProvider(http))
        monkeypatch.setattr(app_ctx, "carrier_ctx", app_ctx)
        entry = client.post("/api/demo/jury/enter", json={"language": "en"})
        assert entry.status_code == 201
        session = client.get("/api/auth/me").json()
        assert "live_phone" not in session
        assert session["integrations"]["telephony"] == "browser"
        assert session["integrations"]["whatsapp"] == "simulator"
        assert client.get(CARD).json()["reason"] == "line_off"
        assert submission(client).status_code == 404
        assert webhook(client, app_ctx, "answer").status_code == 404
        assert webhook(client, app_ctx, "hangup").status_code == 404
        with pytest.raises(WebSocketDisconnect) as denied, client.websocket_connect(
            f"{PREFIX}/stream/in_{REF}?sig={digest(app_ctx, 'stream', 'in_' + REF)}",
        ):
            pytest.fail("Disabled carrier opened its media socket")
        assert denied.value.code == 4403
        token = urlsplit(entry.json()["portal_url"]).path.rsplit("/", 1)[-1]
        assert client.get(f"/api/k/{token}/helpline/callers").status_code == 200
        assert calls == []


def test_card_names_the_practice_job_and_the_call_brain(client, app_ctx, carrier):
    practice(client)
    card = client.get(CARD).json()
    job = client.get(f"/api/jobs/{card['job_id']}").json()
    assert job["state"]["closed_seq"] is None  # an open job of the practice karigar: the one the call reads first
    assert card["brain"] in ("lyzr", "gemini", "script")
    left = card["calls_left"]
    assert submission(client).status_code == 200
    assert client.get(CARD).json()["calls_left"] == left - 1  # the widget counts down today's live calls


def test_balance_counts_promo_credit_that_vobiz_spends_first():
    from decimal import Decimal
    from types import SimpleNamespace

    from app.telephony.vobiz import VobizProvider

    body = {"available_balance": 5, "promotional_balance": 41.18, "promotional_reserved_balance": 1.18,
            "currency": "INR", "status": "active"}
    http = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, json=body)))
    ctx = SimpleNamespace(settings=SimpleNamespace(vobiz_auth_id="a", vobiz_auth_token="t"))
    assert VobizProvider(http).available_balance(ctx) == Decimal("45.00")  # ₹5 paid alone would block calls


def test_the_retired_dial_allowlist_variable_no_longer_restricts_dialing(monkeypatch):
    from app.config import Settings

    monkeypatch.setenv("VOBIZ_DIAL_ALLOWLIST", "+919000000011")
    assert Settings(_env_file=None).vobiz_test_allowlist == ""  # public; VOBIZ_TEST_ALLOWLIST is the new switch
    monkeypatch.setenv("VOBIZ_TEST_ALLOWLIST", "+919000000011")
    assert Settings(_env_file=None).vobiz_test_allowlist == "+919000000011"
