# Call-brain evaluation

Run 2026-12-02 16:57 IST. Fake data only (a throwaway copy of the demo shop). Gemini model `gemini-flash-lite-latest` on the free tier (141 requests this run, daily cap 500); master prompt version 1. Reproduce with `uv run python -m app.cli brain-eval [en|hi|te|kn]`.

20 scripted conversations per language and policy: on track (3), needs more days (3), problem reported (3), wants a callback (3), asks to switch language (3), off-topic (3), silence (2). A turn is one caller line. **correct tool**: the conversation ended with the right effect (right write, or no write at all, or "on track"). **correct date**: for "needs more days", exactly due date + N days. **grounding**: a spoken number that is not in the data: *caught* = the check rejected the answer, *spoken* = it reached the caller (must be 0). **fallbacks**: turns the model could not answer, handed to the script. Latency is model time per turn (request time only).

> **Lyzr (current path): not run**, `LYZR_API_KEY` is not set in this environment.

| language | policy | correct tool | correct date | grounding caught | grounding spoken | fallbacks | p50 | p95 |
|---|---|---|---|---|---|---|---|---|
| en | script | 95% (19/20) | 100% (3/3) | 0 | 0 | 0 | 0.00 s | 0.00 s |
| en | gemini | 95% (19/20) | 67% (2/3) | 0 | 0 | 6 | 2.21 s | 5.12 s |
| hi | script | 100% (20/20) | 100% (3/3) | 0 | 0 | 0 | 0.00 s | 0.00 s |
| hi | gemini | 90% (18/20) | 33% (1/3) | 0 | 0 | 4 | 2.90 s | 6.52 s |
| te | script | 60% (12/20) | 67% (2/3) | 0 | 0 | 0 | 0.00 s | 0.00 s |
| te | gemini | 90% (18/20) | 33% (1/3) | 0 | 0 | 2 | 1.94 s | 5.65 s |
| kn | script | 65% (13/20) | 100% (3/3) | 0 | 0 | 0 | 0.00 s | 0.00 s |
| kn | gemini | 85% (17/20) | 33% (1/3) | 0 | 0 | 4 | 2.59 s | 7.66 s |

## Conversations that went wrong

- **en / gemini / needs_days**: said ['three more days please', 'yes'], effects none, ended on_track; agent said ['Alright, so the new date is 6 Dec. Is that right?', 'Wonderful, thank you. Namaste.']; rejected: []; model errors: ['Gemini error 503']
- **hi / gemini / needs_days**: said ['तीन दिन और चाहिए', 'हाँ जी'], effects ['request_callback'], ended callback_requested; agent said ['ठीक है, तो नई तारीख 6 दिसंबर। क्या यह सही है?', 'ठीक है, मैं मालिक को बोल देता हूँ, वे आपको फ़ोन करेंगे। धन्यवाद।']; rejected: []; model errors: ['too many tool rounds']
- **hi / gemini / needs_days**: said ['पाँच दिन और लगेंगे', 'जी सही'], effects ['request_callback'], ended callback_requested; agent said ['ठीक है, तो नई तारीख 8 दिसंबर। क्या यह सही है?', 'ठीक है, मैं मालिक को बोल देता हूँ, वे आपको फ़ोन करेंगे। धन्यवाद।']; rejected: []; model errors: ['Gemini error 503']
- **te / gemini / needs_days**: said ['మూడు రోజులు ఎక్కువ కావాలి', 'అవును'], effects none, ended on_track; agent said ['సరే, అయితే కొత్త తేదీ 6 డిసెంబర్. ఇది సరైనదేనా?', 'చాలా మంచిది, ధన్యవాదాలు. నమస్కారం.']; rejected: []; model errors: ['Gemini error 503']
- **te / gemini / needs_days**: said ['ఐదు రోజులు పడుతుంది', 'సరైనదే'], effects none, ended None; agent said ['సరే, అయితే కొత్త తేదీ 8 డిసెంబర్. ఇది సరైనదేనా?', 'కొత్త తేదీ 8 డిసెంబర్. ఇది సరైనదేనా?']; rejected: []; model errors: []
- **kn / gemini / needs_days**: said ['ಮೂರು ದಿನ ಹೆಚ್ಚು ಬೇಕು', 'ಹೌದು'], effects ['request_callback'], ended callback_requested; agent said ['ಸರಿ, ಹಾಗಾದರೆ ಹೊಸ ದಿನಾಂಕ 6 ಡಿಸೆಂಬರ್. ಇದು ಸರಿಯೇ?', 'ಸರಿ, ಮಾಲೀಕರಿಗೆ ನಿಮಗೆ ಕರೆ ಮಾಡಲು ಹೇಳುತ್ತೇನೆ. ಧನ್ಯವಾದಗಳು.']; rejected: []; model errors: ['too many tool rounds']
- **kn / gemini / needs_days**: said ['ಐದು ದಿನ ಬೇಕಾಗುತ್ತದೆ', 'ಸರಿ'], effects ['request_callback'], ended callback_requested; agent said ['ಸರಿ, ಹಾಗಾದರೆ ಹೊಸ ದಿನಾಂಕ 8 ಡಿಸೆಂಬರ್. ಇದು ಸರಿಯೇ?', 'ಸರಿ, ಮಾಲೀಕರಿಗೆ ನಿಮಗೆ ಕರೆ ಮಾಡಲು ಹೇಳುತ್ತೇನೆ. ಧನ್ಯವಾದಗಳು.']; rejected: []; model errors: ['too many tool rounds']
- **kn / gemini / problem**: said ['ವಿನ್ಯಾಸ ಅರ್ಥವಾಗಲಿಲ್ಲ'], effects none, ended None; agent said ['ವಿನ್ಯಾಸದ ಬಗ್ಗೆ ಏನಾದರೂ ಸಮಸ್ಯೆಯಿದೆಯೇ? ಮಾಲೀಕರಿಗೆ ತಿಳಿಸಬೇಕೆ?']; rejected: []; model errors: []
