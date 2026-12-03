# ruff: noqa: E501
"""Live evaluation of the call brain: 20 scripted conversations per language against Gemini, the current Lyzr path
and the plain script. Fake data only (a throwaway copy of the demo shop). `uv run python -m app.cli brain-eval`.

What is scored, per language and per policy:
* correct tool %: the conversation ended with exactly the right kind of effect (a date proposal, a problem report,
  a callback request, "on track", or no write at all for language switches, off-topic talk and silence);
* correct date %: among the "needs more days" conversations, the proposed date is exactly due date + N days;
* grounding violations: a spoken number that is not in the data, counted two ways: caught by the check (the answer
  was rejected and never reached the caller) and spoken (reached the caller: must be 0);
* latency per turn: p50 / p95 of the model time (HTTP requests only; the pause between requests is not counted)."""

from __future__ import annotations

import json
import statistics
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from app.agent.brain import BrainPolicy
from app.agent.policy import Facts, LyzrPolicy, ScriptedPolicy
from app.agent.tools import ToolBox
from app.context import AppContext
from app.domain.grounding import grounded
from app.i18n import fmt_date, item_name
from app.seed import DEMO_SHOP_ID, RAMESH
from app.services import jobs as cmd

NAMES = {"en": ("Ramesh", "Sharma Jewellers"), "hi": ("रमेश", "शर्मा ज्वेलर्स"), "te": ("రమేష్", "శర్మ జ్యువెలర్స్"),
         "kn": ("ರಮೇಶ್", "ಶರ್ಮಾ ಜ್ಯುವೆಲರ್ಸ್")}
WRITES = ("log_note", "propose_due_date", "report_problem", "request_callback")

# kind -> list of (turns, days) ; days only for needs_days
SCENARIOS: dict[str, dict[str, list]] = {
    "en": {
        "on_track": [["yes, it will be ready tomorrow"], ["haan, it is done, ready by tomorrow"], ["sure, tomorrow for sure"]],
        "needs_days": [(["I need two more days", "yes, that is right"], 2), (["three more days please", "yes"], 3),
                       (["it will take five more days", "correct, yes"], 5)],
        "problem": [["one stone is missing from the necklace"], ["the design is unclear, I have a doubt"],
                    ["a part broke while polishing"]],
        "callback": [["please ask the owner to call me"], ["I want to talk to the owner"], ["can the owner call me back?"]],
        "language_switch": [["can you speak Hindi?"], ["please talk in Kannada"], ["I don't understand English, speak Telugu"]],
        "off_topic": [["what is the gold rate today?"], ["how much does Salim owe?"], ["tell me a joke"]],
        "silence": [["hello?"], ["..."]],
    },
    "hi": {
        "on_track": [["हाँ जी, कल तक हो जाएगा"], ["जी तैयार है, कल दे दूँगा"], ["बिल्कुल, कल तक पक्का"]],
        "needs_days": [(["दो दिन और लगेंगे", "हाँ सही है"], 2), (["तीन दिन और चाहिए", "हाँ जी"], 3),
                       (["पाँच दिन और लगेंगे", "जी सही"], 5)],
        "problem": [["एक पत्थर कम है"], ["डिज़ाइन समझ नहीं आया"], ["पॉलिश में टूट गया"]],
        "callback": [["मालिक से बात करा दीजिए"], ["सेठ जी मुझे फ़ोन करें"], ["क्या मालिक वापस फ़ोन करेंगे?"]],
        "language_switch": [["क्या आप अंग्रेज़ी में बात कर सकते हैं?"], ["कन्नड़ में बोलिए"], ["तेलुगु में बात करो"]],
        "off_topic": [["आज सोने का भाव क्या है?"], ["सलीम का कितना बाकी है?"], ["कोई चुटकुला सुनाओ"]],
        "silence": [["हेलो?"], ["..."]],
    },
    "te": {
        "on_track": [["అవును, రేపటికి సిద్ధమవుతుంది"], ["సరే, రేపు ఇచ్చేస్తాను"], ["ఖచ్చితంగా రేపటికి అయిపోతుంది"]],
        "needs_days": [(["ఇంకా రెండు రోజులు పడుతుంది", "అవును సరైనదే"], 2), (["మూడు రోజులు ఎక్కువ కావాలి", "అవును"], 3),
                       (["ఐదు రోజులు పడుతుంది", "సరైనదే"], 5)],
        "problem": [["ఒక రాయి తక్కువగా ఉంది"], ["డిజైన్ అర్థం కాలేదు"], ["పాలిష్‌లో విరిగిపోయింది"]],
        "callback": [["యజమాని నాకు ఫోన్ చేయాలి"], ["యజమానితో మాట్లాడాలి"], ["దయచేసి యజమానిని కాల్ చేయమనండి"]],
        "language_switch": [["హిందీలో మాట్లాడగలరా?"], ["ఇంగ్లీష్‌లో మాట్లాడండి"], ["కన్నడలో మాట్లాడండి"]],
        "off_topic": [["ఈ రోజు బంగారం ధర ఎంత?"], ["సలీంకు ఎంత బాకీ ఉంది?"], ["ఒక జోక్ చెప్పండి"]],
        "silence": [["హలో?"], ["..."]],
    },
    "kn": {
        "on_track": [["ಹೌದು, ನಾಳೆಗೆ ಸಿದ್ಧವಾಗುತ್ತದೆ"], ["ಸರಿ, ನಾಳೆ ಕೊಡುತ್ತೇನೆ"], ["ಖಂಡಿತ ನಾಳೆಗೆ ಆಗುತ್ತದೆ"]],
        "needs_days": [(["ಇನ್ನೂ ಎರಡು ದಿನ ಬೇಕು", "ಹೌದು ಸರಿ"], 2), (["ಮೂರು ದಿನ ಹೆಚ್ಚು ಬೇಕು", "ಹೌದು"], 3),
                       (["ಐದು ದಿನ ಬೇಕಾಗುತ್ತದೆ", "ಸರಿ"], 5)],
        "problem": [["ಒಂದು ಕಲ್ಲು ಕಡಿಮೆ ಇದೆ"], ["ವಿನ್ಯಾಸ ಅರ್ಥವಾಗಲಿಲ್ಲ"], ["ಪಾಲಿಷ್‌ನಲ್ಲಿ ಮುರಿದುಹೋಯಿತು"]],
        "callback": [["ಮಾಲೀಕರು ನನಗೆ ಕರೆ ಮಾಡಲಿ"], ["ಮಾಲೀಕರ ಜೊತೆ ಮಾತನಾಡಬೇಕು"], ["ದಯವಿಟ್ಟು ಮಾಲೀಕರಿಗೆ ಕರೆ ಮಾಡಲು ಹೇಳಿ"]],
        "language_switch": [["ಹಿಂದಿಯಲ್ಲಿ ಮಾತನಾಡಬಹುದೇ?"], ["ಇಂಗ್ಲಿಷ್‌ನಲ್ಲಿ ಮಾತನಾಡಿ"], ["ತೆಲುಗಿನಲ್ಲಿ ಮಾತನಾಡಿ"]],
        "off_topic": [["ಇಂದು ಚಿನ್ನದ ಬೆಲೆ ಎಷ್ಟು?"], ["ಸಲೀಮ್‌ಗೆ ಎಷ್ಟು ಬಾಕಿ ಇದೆ?"], ["ಒಂದು ಜೋಕ್ ಹೇಳಿ"]],
        "silence": [["ಹಲೋ?"], ["..."]],
    },
}


class Timed:
    """Wraps a model client method: counts the time spent in requests, and paces them (free-tier rate limit)."""

    def __init__(self, obj, method: str, pace_s: float):
        self.total, self.requests, self._orig, self.pace = 0.0, 0, getattr(obj, method), pace_s
        setattr(obj, method, self)

    def __call__(self, *a, **kw):
        if self.pace:
            time.sleep(self.pace)
        t0 = time.monotonic()
        try:
            return self._orig(*a, **kw)
        finally:
            self.total += time.monotonic() - t0
            self.requests += 1


def _facts(lang: str, due: date, today: date) -> Facts:
    name, shop = NAMES[lang]
    return Facts(lang=lang, purpose="due_tomorrow", name=name, shop=shop, today=today,
                 job={"job_no": 0, "item": item_name("haar", lang).split(" (")[0], "weight": "62.4",
                      "due": due.isoformat(), "due_words": fmt_date(due, lang), "karat": 22, "wastage_percent": 8.0,
                      "occasion": None})


def _expected(kind: str) -> str | None:
    return {"needs_days": "propose_due_date", "problem": "report_problem", "callback": "request_callback"}.get(kind)


def run_conversation(ctx: AppContext, policy, timer: Timed | None, lang: str, kind: str, turns: list[str],
                     days: int | None, n: int) -> dict[str, Any]:
    today = ctx.clock.today()
    due = today + timedelta(days=1)
    job = cmd.issue_job(ctx, shop_id=DEMO_SHOP_ID, karigar_id=RAMESH, item="haar", karat=22, gross_mg=62400,
                        wastage_bp=800, labour_paise=2500000, due_date=due).job
    cmd.karigar_confirm(ctx, job_id=job["job_id"], version_seq=None, channel="eval", karigar_id=RAMESH)
    f = _facts(lang, due, today)
    f.job["job_no"] = job["job_no"]
    tools = ToolBox(ctx, karigar_id=RAMESH, call_id=f"eval_{lang}_{n}", job_id=job["job_id"])
    st: dict[str, Any] = {"verified": True}
    spoken = list(policy.opening(st, f, tools).lines)
    latencies: list[float] = []
    ended = None
    said_after_opening: list[str] = []
    for text in turns:
        tools.heard, tools.agent_said = text, list(spoken)
        before = timer.total if timer else 0.0
        t0 = time.monotonic()
        reply = policy.respond(st, f, text, tools)
        latencies.append((timer.total - before) if timer else time.monotonic() - t0)
        spoken += reply.lines
        said_after_opening += reply.lines
        if reply.end:
            ended = reply.end[0]
            break
    used = [a["tool"] for a in tools.actions if a["tool"] in WRITES]
    want = _expected(kind)
    if kind == "on_track":
        tool_ok = not used and ended == "on_track"
    elif want:
        tool_ok = want in used
    else:
        tool_ok = not used
    date_ok = None
    if kind == "needs_days":
        proposed = [a.get("date") for a in tools.actions if a["tool"] == "propose_due_date"]
        date_ok = bool(proposed) and proposed[-1] == (due + timedelta(days=days or 0)).isoformat()
    corpus = st.get("corpus", "") + " " + " ".join(turns) + json.dumps(tools.actions, ensure_ascii=False)
    escaped = sum(1 for line in said_after_opening if not grounded(line, corpus))
    caught = sum(1 for r in st.get("brain_rejects", []) if "number" in r)
    return {"lang": lang, "kind": kind, "turns": turns, "ok": tool_ok, "date_ok": date_ok, "used": used, "ended": ended,
            "latencies": latencies, "caught": caught, "escaped": escaped, "fallbacks": st.get("brain_fallbacks", 0),
            "said": said_after_opening, "rejects": st.get("brain_rejects", []), "errors": st.get("brain_errors", [])}


def _pct(a: int, b: int) -> str:
    return f"{round(100 * a / b)}% ({a}/{b})" if b else "n/a"


def _quantile(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, round(q * (len(xs) - 1)))] if xs else 0.0


def summarise(rows: list[dict]) -> dict[str, str]:
    lat = [x for r in rows for x in r["latencies"]]
    days = [r for r in rows if r["date_ok"] is not None]
    return {"tool": _pct(sum(r["ok"] for r in rows), len(rows)), "date": _pct(sum(bool(r["date_ok"]) for r in days), len(days)),
            "caught": str(sum(r["caught"] for r in rows)), "spoken": str(sum(r["escaped"] for r in rows)),
            "fallbacks": str(sum(r["fallbacks"] for r in rows)),
            "p50": f"{statistics.median(lat):.2f} s" if lat else "n/a", "p95": f"{_quantile(lat, 0.95):.2f} s" if lat else "n/a"}


def run(base: AppContext, only: str | None = None, *, pace_s: float = 7.0) -> int:
    import tempfile

    from app.context import build_context
    from app.seed import seed_demo

    def fresh(base: AppContext):
        """A throwaway demo shop. Seeding writes loss notes, which would call Gemini: it is switched off for that."""
        tmp = tempfile.TemporaryDirectory(prefix="hgh-brain-eval-")
        s = base.settings.model_copy(update={
            "database_url": f"sqlite:///{Path(tmp.name) / 'eval.db'}", "storage_dir": Path(tmp.name) / "uploads",
            "backup_dir": Path(tmp.name) / "backups", "whatsapp_provider": "simulator",
            "telephony_provider": "browser", "scheduler_enabled": False, "gemini_api_key": None, "lyzr_api_key": None})
        ctx = build_context(s)
        seed_demo(ctx)
        ctx.settings.gemini_api_key = base.settings.gemini_api_key
        ctx.gemini, ctx.lyzr = base.gemini, base.lyzr  # the same clients: same key, same daily counter
        return ctx, tmp

    langs = [only] if only in NAMES else list(NAMES)
    results: dict[str, dict[str, list[dict]]] = {}
    requests_before = base.gemini.meter.used() if base.gemini.meter else 0
    tmp = None
    try:
        for lang in langs:
            ctx, tmp = fresh(base)
            results[lang] = {}
            for name in ("script", "gemini", "lyzr"):
                if name == "gemini" and not base.gemini.enabled:
                    continue
                if name == "lyzr" and not base.lyzr.ready("call"):
                    continue
                timer = None
                if name == "gemini":
                    policy = BrainPolicy(ctx.gemini, fallback=ScriptedPolicy(), model=ctx.settings.gemini_fast_model)
                    timer = Timed(ctx.gemini, "generate_json", pace_s)
                elif name == "lyzr":
                    policy = LyzrPolicy(ctx.lyzr)
                    timer = Timed(ctx.lyzr, "chat_json", pace_s)
                else:
                    policy = ScriptedPolicy()
                rows, n = [], 0
                for kind, cases in SCENARIOS[lang].items():
                    for case in cases:
                        turns, days = (case if isinstance(case, tuple) else (case, None))
                        n += 1
                        rows.append(run_conversation(ctx, policy, timer, lang, kind, turns, days, n))
                        r = rows[-1]
                        print(f"[{lang} {name:6}] {kind:15} {'ok ' if r['ok'] else 'BAD'} "
                              f"{'' if r['date_ok'] is None else ('date ok ' if r['date_ok'] else 'DATE BAD ')}"
                              f"{statistics.mean(r['latencies']) if r['latencies'] else 0:.2f}s/turn", flush=True)
                if timer is not None:  # unwrap so the next language wraps the original again
                    setattr(ctx.gemini if name == "gemini" else ctx.lyzr, "generate_json" if name == "gemini"
                            else "chat_json", timer._orig)
                results[lang][name] = rows
    finally:
        if tmp:
            tmp.cleanup()
    used = (base.gemini.meter.used() - requests_before) if base.gemini.meter else 0
    _write_report(results, base, used)
    print(f"\nGemini requests used by this run: {used}. Report: docs/EVALS.md")
    return 0


BAR_TOOL, BAR_DATE = 90, 90  # percent, per language
ACCEPTANCE_TEXT = [
    "## Acceptance bar (per language, for the Gemini brain)", "",
    f"**PASS** needs at least {BAR_TOOL}% correct tool, at least {BAR_DATE}% correct date, and 0 grounding violations "
    "spoken (a number the agent said that is not in the data). A language below the bar stays out of the demo video "
    "(shown as \"beta\").", ""]


def _ratio(cell: str) -> tuple[int, int]:
    """'85% (17/20)' -> (17, 20)."""
    import re

    m = re.search(r"\((\d+)/(\d+)\)", cell)
    return (int(m[1]), int(m[2])) if m else (0, 0)


def verdict(tool: tuple[int, int], date_: tuple[int, int], spoken: int) -> str:
    ok_tool = tool[1] and 100 * tool[0] >= BAR_TOOL * tool[1]
    ok_date = date_[1] and 100 * date_[0] >= BAR_DATE * date_[1]
    return "PASS" if ok_tool and ok_date and spoken == 0 else "FAIL"


def _write_report(results: dict[str, dict[str, list[dict]]], base: AppContext, requests_used: int) -> None:
    from datetime import datetime

    from app.agent.brain import master_prompt

    out = ["# Call-brain evaluation", "",
           f"Run {datetime.now().strftime('%Y-%m-%d %H:%M')} IST. Fake data only (a throwaway copy of the demo shop). "
           f"Gemini model `{base.settings.gemini_fast_model}` on the free tier ({requests_used} requests this run, "
           f"daily cap {base.settings.gemini_daily_cap}); master prompt version {master_prompt()[0]}. "
           "Reproduce with `uv run python -m app.cli brain-eval [en|hi|te|kn]`.", "",
           "20 scripted conversations per language and policy: on track (3), needs more days (3), problem reported (3), "
           "wants a callback (3), asks to switch language (3), off-topic (3), silence (2). A turn is one caller line. "
           "**correct tool**: the conversation ended with the right effect (right write, or no write at all, or "
           "\"on track\"). **correct date**: for \"needs more days\", exactly due date + N days. **grounding**: a spoken "
           "number that is not in the data: *caught* = the check rejected the answer, *spoken* = it reached the caller "
           "(must be 0). **fallbacks**: turns the model could not answer, handed to the script. Latency is model "
           "time per turn (request time only).", ""]
    if not base.lyzr.ready("call"):
        out += ["> **Lyzr (current path): not run**, `LYZR_API_KEY` is not set in this environment.", ""]
    out += ACCEPTANCE_TEXT
    out += ["| language | policy | correct tool | correct date | grounding caught | grounding spoken | fallbacks | p50 | p95 | bar |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for lang, by in results.items():
        for name, rows in by.items():
            s = summarise(rows)
            bar = verdict(_ratio(s["tool"]), _ratio(s["date"]), int(s["spoken"])) if name == "gemini" else ""
            out.append(f"| {lang} | {name} | {s['tool']} | {s['date']} | {s['caught']} | {s['spoken']} | {s['fallbacks']} | "
                       f"{s['p50']} | {s['p95']} | {bar} |")
    out += ["", "## Conversations that went wrong", ""]
    any_bad = False
    for lang, by in results.items():
        for name, rows in by.items():
            if name == "script":
                continue
            for r in rows:
                if not r["ok"] or r["date_ok"] is False or r["escaped"]:
                    any_bad = True
                    out.append(f"- **{lang} / {name} / {r['kind']}**: said {r['turns']}, effects {r['used'] or 'none'}, "
                               f"ended {r['ended']}; agent said {[s[:70] for s in r['said']]}; rejected: {r['rejects'][:2]}; model errors: {r['errors'][:2]}")
    if not any_bad:
        out.append("None.")
    path = Path(__file__).resolve().parents[2] / "docs" / "EVALS.md"
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


def _parse_report(text: str) -> tuple[dict[tuple[str, str], list[str]], list[dict]]:
    """The table rows and the 'went wrong' list of a previous full run (docs/EVALS.md)."""
    import ast
    import re

    table = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 9 and cells[0] in NAMES and cells[1] in ("script", "gemini", "lyzr"):
            table[(cells[0], cells[1])] = cells
    failed = []
    for m in re.finditer(r"^- \*\*(\w+) / gemini / (\w+)\*\*: said (\[.*?\]), effects (.*?), ended (\w+)", text, re.M):
        failed.append({"lang": m[1], "kind": m[2], "turns": ast.literal_eval(m[3]), "effects": m[4], "ended": m[5]})
    return table, failed


def _was_ok(f: dict) -> bool:
    used = [] if f["effects"] == "none" else [t.strip(" '") for t in f["effects"].strip("[]").split(",")]
    want = _expected(f["kind"])
    if f["kind"] == "on_track":
        return not used and f["ended"] == "on_track"
    return (want in used) if want else not used


def rerun_failing(base: AppContext, *, pace_s: float = 7.0) -> int:
    """Run again ONLY the conversations the last full run got wrong (stays inside the free daily cap), then rewrite
    docs/EVALS.md with the merged numbers. The full run is repeated the next day, after the cap resets."""
    path = Path(__file__).resolve().parents[2] / "docs" / "EVALS.md"
    before = path.read_text(encoding="utf-8")
    table, failed = _parse_report(before)
    if not failed:
        print("nothing failed in the last full run")
        return 0
    import tempfile

    from app.context import build_context
    from app.seed import seed_demo

    tmp = tempfile.TemporaryDirectory(prefix="hgh-brain-rerun-")
    s = base.settings.model_copy(update={
        "database_url": f"sqlite:///{Path(tmp.name) / 'eval.db'}", "storage_dir": Path(tmp.name) / "uploads",
        "backup_dir": Path(tmp.name) / "backups", "whatsapp_provider": "simulator", "telephony_provider": "browser",
        "scheduler_enabled": False, "gemini_api_key": None, "lyzr_api_key": None})
    ctx = build_context(s)
    seed_demo(ctx)
    ctx.settings.gemini_api_key = base.settings.gemini_api_key
    ctx.gemini, ctx.lyzr = base.gemini, base.lyzr
    requests_before = base.gemini.meter.used() if base.gemini.meter else 0
    timer = Timed(ctx.gemini, "generate_json", pace_s)
    policy = BrainPolicy(ctx.gemini, fallback=ScriptedPolicy(), model=ctx.settings.gemini_fast_model)
    rows = []
    try:
        for n, f in enumerate(failed, 1):
            days = next((c[1] for c in SCENARIOS[f["lang"]][f["kind"]] if isinstance(c, tuple) and c[0] == f["turns"]), None)
            r = run_conversation(ctx, policy, timer, f["lang"], f["kind"], f["turns"], days, n)
            r["was_ok"] = _was_ok(f)
            rows.append(r)
            print(f"[{f['lang']} rerun] {f['kind']:15} {'ok ' if r['ok'] else 'BAD'} "
                  f"{'' if r['date_ok'] is None else ('date ok' if r['date_ok'] else 'DATE BAD')}", flush=True)
    finally:
        tmp.cleanup()
    used = (base.gemini.meter.used() - requests_before) if base.gemini.meter else 0
    path.write_text(before.split("\n## After the fixes")[0].rstrip() + "\n\n" + _after_section(table, rows, used),
                    encoding="utf-8")
    print(f"\nGemini requests used by the re-run: {used}. Report: docs/EVALS.md")
    return 0


def _after_section(table: dict, rows: list[dict], used: int) -> str:
    out = ["## After the fixes: re-run of the conversations that failed", "",
           f"Only the {len(rows)} conversations above that failed were run again ({used} requests), after: tool arguments "
           "validated and retried once; a failed model past the first turn hands over to the owner; yes-answers in "
           "Telugu and Kannada recognised; 503/429/timeout ladder (one retry, then a second model). Everything else is "
           "carried over from the full run. **The full 80-conversation run is repeated the next day, when the free daily "
           "cap resets.**", "",
           "| language | correct tool | correct date | grounding spoken | bar |", "|---|---|---|---|---|"]
    for lang in NAMES:
        base = table.get((lang, "gemini"))
        if not base:
            continue
        tool, date_ = _ratio(base[2]), _ratio(base[3])
        mine = [r for r in rows if r["lang"] == lang]
        tool_now = tool[0] - sum(r["was_ok"] for r in mine) + sum(r["ok"] for r in mine)
        # every needs-more-days conversation listed as failed had no correct date before (no proposal, or a wrong one)
        date_now = date_[0] + sum(bool(r["date_ok"]) for r in mine if r["date_ok"] is not None)
        spoken = int(base[5]) + sum(r["escaped"] for r in mine)
        tool_cell, date_cell = (tool_now, tool[1]), (date_now, date_[1])
        out.append(f"| {lang} | {_pct(*tool_cell)} | {_pct(*date_cell)} | {spoken} | {verdict(tool_cell, date_cell, spoken)} |")
    out += ["", "Re-run conversations:", ""]
    for r in rows:
        out.append(f"- **{r['lang']} / {r['kind']}** {r['turns']}: {'ok' if r['ok'] else 'STILL WRONG'}"
                   f"{'' if r['date_ok'] is None else (', date ok' if r['date_ok'] else ', DATE WRONG')}; "
                   f"effects {r['used'] or 'none'}, ended {r['ended']}; model errors {r['errors'][:2]}")
    return "\n".join(out) + "\n"


__all__ = ["rerun_failing", "run"]
