# Integrations and deployment

Every integration is optional and switched on by environment variables in `backend/.env`
(copy `backend/.env.example`). With none set, the app runs fully on tested fallbacks.

| Feature | Variable(s) | Without it |
| --- | --- | --- |
| Speech-to-text (owner voice entry, voice notes, phone) | `SARVAM_API_KEY`, `SARVAM_STT_MODEL` (default `saaras:v4`), `SARVAM_STT_MODE` | Browser SpeechRecognition (Chrome, hi-IN); typing always works |
| Text-to-speech (read-back, agent voice) | `SARVAM_TTS_MODEL` (default `bulbul:v3`), `SARVAM_TTS_SPEAKER` | Browser speechSynthesis |
| AI (primary): voice extraction, loss note, call agent, WhatsApp answers | `LYZR_API_KEY`, then `uv run python -m app.cli lyzr-setup` (see below) | Gemini if set, otherwise the rows below |
| Scale photo, and AI backup when Lyzr is unavailable | `GEMINI_API_KEY`, optional `GEMINI_API_KEY_SECONDARY` (used on HTTP 429), `GEMINI_MODEL`, `GEMINI_FAST_MODEL` | Rule-based Hinglish parser, template note, typed weights, scripted agent |
| WhatsApp | `WHATSAPP_PROVIDER=meta`, `META_WA_TOKEN`, `META_WA_PHONE_NUMBER_ID`, `META_WA_APP_SECRET`, `META_WA_VERIFY_TOKEN`, optional `META_WA_TEMPLATE_NAME` | Simulator (messages on the demo phone page) |
| Phone calls | `TELEPHONY_PROVIDER=browser` (default): the demo phone page rings; the karigar picks his language, says it is him and types his PIN on the keypad, then the agent takes the call on the call screen. `PIN_PEPPER` (dev keeps one in `data/pin_pepper.key`). `CALL_BRAIN=lyzr` (default), `gemini` or `script` | Optional `TELEPHONY_PROVIDER=plivo` with `PLIVO_AUTH_ID`, `PLIVO_AUTH_TOKEN`, `PLIVO_NUMBER`, `PUBLIC_API_URL`: written, not run live. |

Model names change often; they are config, not code. Re-check them on build day.

## Lyzr Agent Studio (primary AI)

1. In Lyzr Studio copy your API key into `backend/.env` as `LYZR_API_KEY=...` (never commit it).
2. `cd backend && uv run python -m app.cli lyzr-setup` creates four agents in your account (Job Reader,
   Loss Note Writer, Call Agent, WhatsApp Helper; defined in `app/integrations/lyzr_agents.py`, model
   `LYZR_MODEL`, default `gpt-4o-mini`) and saves their ids in the database. Restart the backend.
3. `uv run python -m app.cli lyzr-check` sends one tiny request to each agent (4 runs).
4. `uv run python -m app.cli lyzr-eval` runs the live accuracy check on a throwaway copy of the demo
   shop (about 70 runs): voice sentences with known answers, scripted phone calls, WhatsApp questions.
   It prints right / blank / **WRONG** per field and seconds per call turn. Target: zero WRONG.

How it is wired, and why the answers can be trusted:

- Every request is stateless (fresh `session_id`); our database holds the conversation.
- Lyzr never runs our tools. The call agent replies with JSON asking for a tool; our code runs it,
  scoped to the karigar on the line, and sends the result back. Tools can only read, add notes and
  propose dates; nothing can change a weight or money.
- Code checks, not prompts: every number the AI says or writes must already be in the facts
  (`app/domain/grounding.py`), or the reply is dropped for the template/script; voice fields where the
  AI and the rule parser disagree are left blank for the owner; a date is saved only after the agent
  read it back and the karigar said yes, and only within 90 days; blame words are blocked.
- Fallback order: Lyzr → Gemini → rules and script. Timeouts (`LYZR_TIMEOUT_S`, 12 s), errors,
  out-of-credits and a daily run cap (`LYZR_DAILY_RUN_CAP`, 400) all fall through. Settings shows
  runs used today, the last reply time and the last error.
- Not on Lyzr: reading the scale photo (Lyzr's docs don't describe image input), so that stays on
  Gemini or typed weights.

Calls: `CALL_BRAIN=lyzr` makes the Call Agent the first brain on every call (Gemini, then the fixed script,
take a turn it cannot answer). If Lyzr fails after the karigar has spoken, the agent asks the owner to call him
back instead of guessing, and the agent desk lists it under Recovered.

On a server: reuse the four agents that already exist. `uv run python -m app.cli lyzr-ids` on the laptop prints
them as `LYZR_AGENT_*` lines for the server's env file; running `lyzr-setup` there would create duplicates.

Credits: Lyzr bills per agent run plus model tokens. Read the real cost off the credit counter in
Studio after `lyzr-eval` rather than trusting an estimate.

### Showing more of Lyzr to judges (by hand in Studio, P2-2)
- **Responsible AI on the WhatsApp Helper.** In Studio, open the agent and attach a Responsible AI policy with PII
  redaction and a prompt-injection threshold. Our own code checks stay in place either way (numbers must come from
  the facts, the reply's script must match the language, letter-style notes are rejected).
- **Traces.** During questions, open Studio's traces for the Call Agent to show each run's latency and cost.
- Lyzr Voice lists Twilio, Telnyx and Plivo as phone providers; this app keeps its own call pipeline (the browser
  phone, or Plivo), with Lyzr as the brain.

## WhatsApp Cloud API

1. Meta developer app → WhatsApp → test number; add the karigar phone as a test recipient.
2. Webhook URL: `https://<backend>/api/whatsapp/webhook`, verify token = `META_WA_VERIFY_TOKEN`;
   subscribe to `messages`.
3. Free-form and button messages only work within 24 hours of the karigar's last message. Before
   the demo, send "hi" from the karigar phone. Outside the window the app sends
   `META_WA_TEMPLATE_NAME` (one body parameter) if set, otherwise marks the message
   `window_closed` and the job page tells the owner to share the parchi link instead.

## Plivo

Set the variables above; the backend's answer URL returns a bidirectional `<Stream>` to
`wss://<backend>/api/telephony/plivo/stream/{call}`. The bridge does end-of-utterance detection on
8 kHz mu-law, Sarvam STT, the agent, Sarvam TTS at 8 kHz, and `playAudio` back. **Not yet run
against a live number** — test it early; the browser phone is the fallback. Indian numbers need
business verification, which can take days.

## Database

Local dev uses SQLite (`backend/data/hgh.db`). For Supabase/Postgres:

```bash
cd backend && uv run python -m app.cli print-sql > schema.sql   # paste into the SQL editor
```

Then set `DATABASE_URL=postgresql+psycopg://...`. Create the app's own role without `UPDATE`,
`DELETE` or `TRUNCATE` on `events`. The Demo controls' insider-edit and reset need
`DATABASE_ADMIN_URL` on Postgres. Run the test suite against Postgres with
`TEST_DATABASE_URL=postgresql+psycopg://... uv run pytest`.

## Deploying

The public demo runs on one server behind Caddy: see [deploy/README.md](../deploy/README.md) (`setup.sh`, the
Caddyfile, systemd units and an env template with names only). One host is needed because the browser phone opens
a WebSocket on the page's own host, which Vercel rewrites do not carry. `DEMO_NIGHTLY_RESET=true` re-seeds the
demo every night at `DEMO_RESET_HOUR` (3 am).

For a real shop later:

- **Backend** (Render, Railway or Fly; needs long-lived connections for SSE): `uv sync --frozen`
  then `uv run uvicorn app.main:create_app --factory --host 0.0.0.0 --port $PORT
  --timeout-graceful-shutdown 5`. Production settings: `APP_ENV=prod`, `DEMO_MODE=false`,
  `SECRET_KEY` (32+ random chars), `SESSION_COOKIE_SECURE=true`, `PUBLIC_WEB_URL`,
  `PUBLIC_API_URL`, `CORS_ORIGINS`. Create a shop: `uv run python -m app.cli create-shop <id>
  "<name>" <passcode> [owner_phone]`. Run one instance (the live-update hub is in-process).
- **Web** (Vercel): set `API_URL=https://<backend>` **at build time** (it becomes the `/api/*`
  rewrite). Everything else is static or client-side.
- Free tiers sleep: open the app and place one test call 10 minutes before presenting.

### Phones with physical keys

The browser helpline accepts digits, star and hash from a physical keyboard or the on-screen pad. To offer an ordinary dial-in number, assign an inbound number to a Lyzr Voice Agent and test it with a real handset. Set NEXT_PUBLIC_LYZR_HELPLINE_NUMBER to that verified number in international format when building the web app. The worker portal then displays the number and a dial button. This link opens the telephone dialler. Connecting the hosted agent to private ledger data requires a verified caller identity and a tested DTMF integration. Keep that line limited to general assistance until both checks pass. Confirm number availability and carrier charges in the Studio account. [Lyzr voice and telephony guide](https://docs.lyzr.ai/enterprise/learn/cookbooks/voice-agent-knowledge-base)

For field acceptance, ask a first-time caller to choose a language, recover from a wrong key and request assistance without looking at the screen. Check that a user who pauses can hear the prompt again. [W3C accessible voice menus](https://www.w3.org/WAI/WCAG2/supplemental/patterns/o6p04-voice-menus/)

### Lyzr job dictation

Set `LYZR_DICTATION_ENABLED=true` on the backend to enable the microphone on New job through Lyzr. The shop owner chooses the screen language before recording. The web app sends up to 30 seconds of audio to the signed-in API, which starts a Lyzr voice session with Saaras v4 in the selected Indian locale. This uses the existing Lyzr key. Only the caller's words return to the editable transcript. The owner can listen, correct the text and fill the draft before issuing the job. Weight and purity are read back with their units.

The default daily limit is 25 attempts across shops. Set `LYZR_DICTATION_DAILY_CAP` to change it. A started attempt counts even when the provider fails. This limits sessions, while dollar usage depends on provider billing. Audio recording is disabled in the session configuration. Lyzr still generates a session transcript. Review the workspace's transcript retention and access settings before enabling this for real customer records. [Lyzr transcript documentation](https://docs.lyzr.ai/agent-apis/voiceagents/get-transcript)

The Studio agent **Har Gram Hisab Voice Guide** gives general spoken help. Its configuration lives in `backend/app/integrations/lyzr_voice_guide.json`. For a shop callback, a worker can instead open the practice keypad helpline, enter their PIN and press **6**. The request appears on the shop's Today desk.
