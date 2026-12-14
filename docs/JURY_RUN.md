# Run the implemented jury experience

Branch: `sai/submission-main`. These instructions describe the implemented screens
and safety controls, not a live messaging launch.

## Public submission entry

Share the **`/welcome`** URL on the dedicated offline demo instance. Judges can
watch the 1:10 overview or 5:00 walkthrough, inspect evidence at **`/why`**, or
choose **Start guided experience** to open a fresh practice shop without credentials.
The new films have English narration and captions. Existing regional introductions
are available in Hindi, Kannada and Telugu.

The guided experience opens the actual phone, owner and worker screens in sequence.
For Telugu recall, choose Telugu on the first call, enter the practice PIN and hear
the jobs. Dial again to hear the saved language and pass the PIN check. The drafting
exercise creates a clearly labelled second practice job. The necklace remains the
reference job for the deadline, settlement and receipt checks.

The latest 15 December acceptance run passed **628 backend, 51 frontend unit and 53
browser tests (732 total)**. The earlier run on d7b9b09 passed 726. The original
walkthrough records an older 704-test run. The latest suite includes both a 375 px
and a 1280 px start-to-finish journey with fresh-shop restart, independent exploration,
and an India-local receipt date regression. It covered anonymous entry and refresh, isolated
tenants, inbound and follow-up Telugu recall, backend payment refusal, and
playback of both films from the welcome page. The films cite the 704-test baseline
that was verified before recording. Media source and playback evidence are under
`video/product/` and `web/public/jury-media/`.

## Open the walkthrough

1. Sign in using the demo credentials shown by the application.
2. Choose **Try jury demo** on the home screen, or **Jury walkthrough** in navigation.
3. Select **Start a fresh demonstration**. This switches this browser to a new
   synthetic shop. It does not wipe or reseed any existing shop.
4. Open **browser phone** and **karigar's receipt** in separate tabs. The displayed
   PIN is a practice credential, not a real worker's PIN.
5. Confirm the receipt; demonstrate the keypad menu and simulated WhatsApp.
6. Ring the browser phone, request two more days, confirm the read-back, then
   approve the pending request on the owner side. The guide requires this before
   enabling the final reference return.
7. Enter the reference return; propose a labour adjustment. On the karigar's
   receipt choose **Disagree**, give a reason, and send it. Settlement is blocked.
8. Propose that the shop absorbs the difference. The worker must approve this
   fresh proposal. The earlier objection remains in history.
9. Verify the ledger and open the job's own receipt code. A new rehearsal creates
   another synthetic tenant; it never invokes the legacy global reset.

The original dashboard remains available. Owner/karigar job pages now also show
replacement terms with old/new values and approve/reject/cancel actions. Agreed
accounting inputs stay unchanged while the proposal is pending. A rejected version
cannot subsequently be approved. Pending changes block conflicting accounting
actions; settled/paid accounting terms cannot be rewritten.
Keypad callers can also review these replacement terms through menu **5** after
PIN entry. The system reads the old and proposed values in the chosen language;
**1** approves, **3** rejects and **2** cancels the review. A replaced proposal
requires a fresh read-back and decision.

## Safe local launch

From the repository root, install the dependencies once and start both services.

```bash
(cd backend && uv sync --frozen)
(cd web && npm ci)
./scripts/run_local_demo.sh
```

After the readiness message, open <http://localhost:3000/welcome>. The launcher
checks the API on `127.0.0.1:8000` and through the website on port `3000`. Ctrl+C
stops the two services it started. If either port is occupied, the launcher exits
with the occupied address. To choose other free ports, pass the web port first and
the API port second, for example `./scripts/run_local_demo.sh 3200 8200`.

The launcher stores SQLite data, uploads, backups and simulator keys under
`backend/data/local-demo/`. It uses simulator messaging, browser calls and a
scripted fallback, with external credentials and schedulers disabled. The backend
factory skips `backend/.env`. Both services bind to loopback.

If an existing web dev process on port `3000` already targets `127.0.0.1:8000`, use
`JURY_PREVIEW_DIR="$PWD/backend/data/local-demo" backend/scripts/run_jury_preview.sh`
to bring up the matching API on a free port `8000`. Check the full path by running
`curl -fsS http://localhost:3000/api/health`.

When Today, jury entry and live updates all fail together, check `/api/health`
through the website and directly on the configured API port. A Next.js proxy error
such as `connect ECONNREFUSED 127.0.0.1:8000` means the web server cannot reach a
listener at that address.

The localhost incident on 15 December returned HTTP 500 for `GET /api/health`,
`GET /api/today`, `POST /api/demo/jury/enter` and `GET /api/stream` through port
`3000`. The Next.js log showed `ECONNREFUSED 127.0.0.1:8000`, and port `8000`
had no listener. The preview on `3100` returned 200 for health through its API on
`8100`. An isolated launcher run on `3317/8317` returned 201 for jury entry, 200
for authenticated Today and a live stream that sent `event: hello`.

## Live integration blockers — checked without sending anything

| Channel | Current blocker / configuration required |
| --- | --- |
| Running demo | `/api/health` reports simulator/browser; speech and LLM are disabled in that process. Local `.env` does not represent those process overrides. |
| Fresh unoverridden local launch | Disk `TELEPHONY_PROVIDER=vobiz` is unsupported by current main, which accepts `browser` or `plivo`. The helper explicitly uses `browser`. No environment file was edited. |
| Meta WhatsApp | `META_WA_TOKEN`, `META_WA_PHONE_NUMBER_ID`, `META_WA_APP_SECRET`, `META_WA_VERIFY_TOKEN` are not set. A real sender, stable public HTTPS webhook, verification and delivery validation are also needed. Leave `WHATSAPP_PROVIDER=simulator` for this demo. |
| OpenWA | `OPENWA_API_KEY`, `OPENWA_SESSION_ID`, `OPENWA_WEBHOOK_SECRET` are not set. A configured service at `OPENWA_URL` and authenticated webhook are required. Kept disabled; not deleted or paired. |
| Plivo calls | `PLIVO_AUTH_ID`, `PLIVO_AUTH_TOKEN`, `PLIVO_NUMBER` are not set. A working number, HTTPS callbacks/stream and explicitly authorized handset validation are required before claiming real calls. |
| Speech/model | `SARVAM_API_KEY`, `GEMINI_API_KEY`, `PIN_PEPPER` are set on disk; `LYZR_API_KEY` is not set. Keys being present is not evidence of provider validity or speech/model quality. The safe preview intentionally blanks external speech/model keys. |

No paid call, external message, provider pairing or model request was made. Jury
start refuses non-simulator/non-browser transports, and jury tenants cannot use
the legacy global clock/reset controls. Real-call dispatch for jury tenants is
also blocked if the provider is later changed.

## Health checks and remaining limits

- New code serves both `/api/health` and `/health` with the same safe response.
  Existing code only served the first, explaining the observed 404. No checked-in
  caller of bare `/health` was found; the exact external probe is not identified.
- Two-party approval is not multiple-factor authentication. Private worker links
  remain bearer capabilities; a role approval is not proof of two independent
  verified human identities.
- Recording payment is a shop's evidence claim. Worker acknowledgement, objections
  and reference matching remain separate; this application does not move money or
  independently certify bank transfers.
- Historical events still replay unchanged. New request paths use pending
  replacements; the seeded historical receipt `3DEF-33F7` remains checkable.
- New translated text is listed for native review in `docs/team/REVIEW_TRANSLATIONS.md`.
  Phone projects in automated browser tests use Chromium emulation, not real Safari.

## Verified implementation checks — 15 December 2026

- Backend: **624 passed** (full suite, including private-link scope, stale/rejected
  amendments, settled/paid immutability, four-language keypad decisions and tenant isolation).
- Frontend unit tests: **35 passed**. Browser tests: **45 passed**, including an
  actual browser-phone PIN/date negotiation in the new jury tenant, blocked
  settlement/payment after disagreement, replacement agreement and mobile welcome.
- Fresh production build, ESLint, TypeScript, Ruff and launcher syntax checks pass.
- Production rate limits stay unchanged at 60 public requests/minute by default.
  Only the isolated browser harness raises its budget for multi-context test bursts.
- No existing test was removed. Earlier new-test timing failure was corrected by
  waiting for the settlement response before inspecting its state; the full rerun passes.
- No live provider validation, external messages/calls or public deployment is claimed.

### Production preview and recovery

A separate development-server failure produced a Turbopack internal error about a garbage-collected task. In that case the API proxy still responded, but the welcome page itself returned HTTP 500. The local launcher builds into `web/.next-local-demo` and starts the compiled site on loopback. It checks the welcome document as well as both health endpoints. The browser regression suite has a separate build directory and simulator database.

Use **Explore the demo shop** for an independent workspace. **Restart guide** provisions a fresh practice shop. Existing records stay in their original workspaces. The phone simulation remembers Telugu after PIN verification. The browser can show the text of each prompt if speech is unavailable.
