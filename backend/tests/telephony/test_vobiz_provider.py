import base64
import json
import re

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.agent import calls as agent_calls
from app.db import calls
from app.telephony import make_telephony
from app.telephony.plivo import PlivoProvider
from app.telephony.vobiz import VobizProvider, parse_ref
from tests.conftest import make_settings
from tests.telephony.conftest import TOKEN, fx

CALL_UUID = "7a1c0e9e-1111-4222-8333-444455556666"


def mock(handler):
    seen = []

    def h(req):
        seen.append(req)
        return handler(req)

    return VobizProvider(http=httpx.Client(transport=httpx.MockTransport(h))), seen


def test_place_call_request_shape(vz_ctx):
    vz, seen = mock(lambda r: httpx.Response(200, content=fx("make_call_response.json")))
    assert vz.place_call(vz_ctx, call_id="call_1", to_phone="+919820011111") == "req-uuid-1"
    r = seen[0]
    assert (r.method, str(r.url)) == ("POST", "https://api.vobiz.ai/api/v1/Account/VAID/Call/")
    assert r.headers["x-auth-id"] == "VAID" and r.headers["x-auth-token"] == "VTOK"
    body = json.loads(r.content)
    assert body["from"] == "+918000000000" and body["to"] == "+919820011111" and body["ring_timeout"] == 45
    assert body["answer_url"] == f"http://api.test/api/telephony/vobiz/answer?call_id=call_1&k={TOKEN}"
    assert body["hangup_url"] == f"http://api.test/api/telephony/vobiz/hangup?call_id=call_1&k={TOKEN}"
    assert body["answer_method"] == body["hangup_method"] == "POST"


@pytest.mark.parametrize("status", [400, 402, 429, 500])
def test_provider_refusal_is_provider_failed_without_secrets(vz_ctx, demo_job, status):
    vz_ctx.telephony, _ = mock(lambda r: httpx.Response(status, json={"error": "VTOK " + TOKEN}))
    with pytest.raises(agent_calls.CallRefused) as e:
        agent_calls.place_call(vz_ctx, job_id=demo_job["id"], purpose="manual", enforce_hours=False)
    assert e.value.code == "provider_failed"
    text = f"{e.value} {e.value.__cause__} {e.value.__cause__.__class__.__name__}"
    assert "VTOK" not in text and TOKEN not in text and "VAID" not in text
    assert status == 400 or str(status) in str(e.value.__cause__)
    with vz_ctx.engine.connect() as conn:
        row = conn.execute(select(calls).order_by(calls.c.created_at.desc())).mappings().first()
    assert row["status"] == "failed"


def test_network_error_has_no_url(vz_ctx):
    def boom(req):
        raise httpx.ConnectError("boom " + str(req.url))

    vz, _ = mock(boom)
    with pytest.raises(RuntimeError) as e:
        vz.place_call(vz_ctx, call_id="call_1", to_phone="+91")
    assert "http" not in str(e.value) and TOKEN not in str(e.value)


def test_place_call_stores_provider_id(vz_ctx, demo_job):
    vz_ctx.telephony, _ = mock(lambda r: httpx.Response(200, content=fx("make_call_response.json")))
    placed = agent_calls.place_call(vz_ctx, job_id=demo_job["id"], purpose="manual", enforce_hours=False)
    assert placed["transport"] == "vobiz"
    assert agent_calls._load(vz_ctx, placed["call_id"])["provider_call_id"] == "req-uuid-1"


def test_hangup_and_speak(vz_ctx):
    vz, seen = mock(lambda r: httpx.Response(204 if r.method == "DELETE" else 200, json={}))
    vz.hangup(vz_ctx, CALL_UUID)
    vz.speak_text(vz_ctx, CALL_UUID, "namaste", "hi")
    vz.speak_text(vz_ctx, CALL_UUID, "hello", "en")
    assert (seen[0].method, str(seen[0].url)) == (
        "DELETE", f"https://api.vobiz.ai/api/v1/Account/VAID/Call/{CALL_UUID}/")
    assert str(seen[1].url).endswith(f"/Call/{CALL_UUID}/Speak/")
    assert [json.loads(r.content)["language"] for r in seen[1:]] == ["hi-IN", "en-IN"]
    assert seen[1].headers["x-auth-token"] == "VTOK"
    bad, _ = mock(lambda r: httpx.Response(404))
    with pytest.raises(RuntimeError):
        bad.hangup(vz_ctx, CALL_UUID)


def test_answer_xml_outbound_and_inbound(vz_ctx):
    vz = vz_ctx.telephony
    for xml, kind, ident in ((vz.answer_xml(vz_ctx, call_id="call_9", inbound=False), "o", "call_9"),
                             (vz.answer_xml(vz_ctx, call_id=None, inbound=True, call_ref=CALL_UUID), "i", CALL_UUID)):
        assert 'keepCallAlive="true"' in xml and 'bidirectional="true"' in xml
        assert 'contentType="audio/x-mulaw;rate=8000"' in xml
        url = re.search(r">(wss://[^<]+)<", xml.replace("ws://", "wss://")).group(1)
        assert url.startswith("wss://api.test/api/telephony/vobiz/stream/")
        assert parse_ref(vz_ctx, url.rsplit("/", 1)[1]) == (kind, ident)
        assert "?" not in url and TOKEN not in xml
    assert parse_ref(vz_ctx, f"i.{CALL_UUID}.{'0' * 32}") is None
    assert parse_ref(vz_ctx, f"o.{CALL_UUID}.x") is None and parse_ref(vz_ctx, "junk") is None
    # a ref signed for one kind or id does not verify for another
    good = vz.answer_xml(vz_ctx, call_id="call_9", inbound=False).split("/stream/")[1].split("<")[0]
    assert parse_ref(vz_ctx, good.replace("o.call_9", "o.call_8")) is None
    assert parse_ref(vz_ctx, good.replace("o.", "i.", 1)) is None


def test_webhook_ok(vz_ctx):
    vz = vz_ctx.telephony
    assert vz.webhook_ok(vz_ctx, call_id=None, token=TOKEN)
    assert not vz.webhook_ok(vz_ctx, call_id=None, token=TOKEN[:-1] + "x")
    assert not vz.webhook_ok(vz_ctx, call_id=None, token=None) and not vz.webhook_ok(vz_ctx, call_id=None, token="")
    vz_ctx.settings.vobiz_webhook_token = None
    assert not vz.webhook_ok(vz_ctx, call_id=None, token=TOKEN) and not vz.webhook_ok(vz_ctx, call_id=None, token="")


def test_parse_frame():
    vz = VobizProvider()
    st = vz.parse_frame(fx("start.json"))
    assert (st.kind, st.call_ref, st.stream_id, st.sample_rate) == ("start", CALL_UUID, "stream-abc-123", 8000)
    m = vz.parse_frame(fx("media.json"))
    assert m.kind == "media" and m.audio_b64 == "/38AAP9/AAD/fwAA"
    d = vz.parse_frame(fx("dtmf.json"))
    assert (d.kind, d.digit) == ("dtmf", "5")
    for digit in "0123456789*#ABCD":
        assert vz.parse_frame(json.dumps({"event": "dtmf", "dtmf": {"digit": digit}})).digit == digit
    for raw in (fx("played_stream.json"), fx("cleared_audio.json"), "{not json", "[]", "null",
                '{"event":"dtmf","dtmf":{"digit":"Z"}}', '{"event":"dtmf","dtmf":{"digit":["1"]}}',
                '{"event":"dtmf"}', '{"event":"start","start":"x"}', '{"event":"stop"}'):
        assert vz.parse_frame(raw) is None


def test_play_and_clear_frames():
    vz = VobizProvider()
    f = json.loads(vz.play_frame(b"\xff\x7f", stream_id="s1"))
    assert f == {"event": "playAudio", "streamId": "s1", "media": {
        "contentType": "audio/x-mulaw", "sampleRate": 8000, "payload": base64.b64encode(b"\xff\x7f").decode()}}
    assert json.loads(vz.clear_frame(stream_id="s1")) == {"event": "clearAudio", "streamId": "s1"}


def test_provider_selection_and_validation(tmp_path):
    assert make_telephony(make_settings(tmp_path)) is None
    p = make_settings(tmp_path, telephony_provider="plivo", plivo_auth_id="a", plivo_auth_token="b", plivo_number="c")
    assert isinstance(make_telephony(p), PlivoProvider)
    full = dict(telephony_provider="vobiz", vobiz_auth_id="a", vobiz_auth_token="SECRETTOK", vobiz_number="+91",
                vobiz_webhook_token=TOKEN)
    assert isinstance(make_telephony(make_settings(tmp_path, **full)), VobizProvider)
    with pytest.raises(ValidationError) as e:
        make_settings(tmp_path, telephony_provider="vobiz", vobiz_auth_token="SECRETTOK")
    msg = str(e.value)
    assert "VOBIZ_AUTH_ID" in msg and "VOBIZ_NUMBER" in msg and "VOBIZ_WEBHOOK_TOKEN" in msg and "SECRETTOK" not in msg
    with pytest.raises(ValidationError) as e:
        make_settings(tmp_path, **{**full, "vobiz_webhook_token": "short-secret-value"})
    assert "VOBIZ_WEBHOOK_TOKEN" in str(e.value) and "short-secret-value" not in str(e.value)
    with pytest.raises(ValidationError):
        make_settings(tmp_path, telephony_provider="plivo")


def test_budget_guards_cap_calls_send_a_time_limit_and_keep_billed_seconds(vz_ctx):
    import httpx
    import pytest

    from app.db import app_settings
    from app.telephony.vobiz import VobizError, VobizProvider, record_hangup, reserve_call

    sent = []
    prov = VobizProvider(httpx.Client(transport=httpx.MockTransport(
        lambda r: (sent.append(r.content), httpx.Response(200, json={"request_uuid": "u1"}))[1])))
    vz_ctx.settings.vobiz_call_cap, vz_ctx.settings.call_max_seconds = 2, 180
    prov.place_call(vz_ctx, call_id="call_a", to_phone="+919800000001")
    assert b'"time_limit":180' in sent[0].replace(b" ", b"")
    reserve_call(vz_ctx, "call_a")  # the same id again (a webhook retry) is free
    reserve_call(vz_ctx, "uuid-in-1")
    with pytest.raises(VobizError, match="cap"):
        reserve_call(vz_ctx, "uuid-in-2")  # a third call is refused
    with pytest.raises(VobizError, match="cap"):
        prov.place_call(vz_ctx, call_id="call_b", to_phone="+919800000001")
    assert len(sent) == 1  # and nothing was sent to Vobiz for it
    record_hangup(vz_ctx, {"CallUUID": "uuid-in-1", "Duration": "61", "BillDuration": "120", "From": "+919800000001"})
    with vz_ctx.engine.connect() as c:
        from sqlalchemy import select

        val = c.execute(select(app_settings.c.value).where(app_settings.c.key == "vobiz_call:uuid-in-1")).scalar()
    assert val == {"Duration": "61", "BillDuration": "120"}  # billed seconds kept, the caller's number is not


def test_callback_signature_matches_an_independently_computed_vector():
    import json
    from types import SimpleNamespace

    from app.telephony.vobiz import callback_signature_ok
    from tests.telephony.conftest import fx

    v = json.loads(fx("signature_vector.json"))
    ctx = SimpleNamespace(settings=SimpleNamespace(vobiz_auth_token=v["auth_token"], public_api_url=v["public_api_url"]))
    ok3 = {"X-Vobiz-Signature-V3": v["v3"], "X-Vobiz-Signature-V3-Nonce": v["nonce"]}  # header case does not matter
    ok2 = {"x-vobiz-signature-v2": v["v2"], "x-vobiz-signature-v2-nonce": v["nonce"]}
    assert callback_signature_ok(ctx, v["path"], ok3) and callback_signature_ok(ctx, v["path"], ok2)
    assert not callback_signature_ok(ctx, v["path"] + "x", ok3)  # another URL
    assert not callback_signature_ok(ctx, v["path"], {**ok3, "X-Vobiz-Signature-V3-Nonce": "other"})
    assert not callback_signature_ok(ctx, v["path"], {"x-vobiz-signature-v3": v["v2"],  # a v2 value sent as v3
                                                      "x-vobiz-signature-v3-nonce": v["nonce"]})
    assert not callback_signature_ok(ctx, v["path"], {})
    ctx.settings.vobiz_auth_token = None
    assert not callback_signature_ok(ctx, v["path"], ok3)  # no token configured: nothing is accepted
