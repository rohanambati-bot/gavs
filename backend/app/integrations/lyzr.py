"""Lyzr Agent Studio over REST: one agent per task, plain chat in, text (or a JSON object) out.

Docs: https://docs.lyzr.ai/enterprise/api/agents/chat. Every request is stateless (a fresh
session id): our database holds the conversation, so nothing depends on Lyzr's memory, and a
retry or a switch to the fallback never sees half a conversation.

Lyzr never calls our tools itself. The call agent asks for a tool in its JSON reply and our code
runs it, scoped to the karigar on the line (see app/agent/policy.py, LyzrPolicy).

Credits are spent per run, so the client counts runs per day and refuses past a cap; the caller
then falls back to Gemini or the rules.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
import uuid
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from app.config import Settings
from app.integrations.gemini import LLMUnavailable

log = logging.getLogger(__name__)

TASKS = ("extract", "note", "call", "chat")
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.I)


def extract_json(text: str) -> dict[str, Any]:
    """The first JSON object in a model reply, tolerating ```json fences and a sentence around it."""
    s = _FENCE.sub("", (text or "").strip())
    start = s.find("{")
    if start < 0:
        raise LLMUnavailable("no JSON object in the reply")
    try:  # the first complete object; anything after it (a second object, a sentence) is ignored
        out, _ = json.JSONDecoder().raw_decode(s[start:])
    except json.JSONDecodeError as exc:
        raise LLMUnavailable("invalid JSON in the reply") from exc
    if not isinstance(out, dict):
        raise LLMUnavailable("reply JSON is not an object")
    return out


class LyzrClient:
    def __init__(self, settings: Settings, http: httpx.Client | None = None):
        self.s = settings
        self.http = http or httpx.Client(timeout=settings.lyzr_timeout_s)
        self._saved: dict[str, str] = {}
        self._lock = threading.Lock()
        self._day: date | None = None
        self.runs_today = 0
        self.last_error: str | None = None
        self.last_latency_ms: int | None = None

    # ------------------------------------------------------------------ config

    @property
    def configured(self) -> bool:
        return bool(self.s.lyzr_api_key)

    def set_saved_agents(self, ids: dict[str, str] | None) -> None:
        self._saved = {k: v for k, v in (ids or {}).items() if k in TASKS and isinstance(v, str) and v}

    def agent_id(self, task: str) -> str | None:
        return getattr(self.s, f"lyzr_agent_{task}", None) or self._saved.get(task)

    def ready(self, task: str) -> bool:
        return self.configured and bool(self.agent_id(task))

    def status(self) -> dict[str, Any]:
        self._roll_day()
        return {"configured": self.configured, "agents": {t: bool(self.agent_id(t)) for t in TASKS},
                "model": self.s.lyzr_model, "runs_today": self.runs_today, "daily_cap": self.s.lyzr_daily_run_cap,
                "last_error": self.last_error, "last_latency_ms": self.last_latency_ms}

    # ------------------------------------------------------------------ budget

    def _today(self) -> date:
        return datetime.now(ZoneInfo(self.s.timezone)).date()

    def _roll_day(self) -> None:
        today = self._today()
        if self._day != today:
            self._day, self.runs_today = today, 0

    def _spend(self) -> None:
        with self._lock:
            self._roll_day()
            if self.runs_today >= self.s.lyzr_daily_run_cap:
                raise LLMUnavailable("Lyzr daily run cap reached")
            self.runs_today += 1

    # ------------------------------------------------------------------ calls

    def _headers(self) -> dict[str, str]:
        return {"x-api-key": self.s.lyzr_api_key or "", "Content-Type": "application/json",
                "accept": "application/json"}

    def chat(self, task: str, message: str, *, user_id: str = "har-gram-hisab", session_id: str | None = None) -> str:
        agent = self.agent_id(task)
        if not self.configured or not agent:
            raise LLMUnavailable(f"Lyzr agent for {task} is not set up")
        self._spend()
        body = {"user_id": user_id, "agent_id": agent, "session_id": session_id or f"{agent}-{uuid.uuid4().hex[:12]}",
                "message": message}
        t0 = time.monotonic()
        try:
            r = self.http.post(f"{self.s.lyzr_base_url}/v3/inference/chat/", headers=self._headers(), json=body)
        except httpx.TimeoutException as exc:
            self._fail("timeout")
            raise LLMUnavailable("Lyzr timed out") from exc
        except httpx.HTTPError as exc:
            self._fail(f"network: {exc.__class__.__name__}")
            raise LLMUnavailable("Lyzr unreachable") from exc
        self.last_latency_ms = int((time.monotonic() - t0) * 1000)
        if r.status_code >= 400:
            reason = {401: "key rejected", 403: "key rejected", 402: "out of credits", 429: "rate limited"} \
                .get(r.status_code, f"HTTP {r.status_code}")
            if r.status_code < 500 and re.search(r"credit|balance|quota", r.text, re.I):
                reason = "out of credits"
            self._fail(reason)
            log.warning("lyzr %s %s: %s", task, r.status_code, r.text[:300])
            raise LLMUnavailable(f"Lyzr {reason}")
        try:
            data = r.json()
        except ValueError as exc:
            self._fail("non-JSON response")
            raise LLMUnavailable("Lyzr returned non-JSON") from exc
        text = data.get("response") if isinstance(data, dict) else None
        if isinstance(text, dict):  # an agent with structured output may return the object itself
            text = json.dumps(text, ensure_ascii=False)
        if not isinstance(text, str) or not text.strip():
            self._fail("empty response")
            raise LLMUnavailable("Lyzr returned no text")
        self.last_error = None
        return text.strip()

    def chat_json(self, task: str, message: str, **kw) -> dict[str, Any]:
        text = self.chat(task, message, **kw)
        try:
            return extract_json(text)
        except LLMUnavailable:
            log.warning("lyzr %s reply was not usable JSON: %r", task, text[:400])
            raise

    def _fail(self, reason: str) -> None:
        self.last_error = reason

    # ------------------------------------------------------------------ setup

    def create_agent(self, spec: dict[str, Any]) -> str:
        if not self.configured:
            raise LLMUnavailable("LYZR_API_KEY is not set")
        body = {"provider_id": self.s.lyzr_provider_id, "llm_credential_id": self.s.lyzr_credential_id,
                "model": self.s.lyzr_model, "temperature": 0, "top_p": 1, "features": [], "tools": [],
                "store_messages": False, "file_output": False, **spec}
        r = self.http.post(f"{self.s.lyzr_base_url}/v3/agents/", headers=self._headers(), json=body)
        if r.status_code >= 400:
            raise LLMUnavailable(f"creating the agent failed: HTTP {r.status_code} {r.text[:300]}")
        agent_id = (r.json() or {}).get("agent_id")
        if not agent_id:
            raise LLMUnavailable(f"no agent_id in the reply: {r.text[:300]}")
        return str(agent_id)
