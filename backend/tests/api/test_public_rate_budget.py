"""The offline browser harness can raise its own budget; deployment remains limited."""


def test_default_public_budget_stays_sixty(settings):
    assert settings.public_rate_limit_per_minute == 60


def test_public_budget_override_still_enforces_a_limit(anon, app_ctx):
    app_ctx.settings.public_rate_limit_per_minute = 2
    assert anon.get("/api/p/not-a-real-parchi").status_code == 404
    assert anon.get("/api/p/not-a-real-parchi").status_code == 404
    response = anon.get("/api/p/not-a-real-parchi")
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "rate_limited"
