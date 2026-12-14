# Submission feature evidence

Verified on `sai/submission-main`, 14 December 2026. This is a code-and-test
review of the submission, not carrier, handset, WhatsApp delivery or model-quality
certification. All demo records are synthetic. Keep `WHATSAPP_PROVIDER=simulator`,
`TELEPHONY_PROVIDER=browser`, `SCHEDULER_ENABLED=false` and external keys blank for
the no-cost walkthrough. Earlier Vobiz recordings do not verify main's Plivo path.

## 1. Does “both approve every change; either rejection cancels it” exist?

**NO, as a general rule.** Do not describe it as an authentication mechanism or
a universal two-party veto. The implemented rules differ by operation:

| Operation | Request / approve / reject / apply | Verdict and tests |
| --- | --- | --- |
| Settlement | `backend/app/services/jobs.py:propose_settlement` (line 452) creates a proposal and the owner's approval together. `karigar_settlement` (489) approves or disputes that version. `backend/app/domain/job.py:apply_event` handles `SETTLEMENT_PROPOSED`, `SETTLEMENT_APPROVED`, `SETTLEMENT_DISPUTED` (406–450). State becomes Settled only with both approvals. A dispute blocks that version until the owner proposes new terms; it is preserved in the record, not deleted. | **YES: two approvals for a settlement. NO: a symmetric either-party cancellation endpoint.** `backend/tests/unit/test_job_state.py:test_settlement_needs_both_approvals`, `test_one_side_cannot_approve_for_the_other`, `test_karigar_dispute_blocks_settlement_until_a_new_proposal`; browser `web/tests/e2e/demo-story.spec.ts`. |
| Agent-requested date | `jobs.py:propose_due_date` (283) appends a pending request. `decide_due_date` (320) is the owner's decision. Approval appends `DUE_DATE_CHANGED`; rejection appends `DUE_DATE_REJECTED` and retains the old date. `backend/app/agent/tools.py:ToolBox.propose_due_date` requests, never applies. | **Owner approval, not a universal two-party veto.** `test_job_state.py:test_agent_can_only_propose`, `test_only_one_pending_date_change`; `backend/tests/unit/test_agent.py:test_two_more_days_is_repeated_back_then_proposed_with_risk`. |
| Owner's direct date edit | `jobs.py:set_due_date` (346), exposed by `backend/app/api/owner.py:jobs_due_set` (390), changes a date as the owner and notifies the worker. It refuses while a proposal is pending. | **No worker approval required.** This alone disproves a blanket both-must-approve claim. The path is exercised by `backend/tests/api/test_pilot_workflows.py:test_two_staff_are_attributed_and_revocation_blocks_existing_cookie`. Authorized operational staff can also take this owner-role action. |
| Receipt and corrections | `jobs.py:issue_job`, `correct`, `karigar_confirm`, `karigar_dispute`; reducer receipt/version rules. Owner issues; worker confirms or disputes the current version. Corrections append rather than overwrite, and some changes require a fresh receipt confirmation. | **Versioned confirmation, not approval of every possible change.** `test_job_state.py:test_dispute_then_correction_then_confirm`, `test_top_up_needs_a_new_confirmation`, `test_return_correction_reopens_the_loss_check_and_voids_settlement`. |

**Pitch wording:** “Settlements need both approvals. A karigar can dispute the
terms. When the assistant requests a new deadline, the owner decides.”

## 2. Eight features: safe claim, implementation, test and short demonstration

Each demonstration is a standalone segment of less than a minute once the
synthetic shop and two tabs are prepared. They are not eight extra steps in the
five-minute recording; use [SUBMISSION_DEMO.md](SUBMISSION_DEMO.md) for that order.

### A. Keypad access and PIN

- **Slide:** “A multilingual keypad helpline with PIN access; demonstrated in
  the browser. No dedicated karigar app to install; physical handset validation
  of the current carrier integration remains pending.” Do not promise operation
  on every handset or a verified current phone number.
- **Code:** `backend/app/helpline/machine.py:HelplineSession.on_start/on_digit`,
  `backend/app/helpline/service.py:make_session/make_outbound_session`,
  `backend/app/agent/calls.py:require_open_turn/open_verified`. Plivo's carrier
  adapter is `backend/app/telephony/plivo.py`; it is not exercised on a real line here.
- **Tests:** `backend/tests/telephony/test_browser_call.py:test_answering_runs_language_name_and_pin_then_the_call_screen_takes_over`,
  `test_the_wrong_pin_never_reaches_the_job`; `backend/tests/telephony/test_outbound_pin.py:test_no_job_detail_is_spoken_before_the_pin_is_right`;
  `web/tests/e2e/helpline.spec.ts` (“keypad helpline in the browser…”).
- **Show, 45 s:** Demo → Ramesh's phone → Calls → Keypad helpline → choose
  Ramesh → Dial → language 2 (Hindi), identity 1, demo PIN `2468#` → 1 for jobs,
  2 for dues → hang up. With a saved preference there is no four-language menu;
  use the offered change-language option if needed. Keep “browser demonstration” visible.

### B. WhatsApp-style flow

- **Slide:** “Parchi, confirmation and replies through a WhatsApp simulator in
  this demo. Provider adapters are separate; no handset delivery claimed.”
- **Code:** `backend/app/integrations/whatsapp.py:SimulatorWhatsApp.send`,
  `backend/app/api/channels.py:sim_send`,
  `backend/app/services/inbound.py:handle_inbound/_button/complete_confirmation`;
  `web/components/karigar/wa-thread.tsx:WaThread` displays the simulator label.
- **Tests:** `backend/tests/api/test_api_flow.py:test_whatsapp_simulator_buttons_and_commands`,
  `backend/tests/integration/test_lifecycle.py:test_button_from_another_number_is_ignored`.
- **Show, 30 s:** Issue a prepared job → open Ramesh's browser phone → show
  “WhatsApp · simulator” → confirm the latest parchi → owner status refreshes.
  Send `kaam` to see open jobs. Never open or pair a real messaging account.

### C. Owner decision on AI date requests

- **Slide:** “The assistant requests a deadline change; the owner approves or
  keeps the old date. The assistant cannot apply the change.”
- **Code:** `jobs.py:propose_due_date/decide_due_date`,
  `backend/app/domain/job.py:ALLOWED_ACTORS/apply_event`,
  `backend/app/api/owner.py:jobs_due_decide`,
  `web/components/owner/date-change.tsx:DateChangeCard`.
- **Tests:** `test_job_state.py:test_agent_can_only_propose`,
  `test_only_one_pending_date_change`;
  `backend/tests/unit/test_agent_languages.py:test_whole_call_in_each_language_writes_a_due_date_proposal_for_the_owner`
  covers the end-to-end proposal flow in each language.
- **Show, 55 s:** For an open demo job, use Demo's manual ring control (browser
  mode, usable outside call hours). Answer and pass the keypad PIN. Select
  “दो दिन और लगेंगे”, confirm the read-back. Show the pending request and
  unchanged due date on the owner tab. Select **Approve** and show the changed
  date, or **Keep old date** to demonstrate rejection. Call this a simulated conversation.

### D. Confirmable receipts and public codes

- **Slide:** “The karigar can confirm or dispute a versioned receipt. Receipt
  codes can be checked against the log.” Avoid “every operation is blocked until
  both approve”; that is not a universal rule.
- **Code:** `jobs.py:issue_job/karigar_confirm/karigar_dispute`,
  `backend/app/domain/units.py:receipt_code`,
  `backend/app/services/ledger.py:check_receipt_code`,
  `backend/app/api/public.py:receipt_check` (`GET /api/check/{code}`).
- **Tests:** `test_api_flow.py:test_story_end_to_end`, `test_receipt_code_public_check`;
  `backend/tests/unit/test_seed_receipts.py:test_the_intro_receipt_is_found_by_the_public_check_on_a_fresh_seed`.
- **Show, 35 s:** Open the new job's parchi link in the worker tab → confirm →
  owner shows Confirmed. On `/check`, enter `3DEF-33F7` → show an intact matching
  entry. Explain that this particular stable code belongs to a seeded historical
  receipt, not necessarily the job just created. Freshly created jobs have their own codes.

### E. Tamper-evident ledger

- **Slide:** “Append-only entries with a hash chain and a Verify check that
  detects the demonstrated historical edit.” Do not claim absolute tamper-proof security.
- **Code:** `backend/app/services/store.py:append_event/verify_shop_chain`,
  `backend/app/domain/ledger.py:compute_hash/verify_chain`,
  `backend/app/services/ledger.py:verify/try_app_edit/insider_edit`;
  event update/delete triggers in `backend/app/db.py`.
- **Tests:** `backend/tests/integration/test_lifecycle.py:test_append_only_trigger_refuses_update_and_delete`,
  `test_insider_edit_is_caught_at_that_entry_and_backup_remembers`,
  `test_fingerprint_anchor_catches_full_rewrite`; browser `demo-story.spec.ts`.
- **Show, 45 s:** After logging a synthetic return: Ledger → Verify (intact) →
  Demo → Try to edit from the app (refused) → Insider edit (demo-only deliberate
  corruption) → Verify (names the broken entry). Do this last, then reset the demo.

### F. Voice-to-draft with human issuance

- **Slide:** “Speech or typed job instructions prepare an editable draft.
  A person reviews and issues it.” Speech quality is not established by mocked input tests.
- **Code:** `backend/app/services/voice.py:parse_job/_merge`,
  `web/app/(owner)/jobs/new/new-job.tsx:NewJobScreen/fromSpeech/issue`,
  `jobs.py:issue_job`.
- **Tests:** `test_api_flow.py:test_voice_parse_prefills_but_does_not_issue`;
  `web/tests/e2e/dictation.spec.ts` covers microphone language, denied permission
  and recording/transcription contracts using controlled input.
- **Show, 40 s:** New job → Or type it → enter
  `Ramesh ko 62.4 gram 22 carat haar diya, 8% wastage, 5 tareekh tak` → Fill the
  form. Pause before Issue and point out that the job is only a draft. Correct
  a field; only then Issue. If using typed fallback, say so; do not stage it as speech.

### G. PIN hashing, lockout and setup expiry

- **Slide:** “PINs are salted and hashed; three wrong attempts lock the helpline
  for 15 minutes. One-time setup codes expire after 24 hours.” A PIN is not an
  encrypted spoken password; this is not a claim of multiple authentication factors.
- **Code:** `backend/app/services/pin.py:_hash_pin/check_pin/_fail/_issue/redeem_setup_code`:
  HMAC with pepper then scrypt with a per-worker salt; `MAX_TRIES=3`,
  `LOCK_FOR=15 minutes`, `CODE_TTL=24 hours`. Lockout applies to the helpline,
  not the private web/parchi links.
- **Tests:** `backend/tests/auth/test_pin.py:test_pin_hash_verifies_and_salt_differs`,
  `test_lockout_after_three_wrong_and_unlock`, `test_setup_code_single_use_and_hashed`,
  `test_new_code_voids_old_and_expiry`, `test_no_secret_in_any_event_and_chain_ok`.
- **Show, 50 s:** In a separate disposable worker flow, show the owner-generated
  setup code and its expiry. Enter a wrong PIN three times to show the lockout
  message. Use the test evidence for the 15-minute unlock and 24-hour expiry;
  do not pretend to wait those periods or display real secrets. Reset before the main demo.

### H. Reminder automation, built and tested

- **Slide:** “Reminder scheduling is built and tested; disabled by default in
  this submission. A manual browser rehearsal shows the workflow.”
- **Code:** `backend/app/services/scheduler.py:tick`,
  `backend/app/agent/calls.py:place_call/expire_unanswered`,
  `backend/app/config.py:Settings.scheduler_enabled` defaults to false;
  `backend/app/api/demo.py:run_tick/ring` provides controlled demo actions.
- **Tests:** `backend/tests/integration/test_scheduler.py:test_due_tomorrow_rings_once_and_respects_hours`,
  `test_two_missed_calls_become_a_whatsapp_message`,
  `test_unconfirmed_parchi_gets_a_reminder_then_a_call`,
  `test_unpaid_settlement_nudges_the_owner_once_a_day`.
- **Show, 40 s:** Today → Agent desk → show Paused and its Next plans. Demo →
  Ring now manually, with Ramesh's browser phone open. Explain that this shows
  the reminder conversation, not proof of a running timer or carrier delivery.
  Scheduled rounds can also be exercised manually inside the configured hours;
  keep the background scheduler off.

## 3. Wording search and remaining limits

Search tracked text and UI with `git grep -n -i -E` for the authentication phrase,
`2fa`, `live WhatsApp`, `live call`, `live phone`, `real WhatsApp` and `real call`.
Before these review documents were added, the authentication phrase and acronym
had **zero hits**. No existing deck file was found by the tracked-file search;
external slides, uploaded videos and their narration are outside this text audit.
Existing MP4s were not transcribed or re-rendered. Intro scripts say “works on any
phone”; treat that as a product aim, not verified current handset compatibility.
Pair them with the demo's simulation disclosure; do not use them as carrier evidence.

Hits were reviewed, not blindly deleted:

| Files / locations | Meaning and disposition |
| --- | --- |
| `deploy/README.md` opening; `docs/LIVE_PHONE_PILOT.md` heading and handset steps; `docs/INTEGRATIONS.md` WhatsApp setup; `docs/PRODUCTION_REVIEW.md` acceptance table; `backend/scripts/openwa_self_reply.py` | Future/operator instructions, not completed submission validation. Added explicit not-validated-in-this-submission notices to the pilot guides and deploy opening; never ran these commands. |
| `docs/FEATURES.md` sections 13, 17, 23 and status table; `README.md` Status | Earlier browser/model results can be mistaken for phone/messaging delivery. Clarified the feature guide's labels, kept historical Lyzr account evidence separate. Current submission claims simulator/browser only. |
| `docs/DEMO.md`, `docs/team/SUBMISSION.md` | Older presentation directions could imply an actual handset message or payment. Added submission-mode disclosure, qualified message/call shots and payment recording, and linked the canonical five-minute script. |
| `docs/SIMULATED_CALLS.md` opening | The phrase “a live call uses” describes a configured speech adapter. Clarified that the examples are transcript fixtures, not a carrier test. |
| `backend/app/config.py` provider comment; `backend/app/api/channels.py` browser-call comment; `web/components/karigar/keypad-call.tsx` comment; `web/lib/i18n-help.ts` demo-PIN comment | Source comments describe capability or contrast with simulation; not displayed claims that a carrier call occurred. Retained. |
| `backend/tests/helpline/test_pin_entry.py` opening and regression comment; `backend/tests/telephony/test_bridge.py` timer comment; `backend/tests/unit/test_brain.py` comment; `backend/tests/security/test_security.py` comment; `web/tests/e2e/demo-story.spec.ts` comment | Historical regression notes or mocked test descriptions; retained as provenance, not release proof. |
| `web/lib/i18n-more.ts:wa.accepted/wa.delivered` (all languages) | Provider delivery-state labels, not an assertion that the demo reached a handset. `wa-thread.tsx` labels the displayed demo thread “WhatsApp · simulator”. Retained. |
| `docs/team/SUBMISSION_RECONCILIATION.md` | “No push or live call” is an explicit restriction, not a success claim. Retained. |

“Live updates” means server/UI synchronization and does not mean a carrier call.
Do not claim measured millisecond end-to-end phone latency. The public receipt
checker verifies record consistency, not the physical gold or legal ownership.
Use “two-party confirmation” only with a named operation such as settlement.

## 4. Current verification run

Fresh runs on 14 December 2026, with external providers disabled:

| Suite | Actual result |
| --- | --- |
| Backend, SQLite | **591 passed**, 1 existing Starlette/httpx deprecation warning; 123.93 s. |
| Frontend unit | **30 passed** across 5 files. |
| Browser | **43 executed, 43 passed, 0 failed, 0 skipped, 0 retries** in one full run; 2.2 minutes. Fresh production build, 37 desktop and 6 phone-emulation cases. |

Browser tests use Chrome with desktop, Pixel and iPhone profiles; they are not
physical handset or WebKit tests. No live AI calls, WhatsApp sends, carrier calls,
provider setup, video generation, pushes or new product features were performed.
