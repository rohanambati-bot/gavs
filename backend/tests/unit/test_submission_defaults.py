"""The submission must stay offline even when unused OpenWA credentials exist."""

from fastapi.testclient import TestClient

from app.config import Settings
from app.context import build_context
from app.integrations.whatsapp import OutboundMessage, SimulatorWhatsApp
from app.main import create_app


def test_demo_defaults_to_simulator_even_with_openwa_credentials(settings, monkeypatch):
    monkeypatch.delenv("WHATSAPP_PROVIDER", raising=False)
    values = settings.model_dump(exclude={"whatsapp_provider"})
    values.update(openwa_api_key="unused-test-key",
                  openwa_session_id="0aa15c15-4069-4a2a-8546-ac9d2092b42a",
                  openwa_webhook_secret="unused-test-webhook-secret-0000000000")
    demo = Settings(_env_file=None, **values)
    ctx = build_context(demo)
    assert demo.whatsapp_provider == "simulator"
    assert isinstance(ctx.whatsapp, SimulatorWhatsApp)
    result = ctx.whatsapp.send(OutboundMessage("+999000000001", "Synthetic receipt"), window_open=False)
    assert result.status == "sent" and result.provider_message_id.startswith("sim_")
    with TestClient(create_app(demo, ctx=ctx)) as client:
        assert client.get("/api/health").json()["whatsapp"] == "simulator"
        assert client.post("/api/whatsapp/openwa/webhook", json={}).status_code == 404
