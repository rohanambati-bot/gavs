# HANDOFF: Vobiz telephony, keypad helpline, language choice (branch `sai/vobiz-helpline`)

## 1. What exists (plain words)
- **Keypad helpline:** a karigar on a basic phone calls, picks a language, confirms who he is, types a PIN, then hears jobs (1) or dues (2), marks a job ready (3), confirms a parchi (4), or talks to the AI (9). PIN and setup code are never spoken, logged, evented or sent to any AI. 3 wrong tries lock only the helpline for 15 min.
- **Language at the start of every call (helpline and outbound agent):** greeting in the shop's default language, then four options, each in its own language (English 1, Hindi 2, Telugu 3, Kannada 4). A key or the spoken language name picks one (spoken name is the only thing listened to before sign-in). No answer in 8 s: repeat once, then his saved language. The choice is saved on the karigar; next call the menu is skipped and "press 9 to change language" is said once. Then: "Am I speaking with <name>?" (1 yes, 2 no), then PIN, then jobs.
- **Names are spoken in the chosen script** (Sarvam `/transliterate`, cached; Latin spelling if it fails).
- **Owner approvals unchanged:** the AI prepares, people approve. Owner PIN setup/reset are ledger events (`helpline_pin_set`, `helpline_pin_reset`).
- Vobiz added next to Plivo (`TELEPHONY_PROVIDER=vobiz|plivo|browser`). A browser keypad phone (demo only, "call as karigar") runs the same code.

## 2. Run it
- Env (never commit values): `SARVAM_API_KEY`, `PIN_PEPPER` (losing it = every karigar needs an owner reset), `VOBIZ_AUTH_ID`, `VOBIZ_AUTH_TOKEN`, `VOBIZ_NUMBER`, `VOBIZ_WEBHOOK_TOKEN` (32+ chars), `PUBLIC_API_URL`.
- Budget guards: `VOBIZ_CALL_CAP=3` (calls ever connected), `CALL_MAX_SECONDS=180` (hard hang-up; also sent to Vobiz as `time_limit`), `SARVAM_DAILY_CHAR_CAP=20000`, `SARVAM_TOTAL_CHAR_CAP=25000` (counted in the DB; demo reset does not refill them).
- Vobiz Application: Answer URL (POST) `https://<tunnel>/api/telephony/vobiz/answer?k=<VOBIZ_WEBHOOK_TOKEN>`, Hangup URL (POST) `.../vobiz/hangup?k=...`. One backend worker only.
- `uv run python -m app.cli helpline-prompts` pre-generates static clips (done: 108 clips cached, about 2.7 MB, gitignored; 5,300 of 25,000 characters used).

## 3. Tests (backend 394, web unit 17, e2e 14; ruff, eslint, typecheck clean)
- Language: key, spoken (4 scripts), timeout default, saved preference, mid-call switch, identity yes/no, outbound menu in the bridge, names (`tests/helpline/test_language.py`, `test_names.py`, `tests/telephony/test_bridge.py`).
- Simulated Telugu and Kannada calls (no network): `docs/SIMULATED_CALLS.md`.
- Web files touched this stretch: `web/tests/e2e/helpline.spec.ts`, earlier `web/app/phone/[token]/phone.tsx`, `web/components/karigar/keypad-call.tsx`, `web/playwright.config.ts`.
- Note: this checkout's `web/node_modules` is a macOS install; run web suites after a fresh `npm ci`.

## 4. Live calls so far (cap 3, used 1)
- **Call 1 (outbound "due tomorrow", 2 Dec 15:12 IST):** connected, 54 s, Vobiz billed 60 s, `NORMAL_CLEARING`, Sarvam voice (339 chars), Verify ok. No proposal: the caller asked for Hindi and never gave a number of days. Two bugs found afterwards and fixed: English "two more days" was never parsed; in Telugu/Kannada a date that could not be recorded was still announced as recorded.
- Call 2 (inbound keypad) and call 3 (feature phone) not yet run. Latency is not measured yet.

## 5. Patterns adapted from VachLabs (read-only; paths are in `/run/media/siddi/Usage1/vachlabs-main`, re-implemented, nothing copied)
- **Silence/dead air:** escalating idle prompts, second one says goodbye and ends, reset on activity (`api/services/workflow/pipecat_engine_callbacks.py:31-62`; 10 s default `api/schemas/workflow_configurations.py:23`). Ours: 10 s, two re-prompts, goodbye; language menu 8 s; the timer starts only after the prompt has finished playing.
- **Hang-up after the final outcome:** one idempotent "dispose", mute, then graceful end so speech finishes (`api/services/workflow/pipecat_engine.py:843-883`, playback wait `:905-930`). Ours: `Bridge._end_if_done` hangs up after the goodbye has played (not on Plivo); `_hangup` is idempotent.
- **Max call duration:** 300 s default (`workflow_configurations.py:18`, `api/services/pipecat/run_pipeline.py:614-627,950`). Ours: `CALL_MAX_SECONDS`.
- **Barge-in/turn taking:** interruptions on while the bot speaks, per-step `allow_interrupt` (`run_pipeline.py:218-254`, `pipecat_engine.py:962-964`), VAD stop 0.2 s (`run_pipeline.py:891`). Ours: a key press or a finished utterance sends `clearAudio` (`Bridge._barge_in`). Not adopted: interrupting mid-utterance (our VAD waits 700 ms of silence, `app/agent/audio.py`).
- **Language:** idle prompts "in the language the user has been speaking" (`pipecat_engine_callbacks.py:50,58`), STT language per run (`api/services/pipecat/service_factory.py:289-294`), Sarvam TTS language mapping (`:758-789`). Ours: language chosen and saved; Sarvam detects language only while the menu is open.
- **Latency:** their pipeline streams STT/TTS (`service_factory.py:386-420,758-789`). Ours is REST per utterance; adopted only caching of prompt audio and overlapping playback with the next synthesis. Streaming TTS is not adopted (new dependency).
- **Vobiz callbacks ARE signed:** `x-vobiz-signature-v3` + `x-vobiz-signature-v3-nonce`, `base64(HMAC-SHA256(auth_token, baseURL + "." + nonce))` (`api/services/telephony/providers/vobiz/provider.py:199-236,468-481`). We still use the `?k=` token: replace or add this check (open).
- Not adopted: voicemail detection (`run_pipeline.py:985-1026`).

## 6. Open issues
1. Telugu and Kannada wording (prompts, agent script, month and item names) needs a native-speaker check. Agent lines for the inbound AI assistant (key 9) fall back to English in te/kn; the LLM policy (Lyzr) is not configured here.
2. Spoken selection listens only while the language menu is open; every later media frame is dropped untouched. A noisy line could pick a wrong language: the saved choice is changeable with key 9.
3. Agent speech is synthesised live (not cached): each line costs characters and a round trip. Per-turn latency still unmeasured.
4. The task text said "(as in item 5 earlier)"; I read it as: name confirmation, then PIN, then job details (the menu).
5. Transliteration of names via Sarvam has not been run live (tests use a stub); first live use is during a call.
6. Postgres untested for the new column step; mid-call switch in the helpline works before the PIN only (key 9 after sign-in is the AI assistant).
