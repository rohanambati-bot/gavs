"""Public HTTP contracts that complement the service-level ledger and call tests."""

import json

import pytest

from app.telephony.plivo import stream_sig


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
