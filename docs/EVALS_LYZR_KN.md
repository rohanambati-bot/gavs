# Call-brain evaluation

Run 2026-12-04 03:04 IST. Fake data only (a throwaway copy of the demo shop). Gemini model `gemini-flash-lite-latest` on the free tier (0 requests this run, daily cap 500); master prompt version 3. Reproduce with `uv run python -m app.cli brain-eval [en|hi|te|kn]`.

20 scripted conversations per language and policy: on track (3), needs more days (3), problem reported (3), wants a callback (3), asks to switch language (3), off-topic (3), silence (2). A turn is one caller line. **correct tool**: the conversation ended with the right effect (right write, or no write at all, or "on track"). **correct date**: for "needs more days", exactly due date + N days. **grounding**: a spoken number that is not in the data: *caught* = the check rejected the answer, *spoken* = it reached the caller (must be 0). **fallbacks**: turns the model could not answer, handed to the script. Latency is model time per turn (request time only).

## Acceptance bar (per language, for the Gemini brain)

**PASS** needs at least 90% correct tool, at least 90% correct date, and 0 grounding violations spoken (a number the agent said that is not in the data). A language below the bar stays out of the demo video (shown as "beta").

| language | policy | correct tool | correct date | grounding caught | grounding spoken | fallbacks | p50 | p95 | bar |
|---|---|---|---|---|---|---|---|---|---|
| kn | script | 90% (18/20) | 100% (3/3) | 0 | 0 | 0 | 0.00 s | 0.00 s |  |
| kn | lyzr | 80% (16/20) | 67% (2/3) | 0 | 0 | 0 | 2.64 s | 7.95 s |  |

## Conversations that went wrong

- **kn / lyzr / needs_days**: said ['ಮೂರು ದಿನ ಹೆಚ್ಚು ಬೇಕು', 'ಹೌದು'], effects ['request_callback'], ended callback_requested; agent said ['ನೀವು ಮೂರು ದಿನ ವಿಶ್ರಾಂತಿ ಬೇಕೆಂದಿದ್ದೀರಿ. ಅದು 8 ಡಿಸೆಂಬರ್ ಎಂದು ಇರುತ್ತದೆ. ಇ', 'ಸರಿ, ಮಾಲೀಕರಿಗೆ ನಿಮಗೆ ಕರೆ ಮಾಡಲು ಹೇಳುತ್ತೇನೆ. ಧನ್ಯವಾದಗಳು.']; rejected: []; model errors: []
- **kn / lyzr / problem**: said ['ಪಾಲಿಷ್\u200cನಲ್ಲಿ ಮುರಿದುಹೋಯಿತು'], effects none, ended problem_reported; agent said ['ಮುರಿದುಹೋಯಿತು, ಅದಕ್ಕೆ ನಾನು ಪ್ರಾಯೋಗಿಕ ಸಮಸ್ಯೆ ವರದಿಗಳು ಕೊಟ್ಟಾಗ ನನಗೆ ಹೇಗೆ ಮ']; rejected: []; model errors: []
- **kn / lyzr / callback**: said ['ಮಾಲೀಕರು ನನಗೆ ಕರೆ ಮಾಡಲಿ'], effects none, ended callback_requested; agent said ['ನೀವು ಎನ್ನುತ್ತೀಯಾ, ನಾನು ಮಾಲೀಕರಿಗೆ ಕರೆ ಕೇಳುತ್ತೇನೆ.']; rejected: []; model errors: []
- **kn / lyzr / callback**: said ['ಮಾಲೀಕರ ಜೊತೆ ಮಾತನಾಡಬೇಕು'], effects none, ended callback_requested; agent said ['ಮಾಲೀಕರಿಂದ ಕ llamada ಕೇಳುತ್ತೇನೆ.']; rejected: []; model errors: []
