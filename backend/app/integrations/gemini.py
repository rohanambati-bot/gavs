"""Gemini over REST: strict-JSON extraction, short neutral notes, function calling, and vision.

A second API key is used automatically when the first one hits its quota (HTTP 429).
"""

from __future__ import annotations

import base64
import json
import logging
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import text

from app.config import Settings
from app.db import make_engine, write_begin

log = logging.getLogger(__name__)


class LLMUnavailable(RuntimeError):
    pass


@dataclass
class FunctionCall:
    name: str
    args: dict[str, Any]


@dataclass
class ModelTurn:
    text: str = ""
    calls: list[FunctionCall] = field(default_factory=list)
    raw_parts: list[dict] = field(default_factory=list)


class GeminiRetryable(LLMUnavailable):
    """A moment of trouble worth one more try (429, 5xx, timeout): `code` says which, and is all that is logged."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class RequestMeter:
    """Gemini requests per local day. Free-tier use only: past the cap nothing is sent.

    Gemini is called from inside write transactions (the loss note), and SQLite allows one writer at a time, so
    counting in the same file would wait for the very transaction that is waiting for us. On SQLite the count
    lives in a small sidecar file next to the database (`<db>.requests`); on Postgres it is a table in the database."""

    def __init__(self, engine, settings: Settings):
        self.s = settings
        db = engine.url.database if engine.dialect.name == "sqlite" else None
        self.engine = make_engine(f"sqlite:///{db}.requests") if db and db != ":memory:" else engine
        if self.engine.dialect.name == "sqlite":
            with self.engine.begin() as conn:
                conn.execute(text("CREATE TABLE IF NOT EXISTS request_counts "
                                  "(key VARCHAR(60) PRIMARY KEY, n INTEGER NOT NULL)"))

    def _key(self) -> str:
        return f"gemini:{datetime.now(ZoneInfo(self.s.timezone)).date().isoformat()}"

    def used(self) -> int:
        with self.engine.connect() as conn:
            row = conn.execute(text("SELECT n FROM request_counts WHERE key = :k"), {"k": self._key()}).first()
        return int(row[0]) if row else 0

    def reserve(self) -> None:
        cap = self.s.gemini_daily_cap
        if cap <= 0:
            raise LLMUnavailable("Gemini daily request cap reached")
        with write_begin(self.engine) as conn:
            updated = conn.execute(text(
                "INSERT INTO request_counts (key, n) VALUES (:k, 1) "
                "ON CONFLICT (key) DO UPDATE SET n = request_counts.n + 1 WHERE request_counts.n < :cap"
            ), {"k": self._key(), "cap": cap})
            if updated.rowcount != 1:
                raise LLMUnavailable("Gemini daily request cap reached")


class GeminiClient:
    def __init__(self, settings: Settings, http: httpx.Client | None = None, meter: RequestMeter | None = None):
        self.s = settings
        self.http = http or httpx.Client(timeout=settings.gemini_timeout_s)
        self.meter = meter  # None = uncapped (tests that build the client directly)
        self._tl = threading.local()  # which model answered, per thread (a call turn runs in one thread)

    def reset_paths(self) -> None:
        self._tl.paths = []

    def paths(self) -> list[str]:
        """Since reset_paths(): "primary", "retry" or "fallback_model" for each request that got an answer."""
        return list(getattr(self._tl, "paths", []))

    @property
    def enabled(self) -> bool:
        return bool(self.s.gemini_api_key)

    def _post(self, model: str, body: dict) -> dict:
        """One model call that survives a bad moment: on a 429, a 5xx or a timeout it waits ~800 ms and tries the same
        model once more, then tries the fallback model once (a different model has its own capacity). Only a reason
        code per turn is logged. The daily cap and a 4xx are final."""
        if not self.enabled:
            raise LLMUnavailable("Gemini is not configured")
        other = self.s.gemini_fallback_model or self.s.gemini_model
        attempts = [("primary", model), ("retry", model)] + ([("fallback_model", other)] if other != model else [])
        code = "error"
        for n, (path, m) in enumerate(attempts):
            if path == "retry":
                time.sleep(self.s.gemini_retry_delay_s)
            try:
                out = self._post_once(m, body)
                getattr(self._tl, "paths", []).append(path)
                if n:  # WARNING: the app has no log handler, so INFO never reaches the server log
                    log.warning("gemini turn recovered: after=%s via=%s model=%s", code, path, m)
                return out
            except GeminiRetryable as exc:
                if n:
                    log.warning("gemini %s failed: reason=%s model=%s", path, exc.code, m)
                code = exc.code
        log.warning("gemini turn failed: reason=%s", code)
        raise LLMUnavailable(f"Gemini unavailable ({code})")

    def _post_once(self, model: str, body: dict) -> dict:
        keys = [k for k in (self.s.gemini_api_key, self.s.gemini_api_key_secondary) if k]
        last = GeminiRetryable("error")
        for key in keys:  # a second key is tried straight away when the first is out of quota
            if self.meter:
                self.meter.reserve()  # every request counts toward the daily cap, retries included
            try:
                r = self.http.post(f"{self.s.gemini_base_url}/models/{model}:generateContent",
                                   headers={"x-goog-api-key": key}, json=body)
            except httpx.TimeoutException:
                last = GeminiRetryable("timeout")
                continue
            except httpx.HTTPError:
                last = GeminiRetryable("network")
                continue
            if r.status_code == 429:
                last = GeminiRetryable("quota_429")
                continue
            if r.status_code >= 500:
                raise GeminiRetryable(f"overloaded_{r.status_code}")
            if r.status_code >= 400:
                log.warning("gemini request refused: status=%s", r.status_code)
                raise LLMUnavailable(f"Gemini error {r.status_code}")
            return r.json()
        raise last

    @staticmethod
    def _parts(resp: dict) -> list[dict]:
        try:
            return resp["candidates"][0]["content"].get("parts", []) or []
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMUnavailable("Gemini returned no candidate") from exc

    def generate_json(self, prompt: str, schema: dict, *, system: str | None = None,
                      images: list[tuple[bytes, str]] | None = None, model: str | None = None) -> dict:
        parts: list[dict] = [{"inlineData": {"mimeType": mime, "data": base64.b64encode(data).decode()}}
                             for data, mime in (images or [])]
        parts.append({"text": prompt})
        body: dict[str, Any] = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseMimeType": "application/json", "responseSchema": schema,
                                 "temperature": 0},
        }
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        text = "".join(p.get("text", "") for p in self._parts(self._post(model or self.s.gemini_model, body)))
        try:
            out = json.loads(text)
        except json.JSONDecodeError as exc:
            raise LLMUnavailable("Gemini returned invalid JSON") from exc
        if not isinstance(out, dict):
            raise LLMUnavailable("Gemini returned a non-object")
        return out

    def generate_text(self, prompt: str, *, system: str | None = None, model: str | None = None,
                      temperature: float = 0.3, max_tokens: int = 400) -> str:
        body: dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": temperature, "maxOutputTokens": max_tokens},
        }
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        return "".join(p.get("text", "") for p in self._parts(self._post(model or self.s.gemini_model, body))).strip()

    def chat_with_tools(self, *, system: str, contents: list[dict], tools: list[dict],
                        model: str | None = None) -> ModelTurn:
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": contents,
            "tools": [{"functionDeclarations": tools}],
            "toolConfig": {"functionCallingConfig": {"mode": "AUTO"}},
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 300},
        }
        parts = self._parts(self._post(model or self.s.gemini_fast_model, body))
        turn = ModelTurn(raw_parts=parts)
        for p in parts:
            if "functionCall" in p:
                fc = p["functionCall"]
                turn.calls.append(FunctionCall(fc.get("name", ""), fc.get("args") or {}))
            elif "text" in p:
                turn.text += p["text"]
        turn.text = turn.text.strip()
        return turn
