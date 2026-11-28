"""Sarvam speech: speech-to-text (Saaras) and text-to-speech (Bulbul) over REST.

Model names are read from config because they change often; re-check them on build day.
"""

from __future__ import annotations

import base64
import logging
from dataclasses import dataclass

import httpx

from app.config import Settings

log = logging.getLogger(__name__)

LANG_CODES = {"hi": "hi-IN", "en": "en-IN", "bn": "bn-IN", "kn": "kn-IN", "ta": "ta-IN", "te": "te-IN",
              "mr": "mr-IN", "gu": "gu-IN"}


class SpeechUnavailable(RuntimeError):
    """Raised when speech is not configured or the provider failed; callers fall back gracefully."""


@dataclass
class Transcript:
    text: str
    language: str | None


class SarvamClient:
    def __init__(self, settings: Settings, http: httpx.Client | None = None):
        self.s = settings
        self.http = http or httpx.Client(timeout=settings.sarvam_timeout_s)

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

    def synthesize(self, text: str, *, language: str = "hi", sample_rate: int = 22050) -> bytes:
        """Returns WAV bytes."""
        if not self.enabled:
            raise SpeechUnavailable("text-to-speech is not configured")
        payload: dict = {"text": text[:1500], "target_language_code": LANG_CODES.get(language, "hi-IN"),
                         "model": self.s.sarvam_tts_model, "speech_sample_rate": sample_rate}
        if self.s.sarvam_tts_speaker:
            payload["speaker"] = self.s.sarvam_tts_speaker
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
