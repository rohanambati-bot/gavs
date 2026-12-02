# HANDOFF: Vobiz telephony, keypad helpline, language choice (branch `sai/vobiz-helpline`)

## 1. What exists (plain words)
- **Keypad helpline:** a karigar on a basic phone calls, picks a language, confirms who he is, types a PIN, then hears jobs (1) or dues (2), marks a job ready (3), confirms a parchi (4), or talks to the AI (9). PIN and setup code are never spoken, logged, evented or sent to any AI. 3 wrong tries lock only the helpline for 15 min.
- **Language at the start of every call (helpline and outbound agent):** greeting in the shop's default language, then four options, each in its own language (English 1, Hindi 2, Telugu 3, Kannada 4). A key or the spoken language name picks one (spoken name is the only thing listened to before sign-in). No answer in 8 s: repeat once, then his saved language. The choice is saved on the karigar; next call the menu is skipped and "press 9 to change language" is said once. Then: "Am I speaking with <name>?" (1 yes, 2 no), then PIN, then jobs.
- **Outbound calls (we call him) verify him before saying anything about a job:** language menu, "Am I speaking with <name>?" (1/2), then his 4-digit keypad PIN (same attempt counter and lockout as inbound). Right PIN: only then the agent speaks item, weight, date. No PIN set yet: "Your PIN is not set yet. The shop will help you.", a callback request for the owner, goodbye, hang up. Enforced in code (`agent_calls._run` refuses to run before `open_verified`) on Vobiz calls; Plivo has no keypad and is NOT gated. The HTTP demo phone shows "PIN required: use the keypad helpline" instead of job details.
- **Vobiz callbacks must be signed** (`x-vobiz-signature-v3` + `-nonce`, HMAC-SHA256 over the URL without its query, key = Vobiz auth token; v2 also accepted) AND carry our `?k=` token; otherwise 403, nothing logged. If Vobiz does not actually send these headers on our Application URLs, every call fails closed: check on call 2.
- **Names are spoken in the chosen script** (Sarvam `/transliterate`, cached; Latin spelling if it fails).
- **Owner approvals unchanged:** the AI prepares, people approve. Owner PIN setup/reset are ledger events (`helpline_pin_set`, `helpline_pin_reset`).
- Vobiz added next to Plivo (`TELEPHONY_PROVIDER=vobiz|plivo|browser`). A browser keypad phone (demo only, "call as karigar") runs the same code.

## 2. Run it
- Env (never commit values): `SARVAM_API_KEY`, `PIN_PEPPER` (losing it = every karigar needs an owner reset), `VOBIZ_AUTH_ID`, `VOBIZ_AUTH_TOKEN`, `VOBIZ_NUMBER`, `VOBIZ_WEBHOOK_TOKEN` (32+ chars), `PUBLIC_API_URL`.
- Budget guards: `VOBIZ_CALL_CAP=10` (calls ever connected; 1 used), `CALL_MAX_SECONDS=180` (hard hang-up; also sent to Vobiz as `time_limit`), `SARVAM_DAILY_CHAR_CAP=20000`, `SARVAM_TOTAL_CHAR_CAP=25000` (counted in the DB; demo reset does not refill them).
- Vobiz Application: Answer URL (POST) `https://<tunnel>/api/telephony/vobiz/answer?k=<VOBIZ_WEBHOOK_TOKEN>`, Hangup URL (POST) `.../vobiz/hangup?k=...`. One backend worker only.
- `uv run python -m app.cli helpline-prompts` pre-generates static clips (done: 108 clips cached, about 2.7 MB, gitignored; 5,300 of 25,000 characters used).

## 3. Tests (backend 494 pass, ruff clean; web unchanged since last full run: unit 17, e2e 14)
- Language: key, spoken (4 scripts), timeout default, saved preference, mid-call switch, identity yes/no, outbound menu in the bridge, names (`tests/helpline/test_language.py`, `test_names.py`, `tests/telephony/test_bridge.py`).
- Simulated Telugu and Kannada calls (no network): `docs/SIMULATED_CALLS.md`.
- Web files touched this stretch: `web/tests/e2e/helpline.spec.ts`, earlier `web/app/phone/[token]/phone.tsx`, `web/components/karigar/keypad-call.tsx`, `web/playwright.config.ts`.
- Note: this checkout's `web/node_modules` is a macOS install; run web suites after a fresh `npm ci`.

## 4. Live calls (cap 10; 8 counted, 3 to the test phone that mattered)
- **Call 1 (2 Dec 15:12):** outbound, connected, INR 0.44. **Call 2 (17:51):** locked out at the PIN (caller was never told it), INR 0.88.
- **Unplanned (18:00-18:18):** the running scheduler placed 5 calls itself (2 to the seeded Bapi number +91 98200 00033, which the carrier answered "busy"; 3 to the test phone, INR 1.76). Cause: scheduler on by default and a new job due tomorrow. Fixed below.
- **Call 3 (18:33, job 9, purpose manual):** PIN ok, Gemini brain on all 10 agent turns (p50 1.5 s, max 6.3 s, no errors), proposal 30 Dec saved as pending, Verify ok, INR 1.32. It opened in Telugu because a language had been saved earlier: reset with language hi and clear `lang_chosen:<karigar id>` before recording the Hindi call.
- Guards added after call 3: `VOBIZ_DIAL_ALLOWLIST` (only listed numbers are ever rung, empty = nobody, refusals logged with the last four digits), seeded numbers are `+999...` (not dialable), `SCHEDULER_ENABLED` defaults to false.

## 5. Patterns adapted from VachLabs (read-only; paths are in `/run/media/siddi/Usage1/vachlabs-main`, re-implemented, nothing copied)
- **Silence/dead air:** escalating idle prompts, second one says goodbye and ends, reset on activity (`api/services/workflow/pipecat_engine_callbacks.py:31-62`; 10 s default `api/schemas/workflow_configurations.py:23`). Ours: 10 s, two re-prompts, goodbye; language menu 8 s; the timer starts only after the prompt has finished playing.
- **Hang-up after the final outcome:** one idempotent "dispose", mute, then graceful end so speech finishes (`api/services/workflow/pipecat_engine.py:843-883`, playback wait `:905-930`). Ours: `Bridge._end_if_done` hangs up after the goodbye has played (not on Plivo); `_hangup` is idempotent.
- **Max call duration:** 300 s default (`workflow_configurations.py:18`, `api/services/pipecat/run_pipeline.py:614-627,950`). Ours: `CALL_MAX_SECONDS`.
- **Barge-in/turn taking:** interruptions on while the bot speaks, per-step `allow_interrupt` (`run_pipeline.py:218-254`, `pipecat_engine.py:962-964`), VAD stop 0.2 s (`run_pipeline.py:891`). Ours: a key press or a finished utterance sends `clearAudio` (`Bridge._barge_in`). Not adopted: interrupting mid-utterance (our VAD waits 700 ms of silence, `app/agent/audio.py`).
- **Language:** idle prompts "in the language the user has been speaking" (`pipecat_engine_callbacks.py:50,58`), STT language per run (`api/services/pipecat/service_factory.py:289-294`), Sarvam TTS language mapping (`:758-789`). Ours: language chosen and saved; Sarvam detects language only while the menu is open.
- **Latency:** their pipeline streams STT/TTS (`service_factory.py:386-420,758-789`). Ours is REST per utterance; adopted only caching of prompt audio and overlapping playback with the next synthesis. Streaming TTS is not adopted (new dependency).
- **Vobiz callbacks ARE signed:** `x-vobiz-signature-v3` + `x-vobiz-signature-v3-nonce`, `base64(HMAC-SHA256(auth_token, baseURL + "." + nonce))` (`api/services/telephony/providers/vobiz/provider.py:199-236,468-481`). We still use the `?k=` token: replace or add this check (open).
- Not adopted: voicemail detection (`run_pipeline.py:985-1026`).

- Dead air in the agent conversation: after 10 s "Are you still there?", after 10 more a goodbye and hang-up (`Bridge._ai_idle`; keypad phases already had it). `still_there`, `pin_not_set` clips are cached (116 clips, 5,664 of 25,000 characters used).

## 5b. Gemini call brain (`CALL_BRAIN=gemini|lyzr|script`, default gemini)
- `app/agent/brain.py` + versioned prompt `app/agent/prompts/call_agent.md` (v3). Structured output (say/tool/args/end_outcome), grounding checks, required tool args validated (one retry with the reason), then chain gemini -> lyzr -> script. Past the first turn a failed model hands over to the owner (callback), never to the script. Inbound key 9 uses the same brain.
- Model ladder on 429/5xx/timeout: retry once after 0.8 s, then `GEMINI_FALLBACK_MODEL` (default GEMINI_MODEL), then next policy. Only reason codes logged. Daily cap `GEMINI_DAILY_CAP=500` in a sidecar file (`<db>.requests`).
- Hindi uses documented `language_code` + Hindi voice; names in chosen script; demo seed language hi; `VOBIZ_REQUIRE_SIGNATURE` (default true; set false if live callbacks 403, `?k=` stays).
- Eval: `uv run python -m app.cli brain-eval` (full, ~140 requests) or `--failing` (only last failures). `docs/EVALS.md` has the PASS/FAIL bar (>=90% tool, >=90% date, 0 grounding spoken). Latest: hi, te, kn PASS; en date 67% (one flaky case: model omits the date twice) = FAIL. Lyzr path not run (no key). Gemini used 436 of 500 today; DO NOT run a full eval until the cap resets (next day).
- Video plan: record in Hindi; Telugu and Kannada as "beta" until a native check and the full re-run.

## 5c. Keypad entry rules (found on live call 2) and the call trace
- **PIN / setup code entry** (inbound and outbound, `helpline/machine.py`): prompts say the length and "then #" (en/hi/te/kn). Digits collect; `#` submits; 4 digits (6 for the setup code) plus a 3 s pause submits; more or fewer than the length = a wrong try and the whole buffer is thrown away; `*` clears and asks again without counting. Every attempt starts empty. After a wrong try: "not right, N tries left" (N from the persisted counter, shared by PIN and setup code). Third wrong try: lockout event, then "closed for fifteen minutes, the shop can help you, goodbye", hang up. 8 s of silence while typing: prompt repeated once, then goodbye and hang up; silence never counts as a wrong try. Choosing a new PIN has no tries to lose (wrong length just asks again).
- **Bridge timers now run on a clock** (`Bridge.run`): they used to run only after a quiet second, so on a provider that streams media every 20 ms the silence timers and the 3 s pause never fired.
- **Call trace** (`calls.trace`, additive column; `app/agent/trace.py`): ordered steps with timestamps: `prompt` (key, lang, source cached | live_sarvam | fallback_text | browser_tts | unavailable), `phase` (language, identity, pin, menu, agent, goodbye), `pin` (what, result ok/wrong/locked/cleared/silence/mismatch/saved/short/long, tries_left), `brain` per agent turn (via gemini | fallback_model | lyzr | script | owner | opening, ms, reason codes), `outcome`, `hangup`. Whitelisted keys only, so no digit, PIN or setup code can be stored. Owner sees it on `GET /api/jobs/{id}` (each call) and `GET /api/calls/{id}`. Inbound keypad-only calls have no call row, so no trace until key 9 hands over.
- Prompt clips regenerated for the changed lines: 128 static clips, 2,670 characters this run (8,517 of 25,000 total; 11,483 left today).

## 6. Open issues
1. Telugu and Kannada wording (prompts, agent script, month and item names) needs a native-speaker check. Agent lines for the inbound AI assistant (key 9) fall back to English in te/kn; the LLM policy (Lyzr) is not configured here.
2. Spoken selection listens only while the language menu is open; every later media frame is dropped untouched. A noisy line could pick a wrong language: the saved choice is changeable with key 9.
3. Agent speech is synthesised live (not cached): each line costs characters and a round trip. Per-turn latency still unmeasured.
4. The task text said "(as in item 5 earlier)"; I read it as: name confirmation, then PIN, then job details (the menu).
5. Transliteration of names via Sarvam has not been run live (tests use a stub); first live use is during a call.
6. Postgres untested for the new column step; mid-call switch in the helpline works before the PIN only (key 9 after sign-in is the AI assistant).
