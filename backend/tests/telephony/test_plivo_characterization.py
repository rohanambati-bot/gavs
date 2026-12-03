"""Pins down today's Plivo behaviour so the move behind TelephonyProvider is provably a no-op.
Imports only app.agent.plivo (the old import path), which must keep working."""

import base64
import json
from types import SimpleNamespace

import httpx
import pytest

from app.agent import calls as agent_calls
from app.agent import plivo
from app.agent.audio import pcm16_to_ulaw, wav_wrap
from app.integrations.sarvam import Transcript
from tests.conftest import make_settings


@pytest.fixture
def pctx(tmp_path):
    s = make_settings(tmp_path, telephony_provider="plivo", plivo_auth_id="AID", plivo_auth_token="TOK",
                      plivo_number="+911111111111")
    return SimpleNamespace(settings=s)


def test_answer_xml_and_sig(pctx):
    sig = plivo.stream_sig(pctx, "call_1")
    assert len(sig) == 32 and plivo.check_sig(pctx, "call_1", sig)
    assert not plivo.check_sig(pctx, "call_1", "x") and not plivo.check_sig(pctx, "call_1", None)
    assert plivo.answer_xml(pctx, "call_1") == (
        '<?xml version="1.0" encoding="UTF-8"?><Response>'
        '<Stream bidirectional="true" keepCallAlive="true" contentType="audio/x-mulaw;rate=8000">'
        f"ws://api.test/api/telephony/plivo/stream/call_1?sig={sig}</Stream></Response>")


def test_start_outbound_request_shape(pctx, monkeypatch):
    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["url"], seen["auth"], seen["body"] = str(req.url), req.headers["authorization"], json.loads(req.content)
        return httpx.Response(202, json={"request_uuid": ["req-1"]})

    def fake_post(url, **kw):
        with httpx.Client(transport=httpx.MockTransport(handler)) as c:
            return c.post(url, **{k: v for k, v in kw.items() if k != "timeout"})

    monkeypatch.setattr(httpx, "post", fake_post)
    assert plivo.start_outbound(pctx, call_id="call_1", to_phone="+919999999999") == "req-1"
    sig = plivo.stream_sig(pctx, "call_1")
    assert seen["url"] == "https://api.plivo.com/v1/Account/AID/Call/"
    assert seen["auth"] == "Basic " + base64.b64encode(b"AID:TOK").decode()
    assert seen["body"] == {
        "from": "911111111111", "to": "919999999999",
        "answer_url": f"http://api.test/api/telephony/plivo/answer/call_1?sig={sig}", "answer_method": "POST",
        "hangup_url": f"http://api.test/api/telephony/plivo/hangup/call_1?sig={sig}", "hangup_method": "POST",
        "ring_timeout": 45}


class FakeWS:
    def __init__(self, msgs):
        self.msgs, self.sent = [json.dumps(m) for m in msgs], []

    async def receive_text(self):
        return self.msgs.pop(0)

    async def send_text(self, t):
        self.sent.append(json.loads(t))


def _frames(loud: bool, n: int) -> list[dict]:
    pcm = (b"\x40\x1f\xc0\xe0" * 80) if loud else bytes(320)  # +-8000 square wave / silence, 20 ms
    p = base64.b64encode(pcm16_to_ulaw(pcm)).decode()
    return [{"event": "media", "media": {"payload": p}} for _ in range(n)]


async def test_plivo_bridge_frames(pctx, monkeypatch):
    log = []
    wav = wav_wrap(bytes(1600), 8000)
    pctx.sarvam = SimpleNamespace(
        synthesize=lambda text, language, sample_rate: wav,
        transcribe=lambda audio, ct, language: Transcript(text="namaste", language="hi"))
    monkeypatch.setattr(agent_calls, "_load", lambda ctx, cid: {})
    monkeypatch.setattr(agent_calls, "_facts", lambda ctx, call: SimpleNamespace(lang="hi"))
    monkeypatch.setattr(agent_calls, "answer", lambda ctx, cid: SimpleNamespace(lines=["hello"], end=None))
    monkeypatch.setattr(agent_calls, "say", lambda ctx, cid, t: (log.append(("say", t)),
                                                                 SimpleNamespace(lines=["ok"], end=None))[1])
    monkeypatch.setattr(agent_calls, "hang_up", lambda ctx, cid: log.append(("hang_up", cid)))
    ws = FakeWS([{"event": "start"}, *_frames(True, 20), *_frames(False, 40), {"event": "stop"}])
    await plivo.PlivoBridge(pctx, ws, "call_1").run()
    assert log == [("say", "namaste"), ("hang_up", "call_1")]
    assert len(ws.sent) == 2  # opening line + reply
    for f in ws.sent:
        assert set(f) == {"event", "media"} and f["event"] == "playAudio"  # no streamId on Plivo
        assert f["media"]["contentType"] == "audio/x-mulaw" and f["media"]["sampleRate"] == 8000
        assert len(base64.b64decode(f["media"]["payload"])) == 800
