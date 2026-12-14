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

The 15 December acceptance run passed **627 backend, 49 frontend unit and 50
browser tests (726 total)**. It covered anonymous entry and refresh, isolated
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

The existing running servers were not restarted or killed. The already-running
backend will retain its old routes until restarted with the new code.

```bash
# From repository root, after an authorized stop of the old port-8000 process:
backend/scripts/run_jury_preview.sh
# Separate terminal; normal app port remains 3000:
cd web
npm run dev
```

The backend helper uses `backend/data/jury-preview/` for its own SQLite database,
uploads, backups and preview-only keys. It overrides the stale provider selection
without editing `.env`, blanks external credentials and forces simulator messaging,
browser calls, scripted fallback and disabled schedulers. It accepts an optional
port for a separate review instance; the normal application defaults are unchanged.
It binds loopback and is not a public production deployment script.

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
