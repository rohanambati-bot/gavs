# HANDOFF: Vobiz telephony + keypad helpline (branch `sai/vobiz-helpline`, from main@39308c0)

## 1. What was built (plain words)
- **A karigar with a basic keypad phone can call a number and manage his gold records without an app.** The system knows him by his phone number, then asks for a 4-digit PIN typed on the keypad. Nothing he types is ever spoken, stored in clear, or sent to any AI.
- **Menu:** 1 = hear my jobs, 2 = hear what I am owed, 3 = tell the shop a job is ready, 4 = confirm a parchi, 9 = talk to the AI assistant, 0 = hear the menu again. For 3 and 4 the system reads the job back and he presses 1 to confirm or 2 to cancel.
- **First time:** the owner gets a one-time 6-digit code from the app and gives it to the karigar. He calls, types the code, then sets and repeats his own PIN.
- **Safety:** three wrong tries lock the helpline for 15 minutes (WhatsApp and the web parchi keep working). Setting a PIN, an owner reset, sign-ins and lockouts are all written to the tamper-evident ledger, so an owner cannot quietly reset a PIN and confirm as the karigar. The AI never changes weights or money; the helpline only reads, marks "ready", or confirms a parchi.
- **Phone provider:** Vobiz is added next to Plivo. One setting picks which (`TELEPHONY_PROVIDER=vobiz|plivo|browser`).

## 2. Files changed (all under `backend/`)
- **Telephony (A):** `app/telephony/{base,plivo,vobiz,bridge,__init__}.py`, `app/agent/plivo.py` (thin re-export), `app/api/channels.py` (Vobiz routes), `app/config.py`, `app/context.py`, `app/agent/calls.py` (provider seam only), `.env.example`.
- **Helpline (B):** `app/helpline/{ports,machine,prompts,service}.py`, `app/cli.py` (`helpline-prompts`).
- **Auth and data (C):** `app/db.py` (5 `karigars` columns, `pin_setup_codes`, additive startup step), `app/services/pin.py`, `app/domain/job.py` (5 new event types), `app/services/{store,jobs,views,directory}.py`, `app/api/owner.py`, `app/i18n.py`.
- **Lead:** `app/main.py` (log redaction), fixes in `bridge.py`, `machine.py`, `service.py`, `prompts.py`.
- **Tests:** `tests/{telephony,helpline,auth}/`, `tests/integration/test_helpline_flow.py`, `tests/integration/test_no_secret_logging.py`, `tests/fixtures/vobiz/`.

## 3. Run it
- Backend as before (`README.md`). New env vars (all empty in `.env.example`): `PIN_PEPPER` (helpline refuses to start without it; **losing it means every karigar needs an owner reset**), `VOBIZ_AUTH_ID`, `VOBIZ_AUTH_TOKEN`, `VOBIZ_NUMBER`, `VOBIZ_WEBHOOK_TOKEN` (32+ random chars).
- Switch: `TELEPHONY_PROVIDER=plivo` behaves as before; `=vobiz` needs all four Vobiz vars. Run one API worker (inbound sessions wait in memory).
- Vobiz console: create an Application, Answer URL `https://<PUBLIC_API_URL>/api/telephony/vobiz/answer?k=<VOBIZ_WEBHOOK_TOKEN>` (POST), Hangup URL `.../api/telephony/vobiz/hangup?k=...` (POST), attach the number to it. Do not paste these URLs in chat or logs.
- **No prompt audio has been generated.** `uv run python -m app.cli helpline-prompts` makes the static prompts with Sarvam (paid); run it only once approved. Without audio the call falls back to Vobiz's own text-to-speech.

## 4. Test results (branch, 2026-12-02)
- Backend **335 passed** (220 existing + 115 new); ruff clean.
- Web unit **17 passed**; eslint, typecheck clean; e2e **12 passed** (run from a clean clone, see 6.1).
- Five new tests were checked to fail without the review fixes (timer, goodbye, key cut-off, log redaction).

## 5. What Rohan must build (app, not done here)
Endpoints (login required; karigar must belong to the shop; both return `{"code":"123456","expires_at":"..."}`, **shown once, never retrievable**):
- `POST /api/karigars/{id}/pin-setup-code`: "Give PIN code" button. Does not change an existing PIN.
- `POST /api/karigars/{id}/pin-reset`: "Reset PIN" (confirm dialog; clears the PIN and unlocks, returns a new code). Writes a ledger event.
- The karigar summary (`GET /api/karigars`, `/api/karigars/{id}`) gained `pin_set` and `pin_locked`: show "PIN set / not set / locked".
- Show the code large with "tell him: call <helpline number>, press the code, then choose a PIN"; code valid 24 h.

## 6. Open issues and unverified
1. **Web `node_modules` in this checkout is a macOS install** (`lightningcss-darwin-arm64`), so `npm test`/`build` fail here; a fresh `npm ci` fixes it. Not touched.
2. **Nothing has run against live Vobiz, Sarvam or Lyzr.** Unverified against Vobiz docs: webhook signing (none documented; we use `?k=`), whether Vobiz text-to-speech can play while a stream is open, `start.mediaFormat` rate use, whether `To`/`from` numbers want a `+`.
3. **Feature-phone digits:** Vobiz reports only out-of-band keypresses. Test on a real keypad phone (Phase 3).
4. A setup code is used up when typed. If the call drops before the PIN is saved, the owner issues a new code.
5. Lockout is per karigar: a spoofed caller ID can lock him out for 15 minutes. The "tries left" number is not spoken (the count spans calls).
6. Postgres untested for the new column step and row locks. `uvicorn --log-level debug` may print WebSocket frames; keep the default level in production.
7. Owner PIN setup is not an event; reset and the karigar's set are.
