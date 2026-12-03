"""Sarvam speech: speech-to-text (Saaras) and text-to-speech (Bulbul) over REST.

Model names are read from config because they change often; re-check them on build day.
"""

from __future__ import annotations

import base64
import logging
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import delete, insert, select

from app.config import Settings
from app.db import app_settings, write_begin

log = logging.getLogger(__name__)

LANG_CODES = {"hi": "hi-IN", "en": "en-IN", "bn": "bn-IN", "kn": "kn-IN", "ta": "ta-IN", "te": "te-IN",
              "mr": "mr-IN", "gu": "gu-IN"}


class SpeechUnavailable(RuntimeError):
    """Raised when speech is not configured or the provider failed; callers fall back gracefully."""


class CharMeter:
    """Characters sent to Sarvam text-to-speech, counted in app_settings: one counter per day, one lifetime."""

    def __init__(self, engine, settings: Settings):
        self.engine, self.s = engine, settings

    def _keys(self) -> tuple[str, str]:
        day = datetime.now(ZoneInfo(self.s.timezone)).date().isoformat()
        return f"sarvam_chars:{day}", "sarvam_chars:total"

    def used(self) -> tuple[int, int]:
        day_key, total_key = self._keys()
        with self.engine.connect() as conn:
            rows = dict(conn.execute(select(app_settings.c.key, app_settings.c.value)
                                     .where(app_settings.c.key.in_((day_key, total_key)))).all())
        return int(rows.get(day_key, 0)), int(rows.get(total_key, 0))

    def left(self) -> tuple[int, int]:
        day, total = self.used()
        return max(self.s.sarvam_daily_char_cap - day, 0), max(self.s.sarvam_total_char_cap - total, 0)

    def reserve(self, chars: int) -> None:
        """Count `chars` before the request is sent (a failed request may still be billed); refuse past a cap."""
        day_key, total_key = self._keys()
        with write_begin(self.engine) as conn:  # one writer at a time, so two calls cannot both squeeze under
            rows = dict(conn.execute(select(app_settings.c.key, app_settings.c.value)
                                     .where(app_settings.c.key.in_((day_key, total_key)))).all())
            day, total = int(rows.get(day_key, 0)), int(rows.get(total_key, 0))
            if day + chars > self.s.sarvam_daily_char_cap or total + chars > self.s.sarvam_total_char_cap:
                raise SpeechUnavailable("text-to-speech spend cap reached")
            for key, value in ((day_key, day + chars), (total_key, total + chars)):
                conn.execute(delete(app_settings).where(app_settings.c.key == key))
                conn.execute(insert(app_settings).values(key=key, value=value))


@dataclass
class Transcript:
    text: str
    language: str | None


class SarvamClient:
    def __init__(self, settings: Settings, http: httpx.Client | None = None, meter: CharMeter | None = None):
        self.s = settings
        self.http = http or httpx.Client(timeout=settings.sarvam_timeout_s)
        self.meter = meter  # None = uncapped (tests that build the client directly)

    @property
    def enabled(self) -> bool:
        return bool(self.s.sarvam_api_key)

    def _headers(self) -> dict[str, str]:
        return {"api-subscription-key": self.s.sarvam_api_key or ""}

    def transcribe(self, audio: bytes, content_type: str, *, language: str | None = None) -> Transcript:
        if not self.enabled:
            raise SpeechUnavailable("speech-to-text is not configured")
        ext = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/wav": "wav", "audio/x-wav": "wav",
               "audio/mpeg": "mp3", "audio/mp4": "m4a"}.get(content_type.split(";")[0], "wav")
        data = {"model": self.s.sarvam_stt_model,
                "language_code": LANG_CODES.get(language or "", "unknown")}
        if self.s.sarvam_stt_mode:
            data["mode"] = self.s.sarvam_stt_mode
        try:
            r = self.http.post(f"{self.s.sarvam_base_url}/speech-to-text", headers=self._headers(), data=data,
                               files={"file": (f"audio.{ext}", audio, content_type.split(";")[0])})
        except httpx.HTTPError as exc:
            raise SpeechUnavailable(f"speech-to-text network error: {exc.__class__.__name__}") from exc
        if r.status_code >= 400:
            log.warning("sarvam stt %s: %s", r.status_code, r.text[:300])
            raise SpeechUnavailable(f"speech-to-text failed ({r.status_code})")
        body = r.json()
        return Transcript(text=(body.get("transcript") or "").strip(), language=body.get("language_code"))

    def transliterate(self, text: str, language: str) -> str:
        """A Latin-script name written in `language`'s script (te, kn, hi), so the voice reads it properly.
        Counted against the same character caps as speech."""
        if not self.enabled:
            raise SpeechUnavailable("transliteration is not configured")
        if self.meter:
            self.meter.reserve(len(text[:200]))
        body = {"input": text[:200], "source_language_code": "en-IN",
                "target_language_code": LANG_CODES.get(language, "hi-IN")}
        try:
            r = self.http.post(f"{self.s.sarvam_base_url}/transliterate", headers=self._headers(), json=body)
        except httpx.HTTPError as exc:
            raise SpeechUnavailable(f"transliteration network error: {exc.__class__.__name__}") from exc
        if r.status_code >= 400:
            raise SpeechUnavailable(f"transliteration failed ({r.status_code})")
        out = (r.json().get("transliterated_text") or "").strip()
        if not out:
            raise SpeechUnavailable("transliteration returned nothing")
        return out

    def synthesize(self, text: str, *, language: str = "hi", sample_rate: int = 22050, pace: float | None = None,
                   pitch: float | None = None, loudness: float | None = None) -> bytes:
        """Returns WAV bytes. pace/pitch/loudness are optional delivery settings (used by the intro videos)."""
        if not self.enabled:
            raise SpeechUnavailable("text-to-speech is not configured")
        if self.meter:
            self.meter.reserve(len(text[:1500]))
        # `language_code` is the documented field: it picks the pronunciation, so Hindi text is never read with
        # an English voice. Unknown languages fall back to Hindi, never to English.
        payload: dict = {"text": text[:1500], "language_code": LANG_CODES.get(language, "hi-IN"),
                         "model": self.s.sarvam_tts_model, "speech_sample_rate": sample_rate}
        speaker = getattr(self.s, f"sarvam_tts_speaker_{language}", None) or self.s.sarvam_tts_speaker
        if speaker:
            payload["speaker"] = speaker
        for name, value in (("pace", pace), ("pitch", pitch), ("loudness", loudness)):
            if value is not None:
                payload[name] = value
        try:
            r = self.http.post(f"{self.s.sarvam_base_url}/text-to-speech", headers=self._headers(), json=payload)
        except httpx.HTTPError as exc:
            raise SpeechUnavailable(f"text-to-speech network error: {exc.__class__.__name__}") from exc
        if r.status_code >= 400:
            log.warning("sarvam tts %s: %s", r.status_code, r.text[:300])
            raise SpeechUnavailable(f"text-to-speech failed ({r.status_code})")
        audios = r.json().get("audios") or []
        if not audios:
            raise SpeechUnavailable("text-to-speech returned no audio")
        return base64.b64decode(audios[0])
