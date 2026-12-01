"""One door to the language models: Lyzr first, Gemini second, and the caller's own rules last.

Services ask for a task ("extract", "note", "chat") and get a dict or a string, or LLMUnavailable
when no model could answer. They then check the answer in code; no model output is trusted as is.
`last_provider` says which model answered on this thread (shown in the UI and saved with results).
"""

from __future__ import annotations

import json
import logging
import threading
from typing import Any

from app.integrations.gemini import GeminiClient, LLMUnavailable
from app.integrations.lyzr import LyzrClient

log = logging.getLogger(__name__)


def _keys(schema: dict) -> str:
    props = schema.get("properties", {})
    parts = []
    for name, p in props.items():
        kind = {"STRING": "string", "INTEGER": "integer", "BOOLEAN": "true/false", "NUMBER": "number"} \
            .get(p.get("type", ""), "value")
        if p.get("enum"):
            kind = " | ".join(json.dumps(e) for e in p["enum"])
        if p.get("nullable"):
            kind += " or null"
        hint = f" ({p['description']})" if p.get("description") else ""
        parts.append(f'  "{name}": {kind}{hint}')
    return "{\n" + ",\n".join(parts) + "\n}"


class AI:
    def __init__(self, lyzr: LyzrClient, gemini: GeminiClient):
        self.lyzr = lyzr
        self.gemini = gemini
        self._local = threading.local()

    @property
    def last_provider(self) -> str | None:
        return getattr(self._local, "provider", None)

    def _answered(self, provider: str) -> None:
        self._local.provider = provider

    def available(self, task: str) -> bool:
        return self.lyzr.ready(task) or self.gemini.enabled

    def provider_for(self, task: str) -> str | None:
        return "lyzr" if self.lyzr.ready(task) else "gemini" if self.gemini.enabled else None

    def generate_json(self, task: str, prompt: str, schema: dict, *, system: str,
                      model: str | None = None) -> dict[str, Any]:
        self._local.provider = None
        errors: list[str] = []
        if self.lyzr.ready(task):
            message = (f"RULES:\n{system}\n\nINPUT:\n{prompt}\n\n"
                       f"Reply with ONLY one JSON object with exactly these keys:\n{_keys(schema)}")
            try:
                out = self.lyzr.chat_json(task, message)
                self._answered("lyzr")
                return out
            except LLMUnavailable as exc:
                errors.append(str(exc))
                log.info("lyzr %s failed, trying gemini: %s", task, exc)
        if self.gemini.enabled:
            out = self.gemini.generate_json(prompt, schema, system=system, model=model)
            self._answered("gemini")
            return out
        raise LLMUnavailable("; ".join(errors) or "no AI configured")

    def generate_text(self, task: str, prompt: str, *, system: str, temperature: float = 0.2,
                      max_tokens: int = 300) -> str:
        self._local.provider = None
        errors: list[str] = []
        if self.lyzr.ready(task):
            try:
                out = self.lyzr.chat(task, f"RULES:\n{system}\n\nINPUT:\n{prompt}\n\nReply with the text only.")
                self._answered("lyzr")
                return out
            except LLMUnavailable as exc:
                errors.append(str(exc))
                log.info("lyzr %s failed, trying gemini: %s", task, exc)
        if self.gemini.enabled:
            out = self.gemini.generate_text(prompt, system=system, temperature=temperature, max_tokens=max_tokens)
            self._answered("gemini")
            return out
        raise LLMUnavailable("; ".join(errors) or "no AI configured")
