"""The evaluation report: the acceptance bar and the merge of a re-run of the failing conversations."""

from app.evals_brain import SCENARIOS, _after_section, _parse_report, _ratio, _was_ok, verdict

REPORT = """\
| language | policy | correct tool | correct date | grounding caught | grounding spoken | fallbacks | p50 | p95 | bar |
|---|---|---|---|---|---|---|---|---|---|
| hi | gemini | 85% (17/20) | 33% (1/3) | 0 | 0 | 4 | 2.00 s | 5.00 s |  |
| te | gemini | 95% (19/20) | 100% (3/3) | 0 | 0 | 1 | 2.00 s | 5.00 s |  |

## Conversations that went wrong

- **hi / gemini / needs_days**: said ['तीन दिन और चाहिए', 'हाँ जी'], effects ['request_callback'], ended callback_requested; agent said ['x']
- **hi / gemini / problem**: said ['डिज़ाइन समझ नहीं आया'], effects none, ended None; agent said ['x']
"""


def row(lang, kind, turns, ok, date_ok, escaped=0):
    return {"lang": lang, "kind": kind, "turns": turns, "ok": ok, "date_ok": date_ok, "used": [], "ended": None,
            "errors": [], "escaped": escaped, "was_ok": False}


def test_the_bar_is_90_90_and_no_spoken_grounding_violation():
    assert verdict((18, 20), (3, 3), 0) == "PASS" and verdict((17, 20), (3, 3), 0) == "FAIL"
    assert verdict((20, 20), (2, 3), 0) == "FAIL"  # 67% of the dates
    assert verdict((20, 20), (3, 3), 1) == "FAIL"  # one number said that was not in the data
    assert _ratio("85% (17/20)") == (17, 20)


def test_the_failing_conversations_are_read_back_from_the_last_report():
    table, failed = _parse_report(REPORT)
    assert table[("hi", "gemini")][2] == "85% (17/20)" and len(failed) == 2
    assert failed[0]["turns"] == ["तीन दिन और चाहिए", "हाँ जी"] and failed[0]["kind"] == "needs_days"
    assert not _was_ok(failed[0]) and not _was_ok(failed[1])  # a callback is not a date proposal; no tool is not a problem
    # every parsed conversation is one of the scripted ones, so it can be run again
    for f in failed:
        assert any((c[0] if isinstance(c, tuple) else c) == f["turns"] for c in SCENARIOS[f["lang"]][f["kind"]])


def test_a_rerun_that_fixes_things_raises_the_numbers_and_the_bar_is_recomputed():
    table, failed = _parse_report(REPORT)
    rows = [row("hi", "needs_days", failed[0]["turns"], True, True), row("hi", "problem", failed[1]["turns"], True, None)]
    for r, f in zip(rows, failed, strict=True):
        r["was_ok"] = _was_ok(f)
    text = _after_section(table, rows, used=9)
    assert "| hi | 95% (19/20) | 67% (2/3) | 0 | FAIL |" in text  # tool 17 -> 19, date 1/3 -> 2/3: still below 90% on dates
    assert "| te | 95% (19/20) | 100% (3/3) | 0 | PASS |" in text  # untouched languages carry over
