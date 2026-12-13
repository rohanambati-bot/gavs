"""Public HTTP contracts that complement the service-level ledger and call tests."""

import json

import httpx
import pytest

from app.telephony.plivo import stream_sig


def test_only_saved_scale_photos_are_attached_to_new_ledger_entries(owner, ramesh, app_ctx):
    part = {"photo": ("scale.png", bytes.fromhex("89504e470d0a1a0a") + b"fixture", "image/png")}
    upload = owner.post("/api/uploads/scale-photo", files=part, data={"read": False}).json()
    body = {"karigar_id": ramesh, "item": "chain", "weight_g": "3", "karat": 22, "wastage_pct": "5",
            "due_date": app_ctx.clock.today().isoformat()}
    assert owner.post("/api/jobs", json={**body, "photo_ids": ["missing"]}).status_code == 400
    saved = owner.post("/api/jobs", json={**body, "photo_ids": [upload["id"]]})
    assert saved.status_code == 201 and saved.json()["state"]["issues"][0]["photo_ids"] == [upload["id"]]
    job = "/api/jobs/" + saved.json()["id"]
    assert owner.post(job + "/top-up", json={"weight_g": "1", "photo_ids": ["missing"]}).status_code == 400
    assert owner.post(job + "/returns", json={"piece_g": "2", "photo_ids": {"piece_g": "missing"}}).status_code == 400
    assert owner.get(job).json()["timeline"] == saved.json()["timeline"]
    returned = owner.post(job + "/returns", json={"piece_g": "2", "photo_ids": {"piece_g": upload["id"]}})
    assert returned.json()["state"]["returns"][0]["photo_ids"] == {"piece_g": upload["id"]}


def test_scale_reading_requires_an_explicit_gram_unit_and_a_steady_display(owner, app_ctx, monkeypatch):
    app_ctx.settings.gemini_api_key = "local-contract-test"
    display = {"grams": "0.045", "confidence": "high", "unit": "g", "stable": True}
    monkeypatch.setattr(app_ctx.gemini, "generate_json", lambda *args, **kwargs: display)
    photo = {"photo": ("scale.png", bytes.fromhex("89504e470d0a1a0a") + b"fixture", "image/png")}
    for unit, steady, expected in [("g", True, "0.045"), ("ct", True, None), (None, True, None),
                                   ("g", False, None), (17, True, None)]:
        display.update(unit=unit, stable=steady)
        res = owner.post("/api/uploads/scale-photo", files=photo)
        assert res.status_code == 201 and res.json()["reading"]["grams"] == expected
        assert owner.get("/api/uploads/" + res.json()["id"]).content == photo["photo"][1]


def test_speech_http_contract_for_owner_and_call(owner, app_ctx, ramesh_portal, monkeypatch):
    import base64

    from tests.api.test_dictation import wav

    clip = wav()

    def speech(request):
        if request.url.path.endswith("/speech-to-text"):
            assert b"en-IN" in request.content
            return httpx.Response(200, json={"transcript": "my jobs", "language_code": "en-IN"})
        assert request.url.path.endswith("/text-to-speech")
        return httpx.Response(200, json={"audios": [base64.b64encode(clip).decode()]})

    with httpx.Client(transport=httpx.MockTransport(speech)) as transport:
        monkeypatch.setattr(app_ctx.sarvam, "http", transport)
        app_ctx.settings.sarvam_api_key = "local-contract-test"
        audio = {"audio": ("words.wav", clip, "audio/wav")}
        response = owner.post("/api/voice/transcribe", data={"language": "en"}, files=audio)
        assert response.json() == {"text": "my jobs", "language": "en-IN"}
        assert owner.post("/api/voice/speak", json={"text": "my jobs", "language": "en"}).content == clip
        call = owner.post(f"/api/k/{ramesh_portal}/call-line").json()
        root = "/api/calls/" + call["call_id"]
        params = {"token": call["token"]}
        spoken = owner.post(root + "/tts", params=params, json={"text": call["lines"][0]})
        assert spoken.content == clip and spoken.headers["cache-control"] == "no-store"
        turn = owner.post(root + "/say-audio", params=params, data={"language": "en"}, files=audio)
        assert turn.status_code == 200 and turn.json()["heard"] == "my jobs" and turn.json()["lines"]


def test_partial_return_close_and_export(owner, demo_job, app_ctx, shop_id):
    root = "/api/jobs/" + demo_job["id"]
    assert owner.post(root + "/returns", json={"piece_g": "50.000", "final": False}).is_success
    closed = owner.post(root + "/close")
    assert closed.json()["status"] == "loss_checked"
    assert owner.post(root + "/close").status_code == 409
    anchor = owner.post("/api/ledger/fingerprint").json()
    backup = owner.post("/api/ledger/backup").json()
    assert backup["fingerprint"] == anchor["code"]
    path = app_ctx.settings.backup_dir / shop_id / backup["path"]
    exported = [json.loads(line) for line in path.read_text().splitlines()]
    assert len(exported) == backup["events"] == anchor["seq"]
    manifest = json.loads(path.with_suffix(".manifest.json").read_text())
    assert manifest["head_hash"] == exported[-1]["hash"]
    assert owner.post("/api/ledger/backup").json()["path"] != path.name
    assert owner.post("/api/auth/logout").is_success
    assert owner.get("/api/auth/me").status_code == 401


def test_failed_export_preserves_latest_complete_copy(seeded, shop_id, monkeypatch):
    from app.services import ledger

    ledger.run_backup(seeded, shop_id)
    original = ledger.latest_backup(seeded, shop_id)
    snapshot = original.read_bytes()

    def interrupt(*args, **kwargs):
        raise OSError("test write failure")

    monkeypatch.setattr(ledger.json, "dumps", interrupt)
    with pytest.raises(OSError, match="test write failure"):
        ledger.run_backup(seeded, shop_id)
    assert ledger.latest_backup(seeded, shop_id) == original
    assert original.read_bytes() == snapshot


def test_voice_note_demo_rounds_and_call_cleanup(owner, ramesh_portal, app_ctx):
    tick = owner.post("/api/demo/tick")
    assert tick.is_success and "reminders" in tick.json()
    audio = {"audio": ("note.ogg", b"OggSsynthetic", "audio/ogg")}
    sim = owner.post(f"/api/sim/whatsapp/{ramesh_portal}/voice-note", data={"text": "kaam"}, files=audio)
    assert sim.is_success and sim.json()["result"]
    assert owner.post("/api/sim/owner/send", json={"text": "noted"}).json()["result"] == "owner_message_logged"
    call = owner.post(f"/api/k/{ramesh_portal}/call-line").json()
    cid = call["call_id"]
    params = {"token": call["token"]}
    assert owner.post(f"/api/calls/{cid}/say-audio", params=params, files=audio).status_code == 503
    assert owner.post(f"/api/calls/{cid}/hangup", params=params).is_success
    assert owner.post(f"/api/calls/{cid}/say-audio", params=params, files=audio).status_code == 409
    assert owner.get("/api/sim/owner").is_success
    sig = {"sig": stream_sig(app_ctx, cid)}
    answer = owner.post(f"/api/telephony/plivo/answer/{cid}", params=sig)
    assert answer.is_success and "<Stream" in answer.text
    assert owner.post(f"/api/telephony/plivo/hangup/{cid}", params=sig).is_success


@pytest.mark.parametrize("path", ["p/invalid", "k/invalid", "calls/invalid?token=invalid"])
def test_stream_rejects_an_unknown_link(anon, path):
    assert anon.get("/api/stream/" + path).status_code == 404


def test_allowed_shop_origin_can_preflight_a_retry_key(client):
    response = client.options("/api/jobs", headers={"Origin": "http://web.test",
                              "Access-Control-Request-Method": "POST",
                              "Access-Control-Request-Headers": "content-type,idempotency-key"})
    assert response.is_success
    assert response.headers["access-control-allow-origin"] == "http://web.test"


@pytest.mark.parametrize(("mime", "sample"), [
    ("audio/mpeg", b"ID3" + bytes(16)),
    ("audio/mpeg", bytes.fromhex("fffb9000")),
    ("audio/mp4", bytes.fromhex("00000018667479704d344120000000004d34412069736f6d")),
])
def test_recording_container_matches_declared_type(ctx, mime, sample):
    from app.integrations.storage import UploadRejected

    saved = ctx.storage.save(sample, mime, kind="voice_note")
    assert ctx.storage.read(saved.path) == sample
    with pytest.raises(UploadRejected):
        ctx.storage.save(b"plain text", mime, kind="voice_note")


@pytest.mark.parametrize("command", ["verify", "backup", "rebuild"])
def test_ledger_cli_requires_a_known_shop(seeded, monkeypatch, command):
    from app import cli

    monkeypatch.setattr(cli, "get_settings", lambda: seeded.settings)
    monkeypatch.setattr(cli, "build_context", lambda _: seeded)
    assert cli.main([command]) == 2
    assert cli.main([command, "unknown-shop"]) == 2
    assert cli.main([command, "shop_sharma"]) == 0


@pytest.mark.parametrize("path", ["/telephony/plivo/stream/fixture", "/telephony/plivo/inbound-stream/fixture"])
def test_carrier_streams_stay_closed_when_using_browser_phone(anon, path):
    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect) as caught, anon.websocket_connect("/api" + path):
        pytest.fail("unexpected carrier stream")
    assert caught.value.code == 4403


def test_existing_share_survives_scope_column_upgrade(seeded, ramesh):
    from sqlalchemy import text

    from app.db import init_db
    from app.services.records import create_share, resolve_share

    link = create_share(seeded, ramesh)
    with seeded.engine.begin() as conn:
        conn.execute(text("ALTER TABLE share_links DROP COLUMN linked_ids"))
    init_db(seeded.engine)
    init_db(seeded.engine)
    assert resolve_share(seeded, link["token"]) == (ramesh, None)
