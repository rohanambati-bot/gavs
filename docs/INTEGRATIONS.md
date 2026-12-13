# Integrations and deployment

Every integration is optional and switched on by environment variables in `backend/.env`
(copy `backend/.env.example`). With none set, the app runs fully on tested fallbacks.

| Feature | Variable(s) | Without it |
| --- | --- | --- |
| Speech-to-text (owner voice entry, voice notes, phone) | `SARVAM_API_KEY`, `SARVAM_STT_MODEL` (default `saaras:v4`), `SARVAM_STT_MODE` | Browser recognition in the selected screen language, or typing |
| Text-to-speech (read-back, agent voice) | `SARVAM_TTS_MODEL` (default `bulbul:v3`), `SARVAM_TTS_SPEAKER` | Browser speechSynthesis |
| AI (primary): voice extraction, loss note, call agent, WhatsApp answers | `LYZR_API_KEY`, then `uv run python -m app.cli lyzr-setup` (see below) | Gemini if set, otherwise the rows below |
| Scale photo, and AI backup when Lyzr is unavailable | `GEMINI_API_KEY`, optional `GEMINI_API_KEY_SECONDARY` (used on HTTP 429), `GEMINI_MODEL`, `GEMINI_FAST_MODEL` | Rule-based Hinglish parser, template note, typed weights, scripted agent |
| WhatsApp linked device | `WHATSAPP_PROVIDER=openwa`, `OPENWA_URL`, `OPENWA_SESSION_ID`, `OPENWA_API_KEY`, `OPENWA_WEBHOOK_SECRET` | [OpenWA pilot guide](OPENWA_PILOT.md) |
| WhatsApp Cloud API | `WHATSAPP_PROVIDER=meta`, `META_WA_TOKEN`, `META_WA_PHONE_NUMBER_ID`, `META_WA_APP_SECRET`, `META_WA_VERIFY_TOKEN`, optional `META_WA_TEMPLATE_NAME` | Simulator (messages on the demo phone page) |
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

To use a dedicated linked-device account for a pilot, follow the [OpenWA setup guide](OPENWA_PILOT.md).

For setup from scratch and the physical handset acceptance test, follow the [live phone pilot](LIVE_PHONE_PILOT.md).

Set `WHATSAPP_PROVIDER=meta` and configure the Meta Business number, access token and webhook credentials in the backend environment. Subscribe the number to the messages webhook at `https://<backend>/api/whatsapp/webhook`. Use an authorised test recipient for the first live check. [Meta WhatsApp Business Platform](https://developers.facebook.com/documentation/business-messaging/whatsapp/overview/)

Issuing a job writes the parchi and the outbound notice together. Once the database commits, the outbox wakes and sends the notice. The shop can continue while Meta handles delivery. Issue, top-up, return, settlement, payment and date changes append their notices to the outbox. Update an existing database with the migration role using `uv run python -m app.cli init-db` before restarting. The app displays **queued**, **sending**, **accepted**, **sent**, **delivered**, **read**, or a delivery problem. An interrupted send stays unconfirmed until the provider reports its status. Check the provider before sending a second copy. Practice messages carry the simulator label.

Inside the customer service window, the app sends the notice with supported WhatsApp reply buttons. Outside that window, approve a template with one text body parameter for the full notice and set `META_WA_TEMPLATE_NAME`. Set `META_WA_TEMPLATE_CODES` to the approved translation codes of that same template, such as `{"en":"en_US","kn":"kn"}`. The app will show a template problem if an approved translation for the recipient is unavailable. [Meta interactive templates](https://developers.facebook.com/docs/whatsapp/api/messages/message-templates/interactive-message-templates)

The worker can reply `language` or send **English**, **हिंदी**, **ಕನ್ನಡ**, or **తెలుగు**. New messages use that language. Their saved preference also applies to the keypad call. Previous messages retain their original wording.

## Plivo

The inbound Answer URL is `POST /api/telephony/plivo/inbound`. It returns a bidirectional `<Stream>`
with a short-lived ticket for `/api/telephony/plivo/inbound-stream/{call_ref}`. Owner-initiated calls
use a separate stream route. The bridge handles 8 kHz mu-law, Sarvam speech recognition and synthesis,
and the Lyzr assistant. Indian domestic numbers require business verification. Verify audio and keypad
input on a physical phone during the pilot.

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
  "<name>"`. Run one instance (the live-update hub is in-process).
- **Web** (Vercel): set `API_URL=https://<backend>` **at build time** (it becomes the `/api/*`
  rewrite). Everything else is static or client-side.
- Free tiers sleep: open the app and place one test call 10 minutes before presenting.

### Phones with physical keys

The physical-phone route uses a Plivo number as the carrier and keeps Lyzr as the configured call assistant. With `TELEPHONY_PROVIDER=plivo`, set the carrier credentials, number, `PIN_PEPPER` and `SARVAM_API_KEY` for call audio. Point the number’s Answer URL at `https://<backend>/api/telephony/plivo/inbound` using POST. The inbound webhook verifies the carrier signature. The subsequent stream accepts one connection per call and checks the worker’s PIN before revealing private records. [Plivo signature validation](https://docs.plivo.com/docs/voice/concepts/signature-validation) · [Plivo audio streaming](https://docs.plivo.com/docs/voice-agents/audio-streaming/concepts/audio-streaming-reference)

A caller hears English first if they have no saved preference. On the first call they can press **1** for English, **2** for Hindi, **3** for Telugu or **4** for Kannada. After verifying their PIN, they can press **8** to change language. The verified keypad menu supports **1** open jobs, **2** dues, **3** mark ready, **4** confirm a parchi, **5** settlement, **6** request a person, **7** pay confirmation or objection, **9** voice assistant, and **0** repeat. Settlement and payment read back the recorded terms before accepting an action. The payment menu speaks the latest payment for the selected job.

Keep the Lyzr Studio Voice Guide on its general-help line if it has one. Set `NEXT_PUBLIC_LYZR_HELPLINE_NUMBER` to that separately assigned number when building the web app. A connected carrier and an actual handset test are required to verify real delivery and keypad audio. [Lyzr phone setup](https://docs.lyzr.ai/enterprise/learn/cookbooks/voice-agent-knowledge-base) · [W3C accessible voice menus](https://www.w3.org/WAI/WCAG2/supplemental/patterns/o6p04-voice-menus/)

### Lyzr job dictation

Set `LYZR_DICTATION_ENABLED=true` on the backend to enable the microphone on New job through Lyzr. The shop owner chooses the screen language before recording. The web app sends up to 30 seconds of audio to the signed-in API, which starts a Lyzr voice session with Saaras v4 in the selected Indian locale. This uses the existing Lyzr key. Only the caller's words return to the editable transcript. The owner can listen, correct the text and fill the draft before issuing the job. Weight and purity are read back with their units.

The default daily limit is 25 attempts across shops. Set `LYZR_DICTATION_DAILY_CAP` to change it. A started attempt counts even when the provider fails. This limits sessions, while dollar usage depends on provider billing. Audio recording is disabled in the session configuration. Lyzr still generates a session transcript. Review the workspace's transcript retention and access settings before enabling this for real customer records. [Lyzr transcript documentation](https://docs.lyzr.ai/agent-apis/voiceagents/get-transcript)

The Studio agent **Har Gram Hisab Voice Guide** gives general spoken help. Its configuration lives in `backend/app/integrations/lyzr_voice_guide.json`. For a shop callback, a worker can instead open the practice keypad helpline, enter their PIN and press **6**. The request appears on the shop's Today desk.
