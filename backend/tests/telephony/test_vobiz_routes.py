import json
import logging
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.agent import calls as agent_calls
from app.agent.calls import start_inbound
from app.api import channels
from app.helpline.ports import HelplineDisabled, Say
from app.main import create_app
from tests.telephony.conftest import TOKEN, fx, signed_headers

URL = "/api/telephony/vobiz"


class Session:
    mode, lang = "keypad", "hi"

    def __init__(self):
        self.hung_up = False

    def on_start(self):
        return [Say("welcome")]

    def on_digit(self, d):
        return []

    def on_idle(self):
        return []

    def on_hangup(self):
        self.hung_up = True


class SignedClient(TestClient):
    """A client that signs every Vobiz callback like Vobiz does (tests that need it unsigned say sign=False)."""

    ctx = None

    def post(self, url, *args, sign=True, **kw):
        if sign and "/telephony/vobiz/" in str(url):
            kw["headers"] = {**signed_headers(self.ctx, urlsplit(str(url)).path), **(kw.get("headers") or {})}
        return super().post(url, *args, **kw)


@pytest.fixture
def web(vz_ctx):
    channels._pending.clear()
    with SignedClient(create_app(vz_ctx.settings, ctx=vz_ctx), base_url="http://api.test") as c:
        c.ctx = vz_ctx
        yield c


def form(name):
    return json.loads(fx(name))


def test_bad_or_missing_token_is_403(web, demo_job):
    assert web.post(f"{URL}/answer", data=form("answer_inbound.json")).status_code == 403
    assert web.post(f"{URL}/answer?k=nope", data=form("answer_inbound.json")).status_code == 403
    assert web.post(f"{URL}/hangup?call_id=x").status_code == 403
    assert web.post(f"{URL}/hangup?call_id=x&k=nope").status_code == 403


def test_outbound_answer_needs_a_known_call(web, vz_ctx, demo_job):
    call_id = start_inbound(vz_ctx, from_phone=_phone(vz_ctx), transport="vobiz")["call_id"]
    r = web.post(f"{URL}/answer?call_id={call_id}&k={TOKEN}", data=form("answer_outbound.json"))
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/xml")
    assert f"/vobiz/stream/o.{call_id}." in r.text and TOKEN not in r.text
    assert web.post(f"{URL}/answer?call_id=call_missing&k={TOKEN}", data=form("answer_outbound.json")).status_code == 403
    assert web.post(f"{URL}/answer?k={TOKEN}", data=form("answer_outbound.json")).status_code == 403


def _phone(ctx):
    from sqlalchemy import select

    from app.db import karigars

    with ctx.engine.connect() as conn:
        return conn.execute(select(karigars.c.phone).where(karigars.c.phone.is_not(None))).scalars().first()


def test_hangup_ends_the_call(web, vz_ctx):
    call_id = start_inbound(vz_ctx, from_phone=_phone(vz_ctx), transport="vobiz")["call_id"]
    assert web.post(f"{URL}/hangup?call_id={call_id}&k={TOKEN}").json() == {"ok": True}
    assert agent_calls._load(vz_ctx, call_id)["status"] == "completed"
    assert web.post(f"{URL}/hangup?call_id=call_missing&k={TOKEN}").status_code == 403
    assert web.post(f"{URL}/hangup?k={TOKEN}").status_code == 200  # inbound keypad call: nothing to end


def test_inbound_answer_returns_helpline_stream(web, monkeypatch):
    s = Session()
    monkeypatch.setattr(channels, "_new_session", lambda ctx, frm, ref: s if (frm, ref) == (
        "919820011111", "7a1c0e9e-1111-4222-8333-444455556666") else None)
    r = web.post(f"{URL}/answer?k={TOKEN}", data=form("answer_inbound.json"))
    assert r.status_code == 200 and "keepCallAlive" in r.text and "/vobiz/stream/i." in r.text
    assert channels._pending["7a1c0e9e-1111-4222-8333-444455556666"][0] is s


@pytest.mark.parametrize("pepper", [None, ""])
def test_helpline_off_when_pepper_unset(web, vz_ctx, monkeypatch, caplog, pepper):
    vz_ctx.settings.pin_pepper = pepper
    monkeypatch.setattr(channels, "_new_session", lambda *a: pytest.fail("session must not be built"))
    with caplog.at_level(logging.DEBUG):
        r = web.post(f"{URL}/answer?k={TOKEN}", data=form("answer_inbound.json"))
    assert r.status_code == 200 and "<Stream" not in r.text and "<Response>" in r.text
    assert [x for x in caplog.records if x.levelno >= logging.ERROR and "PIN_PEPPER" in x.getMessage()]
    assert not any(TOKEN in r.getMessage() for r in caplog.records if r.name.startswith("app"))
    assert not channels._pending


def test_helpline_disabled_exception_gives_hangup_xml(web, monkeypatch, caplog):
    def refuse(*a):
        raise HelplineDisabled("off")

    monkeypatch.setattr(channels, "_new_session", refuse)
    r = web.post(f"{URL}/answer?k={TOKEN}", data=form("answer_inbound.json"))
    assert "<Stream" not in r.text and r.status_code == 200 and not channels._pending
    assert not any(TOKEN in r.getMessage() for r in caplog.records if r.name.startswith("app"))


def test_stream_rejects_bad_ref_with_4403(web):
    for ref in ("junk", "i.abc." + "0" * 32, "o.call_1.bad"):
        with pytest.raises(WebSocketDisconnect) as e, web.websocket_connect(f"{URL}/stream/{ref}"):
            pass
        assert e.value.code == 4403


def test_inbound_stream_runs_the_keypad_bridge(web, monkeypatch):
    s = Session()
    monkeypatch.setattr(channels, "_new_session", lambda *a: s)
    monkeypatch.setattr(channels, "_helpline_hooks", lambda ctx: (lambda k, v, lang: b"\xff" * 100, None))
    xml = web.post(f"{URL}/answer?k={TOKEN}", data=form("answer_inbound.json")).text
    ref = xml.split("/stream/")[1].split("<")[0]
    with web.websocket_connect(f"{URL}/stream/{ref}") as ws:
        ws.send_text(fx("start.json"))
        frame = json.loads(ws.receive_text())
        assert frame["event"] == "playAudio" and frame["streamId"] == "stream-abc-123"
    # a ref works once: the session was claimed
    with pytest.raises(WebSocketDisconnect) as e, web.websocket_connect(f"{URL}/stream/{ref}"):
        pass
    assert e.value.code == 4403


# ---------------------------------------------------------------- Vobiz callback signatures


def test_unsigned_or_wrongly_signed_callbacks_are_403_even_with_the_right_token(web, vz_ctx, caplog):
    caplog.set_level(logging.DEBUG)
    body = form("answer_inbound.json")
    path = f"{URL}/answer"
    assert web.post(f"{path}?k={TOKEN}", data=body, sign=False).status_code == 403  # no signature at all
    bad = {"x-vobiz-signature-v3": "AAAA", "x-vobiz-signature-v3-nonce": "n"}
    assert web.post(f"{path}?k={TOKEN}", data=body, sign=False, headers=bad).status_code == 403
    no_nonce = {"x-vobiz-signature-v3": signed_headers(vz_ctx, path)["x-vobiz-signature-v3"]}
    assert web.post(f"{path}?k={TOKEN}", data=body, sign=False, headers=no_nonce).status_code == 403
    other_path = signed_headers(vz_ctx, f"{URL}/hangup")  # a signature for a different URL
    assert web.post(f"{path}?k={TOKEN}", data=body, sign=False, headers=other_path).status_code == 403
    assert web.post(f"{URL}/hangup?k={TOKEN}", sign=False).status_code == 403
    text = "\n".join(r.getMessage() for r in caplog.records if r.name != "httpx")  # httpx is the test client itself
    assert TOKEN not in text and "AAAA" not in text and "VTOK" not in text  # nothing secret is logged


def test_a_valid_signature_is_not_enough_without_the_secret_token(web):
    assert web.post(f"{URL}/answer", data=form("answer_inbound.json")).status_code == 403  # signed, no ?k=
    assert web.post(f"{URL}/answer?k=wrong", data=form("answer_inbound.json")).status_code == 403


def test_both_checks_pass_for_v3_and_for_the_older_v2_signature(web, vz_ctx):
    path = f"{URL}/hangup"
    assert web.post(f"{path}?k={TOKEN}", sign=False,
                    headers=signed_headers(vz_ctx, path, version="v3")).status_code == 200
    assert web.post(f"{path}?k={TOKEN}", sign=False,
                    headers=signed_headers(vz_ctx, path, version="v2")).status_code == 200


def test_the_query_string_is_not_part_of_the_signed_url(web, vz_ctx):
    path = f"{URL}/hangup"  # the signature is made over the path only; ?call_id=... and ?k=... are extra
    r = web.post(f"{path}?call_id=nope&k={TOKEN}", sign=False, headers=signed_headers(vz_ctx, path))
    assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden"  # signature fine, the call is unknown


def test_the_signature_requirement_can_be_switched_off_but_the_token_stays_required(web, vz_ctx):
    vz_ctx.settings.vobiz_require_signature = False
    assert web.post(f"{URL}/hangup?k={TOKEN}", sign=False).status_code == 200  # no signature, right token
    assert web.post(f"{URL}/hangup", sign=False).status_code == 403  # no token: still refused
    assert web.post(f"{URL}/hangup?k=wrong", sign=False).status_code == 403
    vz_ctx.settings.vobiz_require_signature = True
    assert web.post(f"{URL}/hangup?k={TOKEN}", sign=False).status_code == 403  # default: unsigned is refused


def test_each_callback_logs_only_booleans_about_the_signature_headers(web, vz_ctx, caplog):
    caplog.set_level(logging.INFO)
    path = f"{URL}/hangup"
    headers = signed_headers(vz_ctx, path, nonce="SECRETNONCE-1")
    web.post(f"{path}?k={TOKEN}", sign=False, headers=headers)
    web.post(f"{path}?k={TOKEN}", sign=False)
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("vobiz callback")]
    assert lines[0].endswith("signature_valid=True token_ok=True") and "v3_header=True" in lines[0]
    assert "v3_header=False v2_header=False nonce_header=False signature_valid=False" in lines[1]
    text = "\n".join(r.getMessage() for r in caplog.records if r.name != "httpx")
    assert headers["x-vobiz-signature-v3"] not in text and "SECRETNONCE-1" not in text and TOKEN not in text
