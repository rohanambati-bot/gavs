# WhatsApp simulator investigation

**14 December 2026, approximately 23:10–23:16 IST · branch `sai/submission-main`
at `fb1346c` before this report.**

## Finding

**No current valid-token simulator failure was reproduced.** Both servers are
up, the running web proxy reaches port 8000, and a synthetic worker's thread
returns 200 through both the backend and the website. It contains 24 messages.
Existing targeted tests pass. This does not establish that an unspecified
button/action in the user's particular tab succeeded: no failing request,
browser console error or exact symptom from that tab was supplied.

The most likely explanation is a workflow/expectation mismatch (real WhatsApp
versus the in-app simulator), or the earlier web-server outage. A wrong token
type is a separately reproducible 404. Causes and contrary evidence are ranked
below; none is presented as a proven diagnosis of an unseen user action.

**Scope:** no code, configuration or `.env` edits; no existing server restarted,
killed or reconfigured; no real WhatsApp messages or carrier calls; no push.
Only this report is written in the checkout. Tests used disposable files and
servers in `/tmp`, never the running demo database. Tokens and secrets are not
printed here. Active-demo reproduction used GET requests only.

## 1. Backend availability

Command: `curl --max-time 10 http://127.0.0.1:8000/api/health` with status output.

**HTTP 200.** Response:

```json
{"ok":true,"demo":true,"whatsapp":"simulator","telephony":"browser","speech":false,"llm":false,"lyzr":false}
```

Listener: backend Python PID **153571**, `127.0.0.1:8000`. It was the same PID
at the end of this investigation. No second backend was started on port 8000.

## 2. Web availability and mode

Command: `curl --max-time 15 -o /dev/null -w '%{http_code}' http://127.0.0.1:3000`.

**HTTP 200.** Listener: Next server PID **170899**, port **3000**. Its process
environment reports `NODE_ENV=development`; its parent's argument list includes
`dev`. This is the restarted **development server**, not `next start` serving a
production build. PID 170899 was unchanged at the end.

The earlier Next/Turbopack crash was real, but the website is responding now.
The crash log's missing internal task reference is different from a simulator
API error; this investigation did not clear its cache or restart it.

## 3. Active provider and configuration presence

**`WHATSAPP_PROVIDER=simulator`** is explicitly set in the running backend's
environment and confirmed by `/api/health`. `DEMO_MODE` is active and
`SCHEDULER_ENABLED=false`. Code default: `backend/app/config.py:Settings.whatsapp_provider`
(line 104); factory: `backend/app/integrations/whatsapp.py:make_whatsapp`.

Presence checks combined the running backend's environment with the existing
`.env` values using environment precedence, without instantiating Settings or
printing any credential values:

| Setting | Presence |
| --- | --- |
| `META_WA_TOKEN` | not set |
| `META_WA_PHONE_NUMBER_ID` | not set |
| `META_WA_APP_SECRET` | not set |
| `META_WA_VERIFY_TOKEN` | not set |
| `OPENWA_API_KEY` | not set |
| `OPENWA_SESSION_ID` | not set |
| `OPENWA_WEBHOOK_SECRET` | not set |

No missing Meta/OpenWA credential is required for the simulator. Changing to
those providers would change the requested operating mode, not fix this demo.

## 4. Simulator paths and callers

`backend/app/api/channels.py` mounts an `/api` router. All three worker routes
use a **karigar portal token**, not a job's parchi token.

| File and function | Route / purpose |
| --- | --- |
| `backend/app/api/channels.py:sim_thread` (144–152) | `GET /api/sim/whatsapp/{token}`: worker, shop, language and latest 80 messages. |
| `channels.py:sim_send` (155–164) | `POST /api/sim/whatsapp/{token}/send`: text or button reply to `handle_inbound`. |
| `channels.py:sim_voice` (167–178) | `POST /api/sim/whatsapp/{token}/voice-note`: multipart audio and optional browser transcript. |
| `channels.py:_require_simulator` (119–121) | Send/voice routes require demo mode and provider simulator; otherwise 404 “the WhatsApp simulator is off”. |
| `channels.py:_karigar_by_token` (136–141) | Resolves an active worker; wrong/erased token returns 404 `no_link`. The GET thread checks the token but does not itself call `_require_simulator`. |
| `channels.py:_thread` (124–133) | Reads `messages`, newest 80 then chronological display; no external messaging request. |
| `backend/app/services/directory.py:find_by_portal_token` (179) | Hash lookup of the private worker link; excludes erased workers. |
| `backend/app/services/links.py:portal_token/parchi_token` | Separate HMAC purposes for worker portal and job receipt; they are not interchangeable. |
| `backend/app/services/inbound.py:handle_inbound/_button/_command/complete_confirmation` | Shared command/button/confirmation processing for simulator and provider adapters. Confirms job/version and sender scope. |
| `backend/app/integrations/whatsapp.py:SimulatorWhatsApp.send` (74–75) | Returns synthetic sent status and a simulated message ID; no HTTP call to WhatsApp. |
| `backend/app/services/notify.py:queue/dispatch` | Records notices in `messages`, dispatches through the selected adapter and publishes updates. A database read showed **44 messages**, all provider `simulator`, status `sent`; no failed messages in that snapshot. |
| `web/app/phone/[token]/page.tsx:PhonePage` | Page `/phone/{portal-token}`, metadata “Karigar phone (demo)”; renders `PhoneScreen`. |
| `web/app/phone/[token]/phone.tsx:PhoneScreen` (58) | `useSWR` GET thread, polling every 3500 ms. WhatsApp tab renders `WaThread`; displays API errors through `errorText`. |
| `phone.tsx:changeLanguage` (93–103) | POST same `/send` route with the selected language's name, then revalidate thread. A language change is a write; not tried against the user's running demo. |
| `web/components/karigar/wa-thread.tsx:WaThread/send` (29, 47–59) | Text composer and action buttons POST `/send`; error shown in the component, then `onSent` refreshes data. |
| `wa-thread.tsx:voiceNote` (62–90) | POST `/voice-note`, using MediaRecorder and optional browser recognition; renders microphone/error feedback. |
| `web/lib/api.ts:api/fetcher` | Same-origin `fetch('/api/...')`, with cookies and no-store; parses non-2xx API error messages. |
| `web/lib/live.ts:useLive` / `PhoneScreen` | SSE `/api/stream/k/{portal-token}` triggers refresh; polling remains a fallback. |
| `backend/app/api/demo.py:state` and `web/app/(owner)/demo/demo.tsx:DemoScreen` | `/api/demo/state` supplies `ramesh_phone_url`; Demo opens/links the browser phone. Use this current link. |

Related owner paths: `channels.py:sim_owner_thread` serves `GET /api/sim/owner`
and `sim_owner_send` serves `POST /api/sim/owner/send`, both owner-authenticated;
the latter also requires simulator mode. `web/lib/hooks.ts:useOwnerLive` includes
`/api/sim/owner` in its revalidation keys. No dedicated owner-thread composer
calling these owner routes was found in the current web components. The worker
simulator is on `/phone/...`, not the ordinary `/k/...` worker home or `/p/...`
single-job receipt page.

## 5. Web API target

`web/next.config.ts:5` reads
`process.env.API_URL ?? 'http://127.0.0.1:8000'`; `rewrites()` proxies
`/api/:path*` to `${API_URL}/api/:path*`. `web/lib/api.ts` does not construct an
independent API host; the browser calls its current web origin.

- Running web process: **`API_URL` not set**, so the code fallback is port 8000.
- No web `.env*` API_URL override was found in the checked development files.
- **Active** `.next/dev/routes-manifest.json`: destination
  **`http://127.0.0.1:8000/api/:path*`**.
- `curl http://127.0.0.1:3000/api/health`: **200**, same provider/health JSON as
  direct port 8000. This confirms the actual running proxy path.
- **Inactive** `.next/routes-manifest.json` contains port **8100**, left by an
  earlier production test build. It is not the dev manifest in use. The isolated
  `web/build` test artifact also intentionally targets 8100. Starting a
  production server with a test build without rebuilding for 8000 would be a
  separate configuration error; it does not explain today's successful dev requests.

## 6. Existing WhatsApp-related tests

To avoid changing the checkout, generated caches, current settings or current
data, tracked source at `fb1346c` was copied to a disposable `/tmp` directory,
excluding `.env`. The locked dependencies were reused, without installation.
Backend bytecode/cache writes were disabled and test databases went to `/tmp`.
Browser tests used a copy of the existing tested `web/build` production artifact,
not a new build and not the active dev server. Disposable Playwright servers used
8100/3100 and their normal lifecycle; the existing 8000/3000 processes were not
stopped or restarted. External keys were empty, WhatsApp simulator selected,
telephony browser selected and scheduler off.

**Backend: 8 executed, 8 passed, 0 failed**, 4.74 s; one existing Starlette/httpx
deprecation warning. Exact tests:

1. `tests/api/test_api_flow.py::test_whatsapp_simulator_buttons_and_commands`
2. `tests/api/test_delivery_channels.py::test_whatsapp_language_choice_changes_the_next_receipt`
3. `tests/integration/test_lifecycle.py::test_full_lifecycle`
4. `tests/integration/test_lifecycle.py::test_dispute_by_voice_note_text_then_correction`
5. `tests/integration/test_lifecycle.py::test_button_from_another_number_is_ignored`
6. `tests/integration/test_lifecycle.py::test_commands_kaam_baaki_record`
7. `tests/api/test_manual_workflows.py::test_voice_note_demo_rounds_and_call_cleanup`
8. `tests/unit/test_submission_defaults.py::test_demo_defaults_to_simulator_even_with_openwa_credentials`

**Browser: 1 executed, 1 passed, 0 failed**, 17.8 s, no retries:
`tests/e2e/demo-story.spec.ts` —
“issue → judge confirms → agent call → return → loss → two approvals → paid → tamper caught”.
This is the existing integrated browser-phone/parchi workflow, not a dedicated
test of every text-composer error state. The backend tests exercise simulator
buttons, commands and voice-note contracts. No failing test names to list.
The browser run's “prompt audio unavailable: SpeechUnavailable” warnings are
expected with speech credentials disabled, not simulator delivery failures.

## 7. Read-only curl reproduction against the running demo

A current **synthetic Ramesh portal token** was resolved privately, verified
against its stored hash using a read-only SQLite connection, and passed to curl
through stdin. Neither token nor signing secret was printed. No POST was made to
the active demo: posting a reply would change its message/event records.

| Request | Status | Result |
| --- | --- | --- |
| `GET http://127.0.0.1:8000/api/sim/whatsapp/{current-portal-token}` | **200** | provider simulator, 24 messages. |
| Same GET via `http://127.0.0.1:3000` | **200** | Same thread and message count through the web proxy. |
| Backend simulator GET using an existing job's **parchi** token instead | **404** | Wrong token type; body below. |
| `GET /api/sim/whatsapp/not-a-real-link` | **404** | Invalid link; same error body. |

Successful response, **selected fields only**, long message history truncated
and private links omitted:

```json
{
  "name": "Ramesh",
  "language": "en",
  "shop": "Sharma Jewellers",
  "provider": "simulator",
  "messages": [
    {"kind":"payment_receipt","body":"💸 Payment recorded: ₹9,900.00 (UPI), 5 Nov\nStill owed: ₹0.00\nReceipt code: DFF5-079B","status":"sent","error":null}
  ],
  "language_chosen": false
}
```

Full response contained 24 messages; the quoted payment is **seeded data**, not a
transfer performed during this investigation. Error response, complete:

```json
{"error":{"code":"no_link","message":"this link is not valid"}}
```

Thus the invalid-link failure is reproducible; the user's current failure with
an otherwise valid simulator link is not. Their exact failing action remains unknown.

## 8. Backend request logs

Read the existing backend's captured stdout without restarting it. Relevant
lines, with already-masked private tokens and client ports omitted:

```text
"GET /api/sim/whatsapp/*** HTTP/1.1" 200 OK
"GET /api/sim/whatsapp/*** HTTP/1.1" 200 OK
"GET /api/sim/whatsapp/*** HTTP/1.1" 404 Not Found
"GET /api/sim/whatsapp/*** HTTP/1.1" 404 Not Found
```

These correspond to the two successful reads and the two deliberate wrong-token
checks above. **No traceback, 500, dispatch exception or valid-token simulator
error was observed from these requests.** Earlier log entries include repeated
`GET /health` 404 and an earlier login 422. The configured health path is
`/api/health`; those lines do not establish a WhatsApp failure and were not caused
by a simulator send in this investigation.

## Ranked causes and smallest fixes — not applied

| Rank | Candidate | Evidence for | Evidence against / limit | Smallest response |
| --- | --- | --- | --- | --- |
| 1 | Wrong expectation or view: expecting a real WhatsApp message, or not opening the browser simulator | Provider is simulator; Meta/OpenWA credentials absent; all 44 stored notices are synthetic sent messages. UI labels such as `job.new.issue_hint` and the login description say “on WhatsApp” without always repeating simulator, so the confusion is plausible. | We have not seen the user's exact action or error; cannot prove this is what happened. | Open **Demo → Ramesh's phone → WhatsApp** using its current link. Keep simulator mode. If desired later, make owner-facing copy say “demo inbox” while provider is simulator; no such change made here. |
| 2 | Earlier frontend/Turbopack outage interrupted the demo | Confirmed earlier Next dev crash; without port 3000, the page and same-origin requests cannot work even while backend survives. | User has restarted it; root, health proxy and valid thread now return 200. | With the web server already up, reload the tab and reopen the current demo-phone link. No backend restart or provider change indicated. |
| 3 | Wrong, stale or erased private link; parchi token confused with portal token | Existing job/parchi token reproduces 404 `no_link`; route explicitly resolves a worker portal hash. | Correct current worker portal succeeds; no supplied failing URL to compare. A stale link was not independently observed. | Use the current phone URL supplied by the Demo page. Do not transplant `/p/` tokens into `/phone/` or `/api/sim/whatsapp/`. |
| 4 | API target mismatch after starting a production test artifact | Inactive production manifest points to 8100. A test build served against only backend 8000 would fail. | Current server is dev, active rewrite is 8000 and proxied thread returns 200. **Ruled out for the observed running dev process.** | Only if switching to production later, rebuild the intended artifact with `API_URL=http://127.0.0.1:8000` and serve that artifact. Do not rebuild/restart merely on this speculation. |

**Top-cause fix requires no code or configuration change:** use the in-app
simulator inbox, not the real WhatsApp application. If that is already the view
that fails, the next needed evidence is its visible error or the failed request's
method/status and action (without its private token). Do not enable Meta/OpenWA
or add paid credentials to conceal an unconfirmed failure.

## Expected simulator behaviour and remaining limits

- Messages are database records rendered in a browser, not external deliveries.
  `sent` is a simulated adapter result, not a WhatsApp handset receipt.
- Seeded `+999...` numbers are intentionally non-dialable. A real phone number in
  the directory still would not make the simulator send to the real WhatsApp app.
- Workers/jobs have different private links. A receipt page is not the inbox.
- Language selection posts a simulator reply; polling and SSE refresh the thread.
  An old/stale button can be rejected or require the current parchi version.
- Missing speech/LLM keys mean browser/typed/scripted fallbacks; they do not
  disable plain simulator messages. Speech recognition accuracy was not measured.
- Background reminders stay off with the scheduler disabled; notices for explicit
  job actions are a separate mechanism.
- Read-only verification on the current server cannot prove every mutating send
  action succeeds there. Those writes were tested only against disposable data.

**End state:** existing backend PID 153571 and web PID 170899 still listening
on 8000/3000. No configuration, `.env`, app code, original test files or demo data
was intentionally modified. This report is the only checkout change to commit.
