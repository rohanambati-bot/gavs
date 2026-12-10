import io
import wave

import pytest

from app.integrations import lyzr_dictation as d
from app.integrations.sarvam import SpeechUnavailable


def wav(frames=480):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as audio:
        audio.setparams((1, 2, d.RATE, 0, "NONE", ""))
        audio.writeframes(bytes(frames * 2))
    return buf.getvalue()


def test_dictation_validates_before_provider(owner, anon, app_ctx, monkeypatch):
    path = "/api/voice/dictate"
    files = {"audio": ("job.wav", wav(), "audio/wav")}
    assert anon.post(path, data={"language": "en"}, files=files).status_code == 401
    assert owner.post(path, data={"language": "en"}, files=files).status_code == 503
    app_ctx.settings.lyzr_dictation_enabled = True
    app_ctx.settings.lyzr_api_key = "test-key"
    assert owner.post(path, data={"language": "xx"}, files=files).status_code == 422
    assert owner.post(path, data={"language": "en"}, files={"audio": b"invalid"}).status_code == 422
    assert owner.post(path, data={"language": "en"}, files={"audio": wav()[:-2]}).status_code == 422
    assert owner.post(path, data={"language": "en"}, files={"audio": bytes(d.MAX_BYTES+1)}).status_code == 413

    async def transcribe(ctx, pcm, language):
        assert pcm == bytes(960) and language == "en"
        return "ten grams"

    monkeypatch.setattr(d, "transcribe", transcribe)
    assert owner.post(path, data={"language": "en"}, files=files).json() == {"text": "ten grams", "language": "en"}


def test_dictation_daily_budget(ctx):
    ctx.settings.lyzr_dictation_daily_cap = 1
    d.reserve(ctx)
    with pytest.raises(SpeechUnavailable):
        d.reserve(ctx)


def test_dictation_excludes_agent_replies():
    transcript = {"chatHistory": [
        {"type": "message", "role": "user", "content": ["ten grams"]},
        {"type": "message", "role": "assistant", "content": ["twenty grams"]},
    ]}
    assert d.spoken_text(transcript) == "ten grams"
