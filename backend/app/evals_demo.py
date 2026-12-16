"""Live check of the practice call's intent classifier (Gemini or Lyzr) with the template call flow:
the utterances of the 16 Dec test call plus variants, in en/hi/te/kn, one fresh karigar and job per case on a
throwaway copy of the demo shop.
`uv run python -m app.cli demo-eval [lang] [--brain gemini|lyzr]`. Prints the pass rate and the model time per turn
(p50/p95, pacing excluded) per language; writes nothing outside a temp dir."""

from __future__ import annotations

import re
import tempfile
import time
from datetime import timedelta
from pathlib import Path
from typing import Any

from app.agent.call_flow import CallFlow, Classifier, clean
from app.agent.demo_brain import LyzrJson
from app.agent.policy import Facts
from app.agent.tools import ToolBox
from app.context import AppContext
from app.db import write_begin
from app.i18n import fmt_date
from app.services import directory
from app.services import jobs as cmd

# kind -> (turns, expectation argument)
CASES: dict[str, list[tuple[str, list[str], Any]]] = {
    "en": [("switch", ["Actually, can you speak in other languages? Speak Telugu"], "te"),
           ("repeat", ["Can you repeat the order once again?"], None),
           ("grams", ["I mean can you say me the how many grams of that necklace?"], None),
           ("grams", ["Can you say me the how many grams?"], None),
           ("fine", ["How much fine gold is in it?"], None),
           ("purity", ["What is the purity?"], None),
           ("wastage_labour", ["What is the wastage and the labour?"], None),
           ("good", ["Yes it's fine, the order is good"], None),
           ("days", ["No, I need two more days", "yes"], 2),
           ("grams_wrong", ["The grams are wrong"], None),
           ("labour", ["Labour is too high"], None)],
    "hi": [("switch", ["तेलुगु में बात करो"], "te"),
           ("repeat", ["ऑर्डर फिर से बताइए"], None),
           ("grams", ["कितने ग्राम है?"], None),
           ("fine", ["शुद्ध सोना कितना है?"], None),
           ("purity", ["कितने कैरेट का है?"], None),
           ("wastage_labour", ["घटत और मज़दूरी कितनी है?"], None),
           ("good", ["हाँ ऑर्डर ठीक है, समय पर हो जाएगा"], None),
           ("days", ["नहीं, दो दिन और चाहिए", "हाँ"], 2),
           ("grams_wrong", ["ग्राम गलत है"], None),
           ("labour", ["मज़दूरी बहुत ज़्यादा है"], None)],
    "te": [("switch", ["హిందీలో మాట్లాడండి"], "hi"),
           ("switch", ["Hindi lo matladu"], "hi"),
           ("repeat", ["ఆర్డర్ మళ్ళీ చెప్పండి"], None),
           ("grams", ["ఎన్ని గ్రాములు?"], None),
           ("fine", ["Fine gold ఎంత"], None),
           ("purity", ["శుద్ధత ఎంత?"], None),
           ("wastage_labour", ["తరుగు, కూలి ఎంత?"], None),
           ("good", ["అవును, ఆర్డర్ బాగుంది, సమయానికి అయిపోతుంది"], None),
           ("days", ["లేదు, ఇంకా రెండు రోజులు కావాలి", "అవును"], 2),
           ("grams_wrong", ["గ్రాములు తప్పు"], None),
           ("labour", ["కూలి చాలా ఎక్కువ"], None)],
    "kn": [("switch", ["ಇಂಗ್ಲೀಷ್‌ನಲ್ಲಿ ಮಾತಾಡಿ"], "en"),
           ("repeat", ["ಆರ್ಡರ್ ಮತ್ತೆ ಹೇಳಿ"], None),
           ("grams", ["ಎಷ್ಟು ಗ್ರಾಂ?"], None),
           ("fine", ["ಫೈನ್ ಗೋಲ್ಡ್ ಎಷ್ಟು?"], None),
           ("purity", ["ಹ್ಮ್ ಅದು purity ಎಷ್ಟು?"], None),
           ("purity", ["gold ಎಷ್ಟು carat-ದು?"], None),
           ("wastage_labour", ["wasteage ಮತ್ತು labor cost ಎಷ್ಟು?"], None),
           ("good", ["ಹೌದು, ಆರ್ಡರ್ ಚೆನ್ನಾಗಿದೆ, ಸಮಯಕ್ಕೆ ಆಗುತ್ತೆ"], None),
           ("days", ["ಇಲ್ಲ, ಇನ್ನೂ ಎರಡು ದಿನ ಬೇಕು", "ಹೌದು"], 2),
           ("grams_wrong", ["ಗ್ರಾಂ ತಪ್ಪಾಗಿದೆ"], None),
           ("labour", ["ಕೂಲಿ ತುಂಬಾ ಜಾಸ್ತಿ"], None)],
}
GROSS_MG = 10_000  # a 10 g 22K necklace: grams 10.000, fine gold 9.160


def _numbers(text: str) -> set[float]:
    return {float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def run_case(ctx: AppContext, policy: CallFlow, shop: str, lang: str, n: int, kind: str, turns: list[str],
             arg: Any, timings: list[float]) -> dict[str, Any]:
    today = ctx.clock.today()
    due = today + timedelta(days=3)
    with write_begin(ctx.engine) as conn:
        worker = directory.create_karigar(conn, ctx.clock, ctx.settings, shop_id=shop, name=f"Eval {n}",
                                          phone=f"+9190{n:08d}", language=lang)["id"]
    job = cmd.issue_job(ctx, shop_id=shop, karigar_id=worker, item="haar", karat=22, gross_mg=GROSS_MG,
                        wastage_bp=800, labour_paise=1_200_000, due_date=due).job
    cmd.karigar_confirm(ctx, job_id=job["job_id"], version_seq=None, channel="eval", karigar_id=worker)
    f = Facts(lang=lang, purpose="due_later", name=f"Eval {n}", shop="Sharma Jewellers", today=today)
    tools = ToolBox(ctx, karigar_id=worker, call_id=f"eval_demo_{n}", job_id=None)
    st: dict[str, Any] = {"verified": True, "outbound_demo": True, "voice_language": lang}
    spoken = list(policy.opening(st, f, tools).lines)
    replies, latencies, ended = [], [], None
    for text in turns:
        tools.heard, tools.agent_said = text, list(spoken)
        before = len(timings)
        reply = policy.respond(st, f, text, tools)
        latencies.append(sum(timings[before:]))  # model time this turn (all requests, no pacing)
        spoken += reply.lines
        replies.append(reply)
        ended = ended or (reply.end and reply.end[0])
    used = [a["tool"] for a in tools.actions]
    first = replies[0]
    said = " ".join(first.lines)
    via = (st.get("turn_info") or {}).get("via")
    brain = via in (policy.name, "language", "objection")  # spoken language names and "grams wrong" are code
    brain = brain and all(clean(x, st.get("voice_language") or lang) for x in replies[-1].lines)
    if kind == "switch":
        ok = st.get("voice_language") == arg and first.lang == arg and not used
    elif kind == "repeat":
        ok = not used and not ended and not st.get("misses")  # the job read again, no keypad
    elif kind == "grams":
        ok = not used and 10.0 in _numbers(said)
    elif kind == "purity":
        ok = not used and "916" in said and 9.16 not in _numbers(said)
    elif kind == "wastage_labour":
        ok = not used and "8%" in first.lines[0] and "₹12,000" in first.lines[1]
    elif kind == "fine":
        ok = not used and 9.16 in _numbers(said) and 10.0 not in _numbers(said)
    elif kind == "good":
        ok = used == ["log_note"]
    elif kind == "days":
        new = due + timedelta(days=arg)
        proposals = [a.get("date") for a in tools.actions if a["tool"] == "propose_due_date"]
        ok = str(new.day) in said and fmt_date(new, lang).split()[-1] in said and proposals == [new.isoformat()]
    else:  # grams_wrong, labour: an objection reaches the owner
        ok = "report_problem" in used
    return {"lang": lang, "kind": kind, "turns": turns, "ok": ok and brain, "brain": brain, "used": used,
            "said": [r.lines for r in replies], "ms": [round(x * 1000) for x in latencies],
            "errors": (st.get("turn_info") or {}).get("errors", []), "rejects": []}


def run(base: AppContext, only: str | None = None, *, brain: str = "gemini", pace_s: float | None = None) -> int:
    from app.context import build_context
    from app.seed import DEMO_SHOP_ID, seed_demo

    client: Any = base.gemini if brain == "gemini" else LyzrJson(base.lyzr)
    if not client.enabled:
        print(f"{brain} is not set up (key, and for Lyzr LYZR_AGENT_CALL): nothing to evaluate")
        return 1
    pace_s = (4.0 if brain == "gemini" else 0.5) if pace_s is None else pace_s
    with tempfile.TemporaryDirectory(prefix="hgh-demo-eval-") as tmp:
        s = base.settings.model_copy(update={
            "database_url": f"sqlite:///{Path(tmp) / 'eval.db'}", "storage_dir": Path(tmp) / "uploads",
            "backup_dir": Path(tmp) / "backups", "whatsapp_provider": "simulator", "telephony_provider": "browser",
            "scheduler_enabled": False, "gemini_api_key": None, "lyzr_api_key": None})
        ctx = build_context(s)
        seed_demo(ctx)
        original = client.generate_json
        timings: list[float] = []

        def paced(*a, **kw):
            time.sleep(pace_s)  # free-tier requests per minute; not counted
            t0 = time.monotonic()
            try:
                return original(*a, **kw)
            finally:
                timings.append(time.monotonic() - t0)

        client.generate_json = paced
        policy = CallFlow(Classifier([(brain, client)], model=ctx.settings.gemini_fast_model))
        rows, n = [], 0
        for lang in ([only] if only in CASES else list(CASES)):
            for kind, turns, arg in CASES[lang]:
                n += 1
                row = run_case(ctx, policy, DEMO_SHOP_ID, lang, n, kind, turns, arg, timings)
                rows.append(row)
                mark = "PASS" if row["ok"] else "FAIL"
                print(f"{mark} {lang} {kind:11} ms={row['ms']} tools={row['used']} said={row['said']}"
                      + (f" errors={row['errors']} rejects={row['rejects']}" if not row["ok"] else ""), flush=True)
        print()
        for lang in dict.fromkeys(r["lang"] for r in rows):
            mine = [r for r in rows if r["lang"] == lang]
            ms = sorted(x for r in mine for x in r["ms"])
            print(f"{brain} {lang}: {sum(r['ok'] for r in mine)}/{len(mine)} passed; model time per turn "
                  f"p50 {ms[len(ms) // 2]} ms, p95 {ms[min(len(ms) - 1, round(0.95 * (len(ms) - 1)))]} ms")
        return 0 if all(r["ok"] for r in rows) else 2
