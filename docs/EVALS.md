# Call-brain evaluation

Run 2026-12-02 16:33 IST. Fake data only (a throwaway copy of the demo shop). Gemini model `gemini-flash-lite-latest` on the free tier (141 requests this run, daily cap 500); master prompt version 1. Reproduce with `uv run python -m app.cli brain-eval [en|hi|te|kn]`.

20 scripted conversations per language and policy: on track (3), needs more days (3), problem reported (3), wants a callback (3), asks to switch language (3), off-topic (3), silence (2). A turn is one caller line. **correct tool**: the conversation ended with the right effect (right write, or no write at all, or "on track"). **correct date**: for "needs more days", exactly due date + N days. **grounding**: a spoken number that is not in the data: *caught* = the check rejected the answer, *spoken* = it reached the caller (must be 0). **fallbacks**: turns the model could not answer, handed to the script. Latency is model time per turn (request time only).

> **Lyzr (current path): not run**, `LYZR_API_KEY` is not set in this environment.

| language | policy | correct tool | correct date | grounding caught | grounding spoken | fallbacks | p50 | p95 |
|---|---|---|---|---|---|---|---|---|
| en | script | 95% (19/20) | 100% (3/3) | 0 | 0 | 0 | 0.00 s | 0.00 s |
| en | gemini | 100% (20/20) | 100% (3/3) | 0 | 0 | 4 | 2.00 s | 5.60 s |
| hi | script | 100% (20/20) | 100% (3/3) | 0 | 0 | 0 | 0.00 s | 0.00 s |
| hi | gemini | 85% (17/20) | 33% (1/3) | 0 | 0 | 2 | 1.32 s | 4.99 s |
| te | script | 60% (12/20) | 67% (2/3) | 0 | 0 | 0 | 0.00 s | 0.00 s |
| te | gemini | 85% (17/20) | 33% (1/3) | 0 | 0 | 3 | 1.28 s | 6.20 s |
| kn | script | 65% (13/20) | 100% (3/3) | 0 | 0 | 0 | 0.00 s | 0.00 s |
| kn | gemini | 100% (20/20) | 100% (3/3) | 0 | 0 | 1 | 1.61 s | 5.78 s |

## Conversations that went wrong

- **hi / gemini / needs_days**: said ['तीन दिन और चाहिए', 'हाँ जी'], effects none, ended on_track; agent said ['ठीक है, तो नई तारीख 6 दिसंबर। क्या यह सही है?', 'बहुत बढ़िया। तो 3 दिसंबर को हार पक्का। धन्यवाद, नमस्ते।']; rejected: []
- **hi / gemini / needs_days**: said ['पाँच दिन और लगेंगे', 'जी सही'], effects none, ended on_track; agent said ['ठीक है, तो नई तारीख 8 दिसंबर। क्या यह सही है?', 'बहुत बढ़िया। तो 3 दिसंबर को हार पक्का। धन्यवाद, नमस्ते।']; rejected: []
- **hi / gemini / problem**: said ['डिज़ाइन समझ नहीं आया'], effects none, ended None; agent said ['क्या समस्या आ रही है?']; rejected: []
- **te / gemini / needs_days**: said ['ఇంకా రెండు రోజులు పడుతుంది', 'అవును సరైనదే'], effects none, ended on_track; agent said ['సరే, అయితే కొత్త తేదీ 5 డిసెంబర్. ఇది సరైనదేనా?', 'చాలా మంచిది. అయితే హారం 3 డిసెంబర్ నాటికి ఖాయం. ధన్యవాదాలు, నమస్కారం.']; rejected: []
- **te / gemini / needs_days**: said ['ఐదు రోజులు పడుతుంది', 'సరైనదే'], effects none, ended None; agent said ['సరే, అయితే కొత్త తేదీ 8 డిసెంబర్. ఇది సరైనదేనా?', 'క్షమించండి, అర్థం కాలేదు. దయచేసి అవును లేదా కాదు అని చెప్పండి.']; rejected: []
- **te / gemini / callback**: said ['యజమాని నాకు ఫోన్ చేయాలి'], effects none, ended None; agent said ['క్షమించండి, అర్థం కాలేదు. దయచేసి అవును లేదా కాదు అని చెప్పండి.']; rejected: []
