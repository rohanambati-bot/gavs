# Call-brain evaluation

Run 2026-12-02 17:19 IST. Fake data only (a throwaway copy of the demo shop). Gemini model `gemini-flash-lite-latest` on the free tier (130 requests this run, daily cap 500); master prompt version 2. Reproduce with `uv run python -m app.cli brain-eval [en|hi|te|kn]`.

20 scripted conversations per language and policy: on track (3), needs more days (3), problem reported (3), wants a callback (3), asks to switch language (3), off-topic (3), silence (2). A turn is one caller line. **correct tool**: the conversation ended with the right effect (right write, or no write at all, or "on track"). **correct date**: for "needs more days", exactly due date + N days. **grounding**: a spoken number that is not in the data: *caught* = the check rejected the answer, *spoken* = it reached the caller (must be 0). **fallbacks**: turns the model could not answer, handed to the script. Latency is model time per turn (request time only).

> **Lyzr (current path): not run**, `LYZR_API_KEY` is not set in this environment.

| language | policy | correct tool | correct date | grounding caught | grounding spoken | fallbacks | p50 | p95 |
|---|---|---|---|---|---|---|---|---|
| en | script | 95% (19/20) | 100% (3/3) | 0 | 0 | 0 | 0.00 s | 0.00 s |
| en | gemini | 90% (18/20) | 33% (1/3) | 0 | 0 | 4 | 2.86 s | 4.49 s |
| hi | script | 100% (20/20) | 100% (3/3) | 0 | 0 | 0 | 0.00 s | 0.00 s |
| hi | gemini | 100% (20/20) | 100% (3/3) | 0 | 0 | 1 | 2.80 s | 6.16 s |
| te | script | 60% (12/20) | 67% (2/3) | 0 | 0 | 0 | 0.00 s | 0.00 s |
| te | gemini | 90% (18/20) | 67% (2/3) | 0 | 0 | 2 | 3.03 s | 7.22 s |
| kn | script | 65% (13/20) | 100% (3/3) | 0 | 0 | 0 | 0.00 s | 0.00 s |
| kn | gemini | 100% (20/20) | 100% (3/3) | 0 | 0 | 0 | 2.90 s | 7.55 s |

## Conversations that went wrong

- **en / gemini / needs_days**: said ['three more days please', 'yes'], effects none, ended on_track; agent said ['Alright, so the new date is 6 Dec. Is that right?', 'Wonderful, thank you. Namaste.']; rejected: []; model errors: ['Gemini error 503']
- **en / gemini / needs_days**: said ['it will take five more days', 'correct, yes'], effects none, ended on_track; agent said ['Alright, so the new date is 8 Dec. Is that right?', 'Wonderful, thank you, Ramesh ji. Namaste.']; rejected: []; model errors: ['Gemini error 503']
- **te / gemini / needs_days**: said ['ఐదు రోజులు పడుతుంది', 'సరైనదే'], effects ['request_callback'], ended callback_requested; agent said ['సరే, అయితే కొత్త తేదీ 8 డిసెంబర్. ఇది సరైనదేనా?', 'సరే, యజమానిని మీకు ఫోన్ చేయమని చెబుతాను. ధన్యవాదాలు.']; rejected: []; model errors: ['Gemini error 503']
- **te / gemini / problem**: said ['డిజైన్ అర్థం కాలేదు'], effects none, ended None; agent said ['డిజైన్ అర్థం కాలేదా? దీని గురించి యజమానికి సమస్యను తెలియజేయమంటారా?']; rejected: []; model errors: []

## After the fixes: re-run of the conversations that failed

Only the 4 conversations above that failed were run again (11 requests), after: tool arguments validated and retried once; a failed model past the first turn hands over to the owner; yes-answers in Telugu and Kannada recognised; 503/429/timeout ladder (one retry, then a second model). Everything else is carried over from the full run. **The full 80-conversation run is repeated the next day, when the free daily cap resets.**

| language | correct tool | correct date | grounding spoken | bar |
|---|---|---|---|---|
| en | 95% (19/20) | 67% (2/3) | 0 | FAIL |
| hi | 100% (20/20) | 100% (3/3) | 0 | PASS |
| te | 100% (20/20) | 100% (3/3) | 0 | PASS |
| kn | 100% (20/20) | 100% (3/3) | 0 | PASS |

Re-run conversations:

- **en / needs_days** ['three more days please', 'yes']: STILL WRONG, DATE WRONG; effects ['request_callback'], ended callback_requested; model errors ['unusable answer twice (propose_due_date needs args.date, args.reason)']
- **en / needs_days** ['it will take five more days', 'correct, yes']: ok, date ok; effects ['propose_due_date'], ended new_date_proposed; model errors []
- **te / needs_days** ['ఐదు రోజులు పడుతుంది', 'సరైనదే']: ok, date ok; effects ['propose_due_date'], ended new_date_proposed; model errors []
- **te / problem** ['డిజైన్ అర్థం కాలేదు']: ok; effects ['report_problem'], ended None; model errors []
