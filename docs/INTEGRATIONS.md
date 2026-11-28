# Integrations and deployment

Every integration is optional and switched on by environment variables in `backend/.env`
(copy `backend/.env.example`). With none set, the app runs fully on tested fallbacks.

| Feature | Variable(s) | Without it |
| --- | --- | --- |
| Speech-to-text (owner voice entry, voice notes, phone) | `SARVAM_API_KEY`, `SARVAM_STT_MODEL` (default `saaras:v4`), `SARVAM_STT_MODE` | Browser SpeechRecognition (Chrome, hi-IN); typing always works |
| Text-to-speech (read-back, agent voice) | `SARVAM_TTS_MODEL` (default `bulbul:v3`), `SARVAM_TTS_SPEAKER` | Browser speechSynthesis |
| Extraction, loss note, scale photo, LLM call agent | `GEMINI_API_KEY`, optional `GEMINI_API_KEY_SECONDARY` (used on HTTP 429), `GEMINI_MODEL`, `GEMINI_FAST_MODEL` | Rule-based Hinglish parser, template note, typed weights, scripted agent |
| WhatsApp | `WHATSAPP_PROVIDER=meta`, `META_WA_TOKEN`, `META_WA_PHONE_NUMBER_ID`, `META_WA_APP_SECRET`, `META_WA_VERIFY_TOKEN`, optional `META_WA_TEMPLATE_NAME` | Simulator (messages on the demo phone page) |
| Phone calls | `TELEPHONY_PROVIDER=plivo`, `PLIVO_AUTH_ID`, `PLIVO_AUTH_TOKEN`, `PLIVO_NUMBER`, `PUBLIC_API_URL` (public https URL of the backend) | Browser phone (same agent) |

Model names change often; they are config, not code. Re-check them on build day.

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

- **Backend** (Render, Railway or Fly; needs long-lived connections for SSE): `uv sync --frozen`
  then `uv run uvicorn app.main:create_app --factory --host 0.0.0.0 --port $PORT
  --timeout-graceful-shutdown 5`. Production settings: `APP_ENV=prod`, `DEMO_MODE=false`,
  `SECRET_KEY` (32+ random chars), `SESSION_COOKIE_SECURE=true`, `PUBLIC_WEB_URL`,
  `PUBLIC_API_URL`, `CORS_ORIGINS`. Create a shop: `uv run python -m app.cli create-shop <id>
  "<name>" <passcode> [owner_phone]`. Run one instance (the live-update hub is in-process).
- **Web** (Vercel): set `API_URL=https://<backend>` **at build time** (it becomes the `/api/*`
  rewrite). Everything else is static or client-side.
- Free tiers sleep: open the app and place one test call 10 minutes before presenting.
