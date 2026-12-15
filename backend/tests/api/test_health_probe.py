"""Hosting probes and the web client share the same safe health response."""


def test_bare_hosting_probe_and_api_health_are_both_available(client):
    api = client.get("/api/health")
    probe = client.get("/health")
    assert api.status_code == probe.status_code == 200
    assert probe.json() == api.json()
    assert probe.json()["ok"] is True
    assert set(probe.json()) == {"ok", "demo", "whatsapp", "telephony", "speech", "llm", "lyzr"}
    assert probe.headers["x-content-type-options"] == "nosniff"
