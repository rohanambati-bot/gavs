"""The Gemini call brain: the agent's conversation after the karigar has passed language, name and PIN.

Code decides everything deterministic (greeting, language, identity, PIN, lockout, who may hear what). This
module only chooses the next sentence and at most one tool, as structured JSON, and then CODE checks it:
shape, allowed tool and arguments, language and script, and "every number must already be in the data".
An unusable answer is retried once; after that, or on a timeout, an error or the daily cap, the turn goes to the
next policy in the chain (Lyzr, then the script). Nothing here can change a weight, an amount or an approval:
the tools it may ask for are the same notes, proposals and callbacks as before, run by our code."""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.agent import script as S
from app.agent.policy import GOALS, Facts, LyzrPolicy, Reply, ScriptedPolicy
from app.agent.tools import DECLARATIONS, OUTCOMES, ToolBox, ToolError
from app.domain.grounding import grounded
from app.domain.job import Status
from app.domain.units import format_paise
from app.integrations.gemini import GeminiClient, LLMUnavailable

log = logging.getLogger(__name__)

PROMPT_FILE = Path(__file__).parent / "prompts" / "call_agent.md"
LANG_NAMES = {"en": "English", "hi": "Hindi", "te": "Telugu", "kn": "Kannada"}
TOOLS = [d for d in DECLARATIONS if d["name"] != "end_call"]
REQUIRED_ARGS = {"propose_due_date": ("date", "reason"), "report_problem": ("kind", "text"), "log_note": ("text",),
                 "change_language": ("lang",)}
ARG_TYPES: dict[str, type] = {"job_no": int, "date": str, "reason": str, "text": str, "kind": str, "lang": str}
MAX_SAY = 400

# The shape Gemini must answer in (its structured-output schema); code validates it again below.
OUT_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "say": {"type": "STRING"},
        "tool": {"type": "STRING", "nullable": True},
        "args": {"type": "OBJECT", "properties": {
            "job_no": {"type": "INTEGER", "nullable": True}, "date": {"type": "STRING", "nullable": True},
            "reason": {"type": "STRING", "nullable": True}, "text": {"type": "STRING", "nullable": True},
            "kind": {"type": "STRING", "nullable": True}}},
        "end_outcome": {"type": "STRING", "nullable": True},
    },
    "required": ["say", "tool", "end_outcome"],
}

_INDIC_DIGITS = re.compile("[०-९౦-౯೦-೯]")
_SCRIPTS = {"hi": "ऀ-ॿ", "te": "ఀ-౿", "kn": "ಀ-೿"}
_OTHER_INDIC = "؀-ۿঀ-৿਀-௿ഀ-෿฀-࿿぀-鿿"


class BadOutput(ValueError):
    """The model answered, but not in a form we will use."""


@lru_cache
def master_prompt() -> tuple[int, str]:
    """(version, text) of backend/app/agent/prompts/call_agent.md, read once."""
    text = PROMPT_FILE.read_text(encoding="utf-8")
    m = re.match(r"<!--\s*version:\s*(\d+)\s*-->", text)
    return (int(m.group(1)) if m else 0), text


# ------------------------------------------------------------------ what the model is told


def karigar_history(ctx, karigar_id: str) -> dict[str, Any]:
    """On-time share, average real loss against the agreed wastage, and what he is owed: from the record only."""
    from sqlalchemy import select

    from app.db import jobs
    from app.services.views import karigar_dues

    with ctx.engine.connect() as conn:
        states = [s for (s,) in conn.execute(select(jobs.c.state).where(jobs.c.karigar_id == karigar_id))]
        dues = karigar_dues(conn, karigar_id)
    done = [s for s in states if s.get("returned_at") and s.get("original_due_date")]
    on_time = [s for s in done if s["returned_at"][:10] <= s["original_due_date"]]
    losses = [s["loss"] for s in states if s.get("loss") and s["loss"].get("issued_mg")
              and s["status"] in (Status.SETTLED, Status.PAID, Status.LOSS_CHECKED)]
    out: dict[str, Any] = {"jobs_finished": len(done)}
    if done:
        out["on_time_percent"] = round(100 * len(on_time) / len(done))
    if losses:
        out["average_loss_percent"] = round(sum(100 * x["actual_loss_mg"] / x["issued_mg"] for x in losses)
                                            / len(losses), 1)
        out["average_agreed_wastage_percent"] = round(sum(x["wastage_bp"] / 100 for x in losses) / len(losses), 1)
    out["dues_rupees"] = format_paise(dues["total_paise"]).removeprefix("₹")
    out["dues_per_job"] = [{"job_no": x["job_no"], "rupees": format_paise(x["owed_paise"]).removeprefix("₹")}
                           for x in dues["lines"]]
    return out


def build_context(ctx, karigar_id: str, f: Facts) -> dict[str, Any]:
    """The DATA slot of the master prompt. Every number the agent may say is in here or in a tool result."""
    now = ctx.clock.local_now()
    return {"shop": f.shop, "karigar": f.name, "language": f.lang, "language_name": LANG_NAMES.get(f.lang, f.lang),
            "today_ist": f"{now.date().isoformat()} ({now.strftime('%A')})", "job": f.job,
            "karigar_history": karigar_history(ctx, karigar_id)}


def render_system(context: dict[str, Any], purpose: str, decls: list[dict] = TOOLS) -> str:
    def args_of(t: dict) -> str:
        return ", ".join(t.get("parameters", {}).get("properties", {})) or "no arguments"

    tools = "\n".join(f"- `{t['name']}` ({args_of(t)}): {t['description']}" for t in decls)
    return (master_prompt()[1].replace("<<TOOLS>>", tools)
            .replace("<<DATA>>", json.dumps(context, ensure_ascii=False, indent=1))
            .replace("<<GOAL>>", GOALS[purpose]))


# ------------------------------------------------------------------ what we accept back


def script_ok(text: str, lang: str) -> bool:
    """Hindi, Telugu and Kannada replies stay in their own script; English has no Indic letters; no Indic digits."""
    if _INDIC_DIGITS.search(text) or re.search(f"[{_OTHER_INDIC}]", text):
        return False
    if lang == "en":
        return not re.search("[ऀ-೿]", text)
    foreign = "".join(r for k, r in _SCRIPTS.items() if k != lang)
    return not re.search(f"[{foreign}]", text)


@dataclass(frozen=True)
class BrainOut:
    say: str
    tool: str | None
    args: dict[str, Any]
    end_outcome: str | None
    extra: dict[str, Any] | None = None  # subclass fields (e.g. the demo's captions), checked by that subclass


def validate(raw: Any, *, lang: str, corpus: str, decls: list[dict] = TOOLS) -> BrainOut:
    """The shape, the tool and its arguments, the outcome, the language and script, and the grounding rule."""
    if not isinstance(raw, dict) or not isinstance(raw.get("say"), str):
        raise BadOutput("not an object with a `say` string")
    say = raw["say"].strip()
    # Reject malformed model JSON before truthiness, set membership or dict operations.
    for field in ("tool", "end_outcome"):
        if raw.get(field) is not None and not isinstance(raw[field], str):
            raise BadOutput(f"{field} must be a string or null")
    if raw.get("args") is not None and not isinstance(raw["args"], dict):
        raise BadOutput("args must be an object")
    tool = raw.get("tool") or None
    end = raw.get("end_outcome") or None
    if tool is not None and tool not in {t["name"] for t in decls}:
        raise BadOutput(f"unknown tool {str(tool)[:30]!r}")
    if end is not None and end not in OUTCOMES:
        raise BadOutput(f"unknown outcome {str(end)[:30]!r}")
    if tool and end:
        raise BadOutput("a tool and an outcome in one reply")
    args = {k: v for k, v in (raw.get("args") or {}).items() if v is not None}
    for k, v in args.items():
        if k not in ARG_TYPES or not isinstance(v, ARG_TYPES[k]) or isinstance(v, bool):
            raise BadOutput(f"bad argument {k!r}")
    missing = [a for a in REQUIRED_ARGS.get(tool or "", ()) if not args.get(a)]
    if missing:
        raise BadOutput(f"{tool} needs {', '.join('args.' + m for m in missing)}")
    if tool == "propose_due_date" and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args["date"]):
        raise BadOutput("args.date must be written YYYY-MM-DD")
    if len(say) > MAX_SAY:
        raise BadOutput("reply too long")
    if not tool and not say:
        raise BadOutput("empty reply")
    if say and not script_ok(say, lang):
        raise BadOutput("wrong script or digits")
    if say and not grounded(say, corpus):
        raise BadOutput("a number that is not in the data")
    return BrainOut(say, tool, args, end, {k: v for k, v in raw.items() if k not in OUT_SCHEMA["properties"]})


# ------------------------------------------------------------------ the policy


@dataclass
class BrainPolicy:
    """Gemini picks the next sentence and tool; if it cannot, the turn goes to `fallback` (Lyzr, then the script)."""

    client: GeminiClient
    fallback: Any
    model: str | None = None
    name: str = "gemini"
    max_tool_rounds: int = 4
    schema = OUT_SCHEMA
    decls = TOOLS
    last: BrainOut | None = None  # the answer that produced the reply this turn (for subclasses)

    def opening(self, st: dict, f: Facts, tools: ToolBox) -> Reply:
        # The opening line is fixed text (and can be pre-generated as audio): no model round trip before "hello".
        context = build_context(tools.ctx, tools.karigar_id, f)
        st["brain_context"], st["purpose"] = context, f.purpose
        st["corpus"] = json.dumps(context, ensure_ascii=False)
        reply = ScriptedPolicy().opening(st, f, tools)
        st["history"] = [{"who": "agent", "text": " ".join(reply.lines)}]
        return reply

    def _info(self, st: dict, via: str, started: float, errors: list[str] | None = None) -> None:
        """What answered this turn, for the call trace: gemini | fallback_model | lyzr | script | owner."""
        st["turn_info"] = {"via": via, "ms": int((time.monotonic() - started) * 1000), "errors": errors or []}

    def respond(self, st: dict, f: Facts, text: str, tools: ToolBox) -> Reply:
        started = time.monotonic()
        if st.get("degraded"):  # the fallback already gave up on its model: stay on the script
            return self.fallback.respond(st, f, text, tools)
        if "brain_context" not in st:  # an earlier policy may have handled the opening
            st["brain_context"] = build_context(tools.ctx, tools.karigar_id, f)
            st["corpus"] = st.get("corpus", "") + " " + json.dumps(st["brain_context"], ensure_ascii=False)
        history: list[dict] = st.setdefault("history", [])
        mark = len(history)
        history.append({"who": "karigar", "text": text})
        getattr(self.client, "reset_paths", lambda: None)()
        try:
            reply = self._turn(st, f, tools, history, text)
            paths = getattr(self.client, "paths", lambda: [])()
            self._info(st, "fallback_model" if "fallback_model" in paths else self.name, started)
            return reply
        except LLMUnavailable as exc:
            log.warning("call %s: %s turn failed after %d ms (%s); next in the chain", tools.call_id, self.name,
                        int((time.monotonic() - started) * 1000), str(exc)[:40])  # a status or reason, no body
            earlier = sum(1 for h in history[:mark] if h["who"] == "karigar")
            del history[mark:]  # the next policy starts from the same point
            st["brain_fallbacks"] = st.get("brain_fallbacks", 0) + 1
            st.setdefault("brain_errors", []).append(str(exc)[:80])  # for the evaluation report
            if earlier and isinstance(self.fallback, ScriptedPolicy):
                # The script does not know what was said so far (a date read back, a problem described) and would
                # misread a bare "yes". Past the first turn it hands over to the owner instead of guessing.
                tools.request_callback()
                note = "The assistant could not continue; the owner is asked to call back."
                self._info(st, "owner", started, [st["brain_errors"][-1]])
                return Reply([S.line(f.lang, "callback")], ("callback_requested", note))
            reply = self.fallback.respond(st, f, text, tools)
            if "turn_info" not in st:  # a fallback brain records what answered; keep that
                self._info(st, "lyzr" if isinstance(self.fallback, LyzrPolicy) else "script", started,
                           [st["brain_errors"][-1]])
            return reply

    def _turn(self, st: dict, f: Facts, tools: ToolBox, history: list[dict], heard: str) -> Reply:
        corpus = st.get("corpus", "") + " " + heard
        results: list[dict] = []
        for _ in range(self.max_tool_rounds):
            out = self._ask(st, f, history, results, corpus)
            if out.tool:
                try:
                    result = self._tool(st, tools, out)
                except ToolError as exc:
                    result = {"error": str(exc)}
                except (TypeError, ValueError) as exc:
                    result = {"error": f"bad arguments: {exc}"}
                corpus += " " + json.dumps(result, ensure_ascii=False)
                results.append({"tool": out.tool, "args": out.args, "result": result})
                if self._speak_with_tool(out, result):  # one request instead of two
                    self.last = out
                    history.append({"who": "agent", "text": out.say})
                    st["corpus"] = corpus
                    return Reply([out.say])
                continue
            line = out.say
            self.last = out
            if out.end_outcome:
                line = line or S.line(f.lang, "bye")
                history.append({"who": "agent", "text": line})
                st["corpus"] = corpus
                summary = f"{out.end_outcome}: the karigar said “{heard[:120]}”."
                return Reply([line], (out.end_outcome, summary))
            history.append({"who": "agent", "text": line})
            st["corpus"] = corpus
            return Reply([line])
        raise LLMUnavailable("too many tool rounds")

    def _tool(self, st: dict, tools: ToolBox, out: BrainOut) -> dict:
        return tools.call(out.tool, out.args)

    def _speak_with_tool(self, out: BrainOut, result: dict) -> bool:
        return False

    def _repair(self, raw: Any, st: dict, f: Facts) -> Any:
        return raw

    def _check(self, out: BrainOut) -> None:
        """Extra rules of a subclass; raise BadOutput to have the answer retried."""

    def _ask(self, st: dict, f: Facts, history: list[dict], results: list[dict], corpus: str) -> BrainOut:
        """One request; one retry if the answer is unusable. A timeout, an error or the cap is not retried."""
        system = render_system(st["brain_context"], st.get("purpose", f.purpose), self.decls)
        lang = st.get("voice_language") or f.lang  # a mid-call language switch applies to the very next answer
        prompt = json.dumps({"conversation": history, "tool_results": results}, ensure_ascii=False)
        last = "no answer"
        for _attempt in range(2):
            raw = self._repair(self.client.generate_json(prompt, self.schema, system=system, model=self.model), st, f)
            try:
                out = validate(raw, lang=lang, corpus=corpus, decls=self.decls)
                self._check(out)
                return out
            except BadOutput as exc:
                last = str(exc)
                st.setdefault("brain_rejects", []).append(last)  # for the evaluation report
                log.info("gemini answer rejected: %s", last)
                prompt += f"\n\nYour last reply was rejected ({last}). Reply again with ONLY one valid JSON object."
        raise LLMUnavailable(f"unusable answer twice ({last})")
