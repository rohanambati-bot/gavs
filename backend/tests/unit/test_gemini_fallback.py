"""A bad moment at Gemini (429, 5xx, timeout) costs one quick retry, then a second model, then the next policy."""

from __future__ import annotations

import logging

import httpx
import pytest

from app.context import build_context
from app.integrations import gemini as gem
from app.integrations.gemini import GeminiClient, LLMUnavailable
from tests.conftest import make_settings

OK = {"candidates": [{"content": {"parts": [{"text": "{\"say\": \"hi\"}"}]}}]}


def client(tmp_path, plan, **settings):
    """A client whose server plays `plan`: a status code, or an exception, per request. Returns (client, urls)."""
    ctx = build_context(make_settings(tmp_path, gemini_api_key="SECRETKEY123", gemini_daily_cap=50, **settings))
    urls, it = [], iter(plan)

    def handler(request):
        urls.append(request.url.path)
        step = next(it)
        if isinstance(step, Exception):
            raise step
        return httpx.Response(step, json=OK if step == 200 else {"error": "SECRETBODY"})

    g = GeminiClient(ctx.settings, httpx.Client(transport=httpx.MockTransport(handler)), meter=ctx.gemini.meter)
    return g, urls, ctx.gemini.meter


def used_model(path):
    return path.split("/models/")[1].split(":")[0]


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    slept = []
    monkeypatch.setattr(gem.time, "sleep", slept.append)
    return slept


def test_a_503_is_retried_once_on_the_same_model_after_a_short_wait(tmp_path, no_waiting):
    g, urls, meter = client(tmp_path, [503, 200], gemini_retry_delay_s=0.8)
    assert g.generate_json("p", {}, model="m-fast") == {"say": "hi"}
    assert [used_model(u) for u in urls] == ["m-fast", "m-fast"] and no_waiting == [0.8] and meter.used() == 2


@pytest.mark.parametrize("first", [503, 500, 429, httpx.ReadTimeout("slow"), httpx.ConnectError("down")])
def test_every_kind_of_bad_moment_is_retried(tmp_path, first):
    g, urls, _ = client(tmp_path, [first, 200])
    assert g.generate_json("p", {}, model="m-fast") == {"say": "hi"} and len(urls) == 2


def test_after_two_failures_the_fallback_model_gets_one_try(tmp_path):
    g, urls, meter = client(tmp_path, [503, 503, 200], gemini_fallback_model="m-light")
    assert g.generate_json("p", {}, model="m-fast") == {"say": "hi"}
    assert [used_model(u) for u in urls] == ["m-fast", "m-fast", "m-light"] and meter.used() == 3


def test_the_fallback_model_defaults_to_the_main_gemini_model_when_that_differs(tmp_path):
    g, urls, _ = client(tmp_path, [503, 503, 200], gemini_model="m-main", gemini_fallback_model=None)
    g.generate_json("p", {}, model="m-fast")
    assert used_model(urls[-1]) == "m-main"


def test_when_every_try_fails_the_turn_goes_to_the_next_policy_with_a_reason_code(tmp_path):
    g, urls, meter = client(tmp_path, [503, 503, 503], gemini_fallback_model="m-light")
    with pytest.raises(LLMUnavailable, match="overloaded_503"):
        g.generate_json("p", {}, model="m-fast")
    assert len(urls) == 3 and meter.used() == 3  # three attempts, no more


def test_no_second_model_is_tried_when_it_would_be_the_same_model(tmp_path):
    g, urls, _ = client(tmp_path, [503, 503, 200], gemini_model="m-fast", gemini_fallback_model=None)
    with pytest.raises(LLMUnavailable):
        g.generate_json("p", {}, model="m-fast")
    assert len(urls) == 2


def test_a_refused_request_is_final_not_retried(tmp_path):
    g, urls, _ = client(tmp_path, [400, 200])
    with pytest.raises(LLMUnavailable, match="400"):
        g.generate_json("p", {}, model="m-fast")
    assert len(urls) == 1


def test_the_daily_cap_stops_the_ladder_midway(tmp_path):
    g, urls, meter = client(tmp_path, [503, 503, 200], gemini_fallback_model="m-light")
    g.s.gemini_daily_cap = 2
    with pytest.raises(LLMUnavailable, match="cap"):
        g.generate_json("p", {}, model="m-fast")
    assert len(urls) == 2 and meter.used() == 2  # the third request was never sent


def test_only_reason_codes_are_logged_never_a_body_a_key_or_a_url(tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    g, _, _ = client(tmp_path, [503, 429, 503])
    with pytest.raises(LLMUnavailable):
        g.generate_json("a secret prompt about Ramesh", {}, model="m-fast")
    text = "\n".join(r.getMessage() for r in caplog.records if r.name.startswith("app"))
    assert "reason=overloaded_503" in text
    for forbidden in ("SECRETBODY", "SECRETKEY123", "secret prompt", "Ramesh", "generateContent"):
        assert forbidden not in text


def test_a_second_api_key_still_takes_over_straight_away_on_a_429(tmp_path):
    ctx = build_context(make_settings(tmp_path, gemini_api_key="A" * 12, gemini_api_key_secondary="B" * 12))
    seen = []

    def handler(request):
        seen.append(request.headers["x-goog-api-key"][0])
        return httpx.Response(429 if len(seen) == 1 else 200, json=OK)

    g = GeminiClient(ctx.settings, httpx.Client(transport=httpx.MockTransport(handler)), meter=ctx.gemini.meter)
    g.generate_json("p", {}, model="m")
    assert seen == ["A", "B"]  # no waiting, no model switch: the other key had room


def test_startup_warns_when_the_backup_model_is_the_same_as_the_one_in_use_or_missing(tmp_path):
    ok = make_settings(tmp_path, gemini_api_key="k" * 12)
    assert ok.gemini_fallback_model not in (ok.gemini_fast_model, ok.gemini_model) and ok.gemini_ladder_warnings() == []
    same = make_settings(tmp_path, gemini_api_key="k" * 12, gemini_fallback_model=ok.gemini_fast_model)
    assert any("GEMINI_FAST_MODEL" in w for w in same.gemini_ladder_warnings())
    assert any("empty" in w for w in make_settings(tmp_path, gemini_api_key="k" * 12,
                                                    gemini_fallback_model=None).gemini_ladder_warnings())
    assert make_settings(tmp_path, gemini_api_key=None).gemini_ladder_warnings() == []  # Gemini off: nothing to warn about


def test_the_client_remembers_which_model_answered_for_the_call_trace(tmp_path):
    g, _, _ = client(tmp_path, [200, 503, 200, 503, 503, 200], gemini_fallback_model="m-light")
    g.reset_paths()
    g.generate_json("p", {}, model="m-fast")
    assert g.paths() == ["primary"]
    g.reset_paths()
    g.generate_json("p", {}, model="m-fast")
    assert g.paths() == ["retry"]
    g.reset_paths()
    g.generate_json("p", {}, model="m-fast")
    assert g.paths() == ["fallback_model"]
