"""Exercise carrier routes against a disposable workspace and an HTTP mock, never the provider."""

import base64
import hmac
import json
import re
import secrets
from urllib.parse import urlsplit

import httpx
import pytest
from starlette.websockets import WebSocketDisconnect

from app.helpline import service
from app.helpline.carrier_gate import CarrierGate
from app.telephony import vobiz_state as store
from app.telephony.vobiz import PREFIX, VobizProvider, digest, normalize_number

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


def practice(browser, number=CALLER):
    response = browser.post("/api/demo/jury/enter", json={"language": "en"})
    assert response.status_code == 201
    code = browser.post(CARD + "/code", json={"phone": number})
    assert code.status_code == 200
    return response.json(), code.json()["code"]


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


def heard(socket):
    while True:
        frame = socket.receive_json()
        if frame["event"] == "playAudio":
            return base64.b64decode(frame["media"]["payload"]).decode()


def test_vobiz_inbound_stream_binds_workspace_then_separates_pin_and_publishes_sse(client, app_ctx, carrier, monkeypatch):
    room, code = practice(client)
    sent = []
    monkeypatch.setattr(app_ctx.hub, "publish", lambda topic, message: sent.append((topic, message["kind"])))
    response = webhook(client, app_ctx, "answer")
    assert response.status_code == 200
    assert 'streamTimeout="180"' in response.text
    with client.websocket_connect(stream_path(response)) as socket:
        send_start(socket)
        assert heard(socket) == "carrier_code"
        # The gate accepts digits after hearing the prompt. Wait for bridge prompt_done on a quiet tick.
        import time

        time.sleep(1.2)
        for digit in code + "#":
            socket.send_json({"event": "dtmf", "dtmf": {"digit": digit}})
        assert heard(socket) == "carrier_code_accepted"
        assert heard(socket) == "lang_greet"
        from app.helpline.language import OPTIONS

        assert [heard(socket) for _ in OPTIONS] == [option.key for option in OPTIONS]
        time.sleep(1.2)
        socket.send_json({"event": "dtmf", "dtmf": {"digit": "1"}})
        assert heard(socket) == "confirm_identity"
        socket.send_json({"event": "dtmf", "dtmf": {"digit": "1"}})
        assert heard(socket) == "enter_pin"
        for digit in "2468#":
            socket.send_json({"event": "dtmf", "dtmf": {"digit": digit}})
        assert heard(socket) == "welcome"
        assert heard(socket) == "menu"
        assert store.read(app_ctx)["calls"]["in_" + REF]["shop"] == room["shop_id"]
        socket.send_json({"event": "stop"})
    assert (f"shop:{room['shop_id']}", "phone_line") in sent
    assert client.get(CARD).json()["callback_ready"]


def test_vobiz_code_is_one_time_and_lookup_is_bound_to_caller_and_workspace(client, anon, app_ctx, carrier):
    first, code = practice(client)
    second, foreign_code = practice(anon, OTHER)
    assert webhook(client, app_ctx, "answer").text.startswith("<Response><Stream")
    row = store.take_stream(app_ctx, "in_" + REF)
    gate = CarrierGate(app_ctx, "in_" + REF, REF, row)
    gate.on_start()
    gate.prompt_done()
    for digit in foreign_code + "#":
        result = gate.on_digit(digit)
    if code == foreign_code:
        # Identical keypad digits on another handset still resolve only to this handset's workspace.
        assert result[0].key == "carrier_code_accepted"
    else:
        assert result[0].key == "wrong_code_2"
        gate.prompt_done()
        for digit in code + "#":
            result = gate.on_digit(digit)
        assert result[0].key == "carrier_code_accepted"
    assert store.read(app_ctx)["verified"][first["shop_id"]]["worker"] == first["karigar_id"]
    assert second["shop_id"] not in store.read(app_ctx)["verified"]
    assert client.get(f"/api/jobs/{second['job_id']}").status_code == 404
    assert "<Hangup" in webhook(client, app_ctx, "answer", ref="carrier-reference-002").text
    assert anon.post(CARD + "/callback", json={"phone": CALLER}).json()["error"]["code"] == "number_unverified"


def test_vobiz_three_wrong_codes_and_expired_code_cannot_start_pin(client, app_ctx, carrier, monkeypatch):
    _, real = practice(client)
    assert "<Stream" in webhook(client, app_ctx, "answer").text
    row = store.take_stream(app_ctx, "in_" + REF)
    gate = CarrierGate(app_ctx, "in_" + REF, REF, row)
    gate.on_start()
    fixed = store.now()
    monkeypatch.setattr(store, "now", lambda: fixed + 1801)
    # Restore the carrier deadline to test a code expiring during a pending call.
    with store.state(app_ctx) as data:
        data["calls"]["in_" + REF].update(status="streaming", until=fixed + 1900)
    for wanted in ("wrong_code_2", "wrong_code_1", "carrier_code_denied"):
        gate.prompt_done()
        for digit in real + "#":
            result = gate.on_digit(digit)
        assert result[0].key == wanted
    assert result[-1].reason == "workspace_code" and gate.inner is None


def test_vobiz_callback_requires_verified_number_and_reserves_it_once(client, app_ctx, carrier):
    _, code = practice(client)
    body = {"phone": CALLER}
    assert client.post(CARD + "/callback", json=body).status_code == 409
    webhook(client, app_ctx, "answer")
    store.take_stream(app_ctx, "in_" + REF)
    assert store.redeem(app_ctx, "in_" + REF, code)[0]
    assert client.post(CARD + "/callback", json=body).json() == {"accepted": True}
    assert client.post(CARD + "/callback", json={"phone": CALLER[3:]}).json()["error"]["code"] == "callback_used"
    assert len(carrier["outbound"]) == 1
    placed = carrier["outbound"][0]
    assert placed["to"] == CALLER and placed["time_limit"] == 180
    from urllib.parse import parse_qs

    ident = parse_qs(urlsplit(placed["answer_url"]).query)["call_id"][0]
    answer = webhook(client, app_ctx, "answer", ref="carrier-callback-01", caller=LINE, callee=CALLER, callback=ident)
    assert "<Stream" in answer.text
    assert webhook(client, app_ctx, "hangup", ref="carrier-callback-01", callback=ident).status_code == 200
    assert "<Stream" not in webhook(client, app_ctx, "answer", ref="carrier-callback-01",
                                   caller=LINE, callee=CALLER, callback=ident).text


@pytest.mark.parametrize(("field", "expected"), [
    ("vobiz_calls_per_day", "daily_cap"),
    ("vobiz_calls_per_number_per_day", "number_cap"),
])
def test_vobiz_caps_close_line_and_keep_simulator_available(client, app_ctx, carrier, field, expected):
    setattr(app_ctx.settings, field, 1)
    practice(client)
    assert "<Stream" in webhook(client, app_ctx, "answer").text
    blocked = client.get(CARD).json()
    assert blocked["reason"] == expected and blocked["number"] is None and blocked["simulator"].startswith("/phone/")
    assert "<Stream" not in webhook(client, app_ctx, "answer", ref="carrier-reference-004").text


@pytest.mark.parametrize(("temporary_balance", "expected"), [(9, "low_balance"), (None, "balance_unavailable")])
def test_vobiz_balance_gate_fails_closed_in_both_directions(client, app_ctx, carrier, temporary_balance, expected):
    _, code = practice(client)
    assert "<Stream" in webhook(client, app_ctx, "answer").text
    store.take_stream(app_ctx, "in_" + REF)
    assert store.redeem(app_ctx, "in_" + REF, code)[0]
    assert client.post(CARD + "/code", json={"phone": OTHER}).status_code == 200
    carrier["available"] = temporary_balance
    denied = client.post(CARD + "/callback", json={"phone": CALLER})
    assert denied.json()["error"]["code"] == expected
    assert not carrier["outbound"]
    assert "<Stream" not in webhook(client, app_ctx, "answer", ref="carrier-reference-005", caller=OTHER).text
    assert client.get(CARD).json()["reason"] == expected


def test_vobiz_both_allowlists_are_enforced(client, app_ctx, carrier):
    app_ctx.settings.vobiz_inbound_allowlist = CALLER
    _, code = practice(client)
    assert client.post(CARD + "/code", json={"phone": OTHER}).json()["error"]["code"] == "test_number"
    assert "<Stream" not in webhook(client, app_ctx, "answer", caller=OTHER).text
    assert "<Stream" in webhook(client, app_ctx, "answer").text
    store.take_stream(app_ctx, "in_" + REF)
    assert store.redeem(app_ctx, "in_" + REF, code)[0]
    app_ctx.settings.vobiz_dial_allowlist = OTHER
    assert client.post(CARD + "/callback", json={"phone": CALLER}).json()["error"]["code"] == "test_number"
    assert not carrier["outbound"]
    assert normalize_number("00919000000011") == CALLER


def test_vobiz_requires_v3_and_token_and_deduplicates_answer_and_out_of_order_hangup(client, app_ctx, carrier):
    practice(client)
    assert webhook(client, app_ctx, "answer", token=False).status_code == 403
    assert webhook(client, app_ctx, "answer", signature=False).status_code == 403
    assert webhook(client, app_ctx, "answer", form_signature=False).status_code == 403
    assert webhook(client, app_ctx, "answer", callback="callback_unauth", binding=False).status_code == 403
    assert webhook(client, app_ctx, "hangup", ref="already-finished-01").status_code == 200
    assert "<Stream" not in webhook(client, app_ctx, "answer", ref="already-finished-01").text
    first = webhook(client, app_ctx, "answer", nonce="retry-fixture")
    retry = webhook(client, app_ctx, "answer", nonce="retry-fixture")
    assert first.text == retry.text and "<Stream" in first.text
    assert webhook(client, app_ctx, "answer", caller=OTHER, nonce="retry-fixture").status_code == 403
    assert store.take_stream(app_ctx, "in_" + REF)
    assert store.take_stream(app_ctx, "in_" + REF) is None
    for _ in range(2):
        assert webhook(client, app_ctx, "hangup").status_code == 200
    assert "<Stream" not in webhook(client, app_ctx, "answer").text


def test_vobiz_timeout_is_terminal_and_never_redials(client, app_ctx, carrier):
    _, code = practice(client)
    webhook(client, app_ctx, "answer")
    store.take_stream(app_ctx, "in_" + REF)
    store.redeem(app_ctx, "in_" + REF, code)
    carrier["timeout"] = True
    assert client.post(CARD + "/callback", json={"phone": CALLER}).status_code == 503
    assert client.post(CARD + "/callback", json={"phone": CALLER}).status_code == 409
    assert len(carrier["outbound"]) == 1
    app_ctx.settings.call_max_seconds = 1
    practice(client)
    ref = "carrier-timeout-003"
    answer = webhook(client, app_ctx, "answer", ref=ref)
    with client.websocket_connect(stream_path(answer)) as sock, pytest.raises(WebSocketDisconnect):
        sock.receive_json()
    assert store.take_stream(app_ctx, "in_" + ref) is None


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
        assert client.get(CARD).status_code == 404
        assert client.post(CARD + "/code", json={"phone": CALLER}).status_code == 404
        assert client.post(CARD + "/callback", json={"phone": CALLER}).status_code == 404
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
