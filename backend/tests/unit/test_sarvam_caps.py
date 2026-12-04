"""Sarvam text-to-speech spend caps: counted in the database, enforced before any request is sent."""

from __future__ import annotations

import base64

import httpx
import pytest

from app.context import build_context
from app.helpline.prompts import get_audio, static_keys
from app.integrations.sarvam import SarvamClient, SpeechUnavailable
from app.seed import seed_demo, wipe
from tests.conftest import make_settings


def wav_b64() -> str:
    import io
    import wave

    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(bytes(1600))
    return base64.b64encode(buf.getvalue()).decode()


@pytest.fixture
def capped(tmp_path):
    """A context with a fake Sarvam server that records every request it receives."""
    ctx = build_context(make_settings(tmp_path, sarvam_api_key="k" * 12, sarvam_daily_char_cap=100,
                                      sarvam_total_char_cap=150))
    sent = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request.content)
        return httpx.Response(200, json={"audios": [wav_b64()]})

    ctx.sarvam = SarvamClient(ctx.settings, httpx.Client(transport=httpx.MockTransport(handler)),
                              meter=ctx.sarvam.meter)
    ctx.sent = sent
    return ctx


def test_characters_are_counted_and_the_daily_cap_blocks_before_any_request(capped):
    capped.sarvam.synthesize("a" * 60)
    assert capped.sarvam.meter.used() == (60, 60) and capped.sarvam.meter.left() == (40, 90)
    with pytest.raises(SpeechUnavailable, match="cap"):
        capped.sarvam.synthesize("b" * 41)  # 60 + 41 > 100
    assert len(capped.sent) == 1 and capped.sarvam.meter.used() == (60, 60)  # nothing sent, nothing counted
    capped.sarvam.synthesize("c" * 40)
    assert capped.sarvam.meter.left() == (0, 50)


def test_the_total_cap_holds_across_days(capped, monkeypatch):
    meter = capped.sarvam.meter
    capped.sarvam.synthesize("a" * 100)
    monkeypatch.setattr(meter, "_keys", lambda: ("sarvam_chars:next-day", "sarvam_chars:total"))
    assert meter.left() == (100, 50)  # a new day refills the daily budget, not the lifetime one
    with pytest.raises(SpeechUnavailable):
        capped.sarvam.synthesize("b" * 60)  # daily is fine (60 <= 100), the lifetime cap of 150 is not
    capped.sarvam.synthesize("b" * 50)
    assert meter.left() == (50, 0)


def test_past_a_cap_the_prompt_comes_from_the_cache_then_gives_up_so_the_caller_falls_back_to_text(capped):
    capped.settings.sarvam_daily_char_cap = 0  # the budget is spent
    key = static_keys("en")[0]
    assert get_audio(capped, key, None, "en") is None and capped.sent == []  # not cached, capped: None -> text
    capped.settings.sarvam_daily_char_cap = 100_000
    capped.settings.sarvam_total_char_cap = 100_000
    audio = get_audio(capped, key, None, "en")
    assert audio and len(capped.sent) == 1
    capped.settings.sarvam_daily_char_cap = 0
    assert get_audio(capped, key, None, "en") == audio and len(capped.sent) == 1  # cached audio still plays


def test_a_demo_reset_does_not_refill_the_budget(capped):
    seed_demo(capped, demo_pins=False, second_shop=False)
    capped.sarvam.synthesize("a" * 30)
    wipe(capped)
    assert capped.sarvam.meter.used() == (30, 30)
