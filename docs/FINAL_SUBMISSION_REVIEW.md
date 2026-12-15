# Final submission review — Har Gram Hisab

Reviewed 15 December 2026 against `sai/submission-main` at `66f4fcc`.
This is an implementation audit and presentation recommendation. No application,
configuration, environment, provider, approval rule or running demo server was changed.
Tests use synthetic data and isolated services. No external messaging, paid calls,
deployment or push is authorized by this review.

## 1. Decision

Lead with **a karigar's ability to disagree**, supported by the keypad workflow and
the verifiable record. The best demonstration is an attempted labour deduction,
a recorded objection, a blocked settlement, and replacement terms accepted by both
sides. This makes the trust mechanism visible instead of merely describing it.

The proposed positioning fits the implementation, with three qualifications:

- WhatsApp is demonstrated through a simulator; it is not a validated live channel.
- The keypad workflow is implemented and simulated. Current physical-handset/carrier
  operation remains unverified; historical Vobiz calls do not validate main's Plivo adapter.
- Two-party approval protects **settlement**, not every modification. Owner/staff can
  change deadlines and certain accounting inputs without prior karigar agreement.

These conclusions come from the reducer, routes and tests cited below, rather
than treating previous reports as proof. The reported number of competing teams
is user-provided context, not independently verified evidence. No competitor census,
market-size claim, gold-price feed or field-impact measurement was established here.
The earlier 13 December deadline has passed; confirm the current submission window.

## 2. Ranked differentiator matrix

Ranking is a presentation judgement, not a measured market-uniqueness score.
“Conventional baseline” means the generic owner-operated ledger being contrasted;
it does not establish that named competing products lack these capabilities.

| Rank | Demonstrable advantage / user problem | Implementation and test evidence | Status and 30–60 second proof |
| --- | --- | --- | --- |
| 1 | **Disagreement blocks settlement.** A karigar can challenge a proposed labour deduction. | `backend/app/domain/job.py:406–450`; `backend/app/services/jobs.py:propose_settlement/karigar_settlement`; `backend/tests/unit/test_job_state.py:test_settlement_needs_both_approvals`, `test_one_side_cannot_approve_for_the_other`, `test_karigar_dispute_blocks_settlement_until_a_new_proposal`. | Implemented backend rule. Propose → worker Disagree → show objection and absent payment action. A fresh proposal is needed; objection remains in history. |
| 2 | **Financial decisions through keypad menus.** Accessibility extends beyond hearing a list of jobs. | `backend/app/helpline/service.py:respond` (181); `backend/app/helpline/machine.py:HelplineSession`; `backend/tests/api/test_delivery_channels.py:test_pin_keypad_settles_and_confirms_payment_without_a_web_link`. | Implemented/tested through simulation; no current handset certification. Browser keypad → PIN → settlement menu 5 or payment menu 7 → read-back and decision. No dedicated artisan app required in the intended phone channel. |
| 3 | **Detectable historical changes and checkable receipts.** Supports accountability after disagreement. | `backend/app/services/store.py:append_event/verify_shop_chain`; `backend/app/domain/ledger.py:compute_hash/verify_chain`; `backend/app/db.py` event triggers; `backend/tests/integration/test_lifecycle.py:test_append_only_trigger_refuses_update_and_delete`, `test_insider_edit_is_caught_at_that_entry_and_backup_remembers`. | Implemented/tested. Show Verify, receipt `/check`, and optionally deliberate demo-only corruption at the very end. Tamper-evident, not impossible to tamper with. |
| 4 | **AI requests a date; a person decides.** Prevents an assistant silently committing the shop. | `backend/app/agent/tools.py:ToolBox.propose_due_date`; `backend/app/services/jobs.py:propose_due_date/decide_due_date`; `backend/tests/unit/test_job_state.py:test_agent_can_only_propose`; `backend/tests/unit/test_agent_languages.py:test_whole_call_in_each_language_writes_a_due_date_proposal_for_the_owner`. | Implemented; deterministic/simulated flow tested. Ask for two days → see pending request and unchanged date → owner approves. Show this while the job is still open. |
| 5 | **One workflow across a familiar chat and owner screen.** Reduces the need to navigate owner software. | `backend/app/integrations/whatsapp.py:SimulatorWhatsApp`; `backend/app/services/inbound.py:handle_inbound`; `web/components/karigar/wa-thread.tsx:WaThread`; `backend/tests/api/test_api_flow.py:test_whatsapp_simulator_buttons_and_commands`. | Simulator works; live Meta/OpenWA not validated. Confirm a parchi in the browser chat → owner updates. Keep the simulator label visible. |
| 6 | **An objection can survive failed transcription.** The worker's original audio matters more than polished AI text. | `backend/tests/api/test_pilot_workflows.py:test_spoken_objection_survives_without_transcription`; `web/tests/e2e/settlement-voice.spec.ts`; `web/app/p/[token]/parchi.tsx:DisputeSheet`; `backend/app/api/public.py:parchi_voice_note`. | Implemented; controlled audio tested. Record/upload synthetic objection → owner plays it from history. Not a claim of accent-recognition accuracy. |
| 7 | **Worker-controlled work-record sharing.** Gives the artisan a portable account of completed work. | `backend/app/services/records.py:work_record/create_share/revoke_all`; `backend/app/services/directory.py:linked_karigars`; `backend/tests/integration/test_p1_features.py:test_the_work_record_counts_every_jeweller`, `test_live_portals_and_lender_shares_require_each_shop_link`. | Implemented; expiring/revocable sharing. Show worker record → create share → revoke. Not a lender-approved score or guaranteed access to credit. |
| 8 | **Exact, explainable reconciliation.** Turns a discrepancy into a discussion rather than an automatic penalty. | `backend/app/domain/units.py`, `backend/app/domain/loss.py:compute_loss`; `backend/tests/unit/test_loss.py:test_slide6_numbers_are_exact`, `test_mixed_purity_compares_in_fine_gold`, `test_dust_is_unrefined_until_the_refiner_reports`. | Implemented/tested. Show issued/returned/allowed/excess and the dated rate. No automatic wage deduction or physical measurement claim. |
| 9 | **Reminder plans and observable outcomes.** A pending task is visible even when automation is paused. | `backend/app/services/scheduler.py:tick`; `backend/app/agent/calls.py`; `backend/tests/integration/test_scheduler.py`; `backend/tests/integration/test_p1_features.py:test_the_desk_shows_the_plan_what_waits_for_the_owner_and_that_it_is_paused`. | Built/tested; scheduler disabled by default. Show paused Agent desk and manual browser rehearsal, not autonomous live calling. |

Supporting capabilities worth mentioning only if asked: scoped staff accounts,
idempotent job creation, partial returns/top-ups, refiner-recovery correction,
recorded payment objections and consent/erasure paths. Evidence:
`backend/tests/api/test_pilot_workflows.py`,
`backend/tests/integration/test_p1_features.py`,
`backend/tests/security/test_security.py`. Dashboards are supporting navigation.

## 3. Sensitive-operation authorization inventory

The backend reducer's `ALLOWED_ACTORS` and `apply_event` enforce actor permissions;
buttons are not the only protection. Owner routes generally use `owner_shop`, which
also permits an authorized operational staff account. Administrative actions use
`shop_admin`: see `backend/app/api/deps.py:55–80` and the staff-revocation test.

| Operation | Actual authority / rejection behaviour | Gap against universal dual-party authorization |
| --- | --- | --- |
| Initial issue: weight, purity, wastage, labour | Owner issues immediately; worker confirms or disputes current receipt version. `jobs.py:issue_job/karigar_confirm/karigar_dispute`. | Issuance exists before worker confirmation. Do not say every record requires two signatures before creation. |
| Top-up | Owner adds gold and clears current confirmation; new confirmation required. `jobs.py:top_up`; `test_job_state.py:test_top_up_needs_a_new_confirmation`. | Applied before worker confirms, rather than held as a pending proposal. |
| Issue correction | Owner appends correction, changes applicable fields and resets confirmation/version. `domain/job.py:_apply_correction` (491 onward); `jobs.py:correct`. | Worker can challenge/reconfirm the revised receipt, but has no prior veto preventing the correction's application. |
| Returns and loss | Owner records measured inputs and closes/checks the job. `domain/job.py:RETURN_LOGGED/JOB_CLOSED`; `jobs.py:log_return/close_job`. | Return entry can proceed on an unconfirmed issue with an `unconfirmed_issue` flag. A receipt dispute blocks the return; merely lacking confirmation does not. |
| Return correction / dust recovery | Owner correction reopens the loss check and voids an unsettled proposal; refiner data can be applied by the owner. `domain/job.py:_apply_correction`; `jobs.py:correct`; `services/refiner.py`; return-correction and refiner tests. | No universal worker approval of revised return measurements. This is not certified independent assay. |
| AI-requested deadline change | AI/worker request stays pending; owner approves or rejects. `jobs.py:283–344`; `test_agent_can_only_propose`. | Owner approval of a request, not a symmetric two-party cancellation protocol. |
| Direct deadline edit | Owner/staff changes it directly unless a proposal is pending. `jobs.py:set_due_date` (346); `api/owner.py:jobs_due_set` (390). | No worker approval. Keep it outside blanket two-party claims. |
| Settlement | Owner's proposal includes owner approval. Only worker approval of that proposal completes it. Worker dispute blocks that version; replacement requires a fresh worker decision. `jobs.py:452–529`, reducer `406–450`. | Two recorded role approvals, not universal “either party cancels every change.” No symmetric owner-rejection endpoint is established. |
| Payment recording | Owner records after settlement; overpayment refused. Worker acknowledgement/objection and owner bank-reference matching are separately recorded. `jobs.py:record_payment/verify_payment/karigar_dispute_payment`; payment-evidence test. | Recorded Paid is not proof of actual receipt. An objection preserves evidence; it does not undo a bank transfer or erase the payment entry. No money is moved by this demo. |
| Rates | Owner records a rate and source/date; loss uses those figures. `api/owner.py:rates_set`; `domain/loss.py:Rate`. | Not a verified live national/state gold-rate feed. Do not describe a typed source label as independently authenticated pricing. |

**Smallest safe response now:** qualify the pitch and show the settlement rule
accurately. A pending-terms proposal model for all financial corrections would
change state transitions and migration semantics; recommend it for a separately
approved change, not a last-minute patch. It would need stale-version, concurrency,
rejection and replacement tests as well as UI work.

## 4. Security and trust inventory

| Control | Evidence | Verified boundary / limitation |
| --- | --- | --- |
| PIN hashing and lockout | `services/pin.py:_hash_pin/_fail/check_pin`: peppered HMAC followed by salted scrypt; three failures, 15-minute lock. `tests/auth/test_pin.py`; `tests/helpline/test_machine.py`. | Tested application control. A four-digit PIN is low entropy; protect setup, reset and rate limits. Not two-factor authentication. |
| Setup-code lifecycle | `services/pin.py:redeem_setup_code/_issue`; tests for single use, expiry and dropped calls. | Six digits, 24-hour expiry; successful setup consumes it. Do not expose real codes in a presentation. |
| No call details before PIN | `tests/telephony/test_outbound_pin.py:test_no_job_detail_is_spoken_before_the_pin_is_right`; PIN/trace tests. | Applies to the verified keypad path. Does not authenticate every web action. |
| Worker web access | `api/public.py:parchi_confirm/parchi_settlement/parchi_payment_confirm`; `services/links.py`; `tests/security/test_security.py:test_parchi_tokens_are_unguessable_and_scoped`. | Private links are bearer capabilities, without the keypad PIN. Someone holding a link can act through it; owner-visible/forwarded links do not prove two independently identified humans. Avoid nonrepudiation or fraud-proof claims. |
| Owner/shop isolation | `api/deps.py:owner_shop/shop_admin/check_origin`; cookie and cross-shop tests in `tests/security/test_security.py`. | Tested access controls; operational staff retain broad owner-role workflow powers. Not a full production penetration test. |
| Append-only and integrity | `db.py` event triggers; `services/store.py`; `domain/ledger.py`; ledger lifecycle tests. | SQLite update/delete and PostgreSQL update/delete/truncate protections exist. DB administration and full-history rewrites remain a different threat. Postgres deployment was not exercised in this review. |
| Receipt check | `domain/units.py:receipt_code`; `services/ledger.py:check_receipt_code`; `api/public.py:receipt_check`; seed-receipt tests. | Short code lookup against server history, not a standalone digital signature, certificate of gold purity, or globally unique identifier guarantee. Seeded `3DEF-33F7` is historical demo data. |
| Backups and fingerprints | `services/ledger.py:record_fingerprint/run_backup`; default `config.py:backup_dir`; lifecycle fingerprint test. | Separate files can detect demonstrated edits, but default storage is on the same host. No independently operated/off-host witness verified. |
| AI authority | `agent/tools.py:ToolBox`; reducer actor allowlist; agent grounding/scope tests. | Tools cannot issue gold, change money or approve settlement. Model output quality and real audio transcription were not measured by offline tests. |
| Privacy | consent/erasure routes in `api/owner.py`; `test_erasure_keeps_the_chain_valid`, `test_events_never_hold_names_or_phone_numbers`. | Structured personal fields are separated, but worker text/audio and free-form notes may contain personal information. No claim that all ledger content is anonymous or erasable. |
| Offline behaviour | `web/lib/offline*`; `services/idempotency.py`; duplicate issue test in `test_p1_features.py`. | Demo outbox is not an encrypted offline production ledger. Do not promise full offline operation or safe storage of real customer records in browser localStorage. |
| Safe submission defaults | `config.py:104,119,142`; `test_submission_defaults.py`; browser harness overrides. | Simulator + browser transport + paused scheduler. OpenWA exists but needs explicit provider selection; not deleted and not validated here. |
| Public hosting | `config.py:_prod_safety`; `DEPLOY_PLAN.md`; `deploy/`. | `APP_ENV=prod` refuses demo mode. A production-equivalent demo profile remains a plan, not an implemented setting. Do not use a dev-mode demo with real records. Public deployment not verified. |

## 5. Rural accessibility capability matrix

| Need | Implemented route/interface and evidence | Honest demonstration / remaining check |
| --- | --- | --- |
| No smartphone or mobile data on the artisan's device | Keypad state machine, `helpline/service.py`, browser helpline/call tests. | Demonstrate the keypad protocol in browser; telephone signal, working carrier number and server connectivity are still needed for real use. No current physical-handset test. |
| Cannot navigate a website | PIN-gated jobs/dues/ready/receipt/settlement/payment/callback menus; `test_delivery_channels.py` and helpline tests. | Read-back plus keypad decisions; initial registration/setup help still required. Do not promise AI handles every task. |
| Regional language | `helpline/prompts*`, language tests; `web/lib` locale system; `web/tests/e2e/lang-phone.spec.ts`. | English, Hindi, Kannada and Telugu paths; native-speaker pronunciation/comprehension and literacy validation remain pending. Not pan-India language coverage. |
| Familiar smartphone chat | `WaThread`, simulator routes, inbound command tests. | Simulated WhatsApp, not a native account receiving messages. The current demo still uses a browser to display the simulator. |
| Unable to write a detailed objection | Parchi audio capture; audio-only objection API/browser tests. | Original objection audio persists even without transcription; real accent/noise quality needs field testing. |
| Small display | Responsive 360px language tests and phone-emulation tests. | Emulated checks, not a complete real-device accessibility audit. Video listening and native translation review remain human tasks. |
| Working for multiple jewellers | `directory.linked_karigars`, `records.work_record`; multi-shop authorization tests. | Real-mode linking requires evidence from each shop link. Demo-mode convenience linking must not be described as verified identity. |

## 6. Recommended five-minute demonstration

Use one synthetic **new** Ramesh job, two browser contexts and a prepared demo.
Keep a strip visible: **Synthetic records · WhatsApp simulator · Browser phone ·
Scheduler paused**. Never pair an account or dial a number. All timings are targets.

| Time | Action | What the jury should remember / fallback |
| --- | --- | --- |
| 0:00–0:35 | Start on the browser phone, not the dashboard. Briefly show the WhatsApp simulator, then the keypad helpline and language/PIN entry. | “We built the same workflow for chat and keypad interaction. These communication channels are simulated here.” If audio is unavailable, use the displayed prompt/keypad transcript. |
| 0:35–1:10 | Owner New job → controlled voice draft, or visibly labelled typed Hinglish fallback → review 62.400 g, 22K, 8% wastage, ₹25,000 labour → Issue. Worker confirms this job's parchi/chat. | “Speech prepares a draft. A person checks it; the worker receives a version to confirm or dispute.” Do not pass typed input off as microphone recognition. |
| 1:10–1:45 | While the job is open, manually rehearse the browser call asking for two more days. Confirm read-back; point at pending request and unchanged date. Owner approves. | “The assistant can ask; the owner decides.” Do this **before** the final return, which closes the job to such proposals. If needed, show the deterministic browser dialogue rather than claim a live LLM. |
| 1:45–2:20 | Enter return: piece 52.310 g, scrap 2.940 g, dust 0.538 g. Show allowed loss 4.992 g and excess 1.620 g, valued ₹19,947 on the fixture rate. Owner proposes adjustment against labour. | “A discrepancy is a question, not an automatic deduction.” These are demo scale inputs, not measured gold. |
| 2:20–3:05 | Worker Disagree → “Check dust recovery before reducing my pay” → Send. Owner shows objection and no Record payment action; settlement remains unresolved. | **Pause here:** “The owner proposed it. The karigar said no. That proposal cannot complete.” Backend also refuses payment recording before settlement. Keep prepared test evidence instead of opening developer tools mid-pitch. |
| 3:05–3:35 | Owner offers replacement terms: shop absorbs difference. Worker approves the new proposal. Show Both sides approved and full ₹25,000 owed; old objection remains in history. | A fresh agreement resolves the dispute. This is negotiated accounting, not actual money transfer. |
| 3:35–4:20 | Check the new receipt's actual code, or explicitly historical seed code `3DEF-33F7`, then Verify the ledger. If time permits, use the controlled demo-only tamper action last and Verify again. | “A checkable record of who said what.” Never imply the seed code belongs to the new job. If corruption is shown, reset afterward; preserve a separate clean recording. |
| 4:20–5:00 | Show the worker's work record and one architecture/status slide. State fresh test counts and the remaining live-integration/field-validation gap. | Close on keypad access, a right to dispute, and a verifiable agreement. Dashboard tour is optional. Test count proves regression execution, not field adoption or production security. |

**Reset and fallback:** use only the disposable demo reset; it removes synthetic
practice records, so do not reset the user's active demo or any real data without
authorization. Keep an approved recording and screenshots. Use a prebuilt local
server for presentation if separately started/authorized; a development Turbopack
crash should not be the only way to deliver the demo. Do not restart existing
servers as part of this review. A failed provider should become a labelled
simulation, never a claimed live success.

## 7. Sixty-second pitch

Gold moves between jewellers and karigars, but the two sides need a record they can
both understand and challenge.

Har Gram Hisab connects the owner's workspace with chat and a multilingual keypad
workflow. A karigar should not need to learn a dashboard to hear jobs, check dues
or respond to a settlement. Today we demonstrate those channels through a
WhatsApp simulator and browser phone; physical-phone validation is still pending.

Our strongest feature appears when people disagree. The owner proposes a labour
deduction. The karigar disputes it. The backend blocks that settlement until new
terms receive both approvals. The objection stays in the record.

The AI prepares drafts and requests deadline changes; people retain authority.
A hash-chained ledger and receipt checks make historical changes detectable.

Har Gram Hisab: accessible records, a right to disagree, and an agreement both
sides can check.

## 8. Landing-page and demonstration hierarchy — recommendations only

1. Headline: **“Your gold record. Your voice. Your right to disagree.”** Supporting
   line: “Chat and keypad workflows, two-party settlement approval, and a
   tamper-evident record.” Put current simulation status alongside it, not in a footer.
2. Two clear entry points: **Try the karigar experience** and **Try the owner flow**.
   Explain that the browser phone is a simulator of the intended keypad service.
3. Lead with three proof cards: **Use a keypad · Dispute a deduction · Check a receipt**.
4. Offer the five-minute guided path and optional short intro. Do not make a
   two-minute video or dashboard tour mandatory before interaction.
5. Then show human-controlled AI, worker record and evidence/status. Conventional
   sales graphs and inventory counters come afterward.

Evidence for the present hierarchy: `web/components` welcome/tour implementation,
`web/app/(owner)` owner pages, `web/app/phone`, `web/app/demo` and
`web/tests/e2e/welcome-tour.spec.ts`. This review did not change them. Main's tour
is enabled; “Try the demo below” is still a valid invitation on the welcome screen,
not a claim that a tour is unavailable. No video re-render is required for that line.

## 9. Impact and architecture evidence

Use a **demonstrated example**, not an invented saving:

`62.400 − (52.310 + 2.940 + 0.538) − (62.400 × 8%) = 1.620 g excess`.
At fixture ₹12,313/g, that is exactly ₹19,947.06, stored as 1,994,706 paise and
displayed rounded to ₹19,947. This is exposure explained, **not loss prevented**.
Source: `backend/tests/unit/test_loss.py:test_slide6_numbers_are_exact` and
`backend/app/domain/units.py`. The dated fixture label is not current-rate research.

Pilot outcomes to measure: time to explain/resolve a disputed lot, days from
settlement to acknowledged payment, completion of keypad tasks without help,
incorrect-number/read-back corrections, and owner/worker agreement to retain the
shared record. No measured percentage reduction, market penetration, ROI, user
count or national impact was established by this code audit.

```mermaid
flowchart LR
  O[Owner web workspace] --> API[FastAPI commands and queries]
  W[Browser WhatsApp simulator] --> API
  K[Browser keypad and call simulator] <-->|WebSocket| API
  API --> RULES[Actor and state-transition rules]
  RULES --> DB[(SQLAlchemy / SQLite demo)]
  DB --> LOG[Append-only hash-chained events]
  API --> AI[Scoped agent tools / model or deterministic fallback]
  AI --> PENDING[Proposed actions]
  PENDING --> RULES
  API -->|SSE| O
  LOG --> CHECK[Verify and receipt check]
  API -. selected adapter only .-> EXT[Meta / OpenWA / Plivo — not live-validated here]
```

Code map: `backend/app/main.py`, `api/channels.py`, `services/store.py`,
`domain/job.py`, `agent/brain.py`, `agent/tools.py`, `integrations/whatsapp.py`,
`telephony/`, `web/next.config.*`. Runtime provider/default evidence is in
`config.py`; do not imply all adapters are enabled together.

## 10. Final regression report

Fresh execution on 15 December 2026, against a tracked-file snapshot of `66f4fcc`
at `/tmp/hgh-final-audit-lbepqzgy`. Original ports 3000/8000 and their running
processes were left untouched. Browser services used disposable 3100/8100, a fresh
SQLite test database and uploads, simulator/browser providers and no external keys.

| Suite | Executed | Passed | Failed / skipped | Evidence |
| --- | ---: | ---: | --- | --- |
| Backend, full existing pytest suite | 591 | 591 | 0 / 0 | `backend-results.log`: `591 passed, 1 warning in 47.81s` |
| Frontend, full existing Vitest suite | 30 | 30 | 0 / 0 | `unit-results.log`: 5 files, 30 tests passed |
| Browser, full existing Playwright suite | 43 | 43 | 0 / 0 | `browser-baseline.log`: `43 passed (1.2m)` |
| Additional audit-only disputed-settlement rehearsal, repeated from reset | 2 | 2 | 0 / 0 | `dispute-results.log`: `2 passed (7.7s)` |

**Existing regression total: 664 passed.** The two extra rehearsals are reported
separately, not used to inflate the repository's committed test count. Each created
a fresh synthetic job, confirmed it, logged the reference return, proposed a labour
deduction, disputed through the worker UI, checked that payment UI was absent and
the payment API refused `not_settled`, checked that re-approving the disputed version
returned `disputed`, then agreed a replacement absorb-loss proposal. The history
retained the objection, ₹25,000 remained owed, and ledger Verify passed. These
temporary tests live only at
`/tmp/hgh-final-audit-lbepqzgy/web/tests/e2e/final-dispute-audit.spec.ts`.

Reproduction commands in the snapshot:

```bash
# backend/, with provider/API keys explicitly blank and PYTHONDONTWRITEBYTECODE=1
.venv/bin/python -B -m pytest -q -p no:cacheprovider --basetemp=/tmp/hgh-final-audit-lbepqzgy/pytest-repeat
# web/
npm test
# Existing suite; keep the temporary audit spec OUT of tests/e2e for this run.
# Set UV_NO_SYNC=1, HGH_WEB_BUILD_DIR=build, all external keys blank,
# WHATSAPP_PROVIDER=simulator, TELEPHONY_PROVIDER=browser, SCHEDULER_ENABLED=false.
node node_modules/@playwright/test/cli.js test --reporter=line --output=/tmp/hgh-final-audit-lbepqzgy/browser-baseline
# Then restore only the temporary audit spec and run it separately.
node node_modules/@playwright/test/cli.js test tests/e2e/final-dispute-audit.spec.ts --reporter=line --output=/tmp/hgh-final-audit-lbepqzgy/dispute-results
```

**Failures observed, not hidden:** an initial combined 45-test experiment returned
42 passed / 3 failed. Both new rehearsal failures were an ambiguous text locator in
the temporary test (the correct objection appeared twice). That locator was fixed
only in `/tmp`. The existing audio-objection test also received HTTP 429 on its
settlement request; its trace confirms rate limiting. Extra audit traffic is the
likely trigger, not conclusively the only cause. The clean original 43-test run
and separate two rehearsals then passed without changing application code or
raising limits. `api/public.py:PUBLIC_LIMIT` shares a 60-request/minute bucket per
client; `api/deps.py:RateLimiter` explains this behaviour. Do not call a rejected
submission successful in the demo; retain the draft/recording and retry after the
window. Consider a separately approved per-operation limit/test-isolation review.

**Scope limits:** browser tests used the existing isolated production artifact
copied to the snapshot, not a newly rebuilt artifact. Changes from the artifact's
earlier source commit `59fc35c` through `66f4fcc` are documentation-only. No fresh
build, lint, live provider/model, real handset, WebKit/Safari, Postgres or public
deployment validation is claimed by this run. Pixel/iPhone projects are Chromium
emulation. Expected no-key `SpeechUnavailable` messages mean audio was unavailable
in that offline path; they are not evidence of real speech synthesis. The backend
warning is a Starlette/httpx test-client deprecation warning.

## 11. Readiness checklist

- [x] Settlement rule and dispute protection located in backend, not only UI.
- [x] Universal two-party modification claim rejected with concrete counterexamples.
- [x] Simulator/browser and disabled scheduler disclosed in recommended pitch.
- [x] Current seed receipt and exact reconciliation have existing tests.
- [x] No new features, provider changes, live communication, deployment or push in this review.
- [x] Existing regression suites freshly passed 591 / 30 / 43; disputed-settlement rehearsal passed twice separately.
- [ ] Record the current five-minute walkthrough, including rejection and replacement agreement.
- [ ] Check external slides, subtitles and recordings: older “any phone,” instantaneous
      timing, production WhatsApp and unverified monetary-impact claims must be qualified.
- [ ] Listen on real devices and complete native-language review; automated tests cannot do this.
- [ ] Confirm judge URL, submission window, access instructions and reset policy with organizers/team.
- [ ] Confirm a stable hosted build and backup recording; local tests do not prove public uptime.
- [ ] Before real data: production security configuration, private-link identity/reset policy,
      off-host backup/restore, real carrier/channel validation and consent/retention review.

## 12. Prioritized remaining issues

P0 means “before making the associated submission claim or delivering that demo,”
not necessarily a newly discovered exploitable defect. No implementation is applied.

| Priority | Issue / evidence | Smallest next action | Owner |
| --- | --- | --- | --- |
| P0 | Pitch could imply live WhatsApp/current physical calls or universal two-party changes; adapter/default and authorization evidence above contradict that. | Use the qualified claim sheet and keep simulation status visible. Audit external deck/video separately. | Sai + Rohan |
| P0 | Proposed demo order puts date negotiation after closing/settling a job; reducer rejects closed-job proposals. | Use the reordered script here, date request before final return. Rehearse once from a fresh synthetic job. | Sai |
| P0 | Public hosting/current submission acceptance not verified; original deadline passed. | Confirm window and exact judge URL. Arrange an authorized stable build and backup, without depending solely on a dev server. | Rohan |
| P0 before real deployment | Bearer worker links are not proof of an independently authenticated person; dev demo profile is not production security. | Keep fake data and disclose scope now. Agree a stronger identity and deployment boundary before real assets. | Sai + Rohan |
| P1 | Weight/wastage/return corrections and direct dates lack universal worker veto. | Design pending agreed-terms changes; get scope approval before implementation. Preserve existing dispute history and version guards. | Sai |
| P1 | Native-language understanding and real-phone functionality unvalidated. | Arrange consented native-speaker/handset checks when explicitly authorized; record actual results, provider and branch. | Sai |
| P1 | Independent recovery evidence is same-host by default. | Plan off-host backup, restore rehearsal and separately held fingerprints; test before claiming independent witnessing. | Sai |
| P1 | Operational staff can take many owner-role actions; free-form records may contain personal data. | Agree roles, link sharing/reset, transcript retention and dispute access policies. Avoid broad “fully secure/private” claims. | Both |
| P1 | An initial combined browser run hit the shared public rate limit on an audio objection; isolated original suite passed. | Rehearse at realistic pace; handle HTTP 429 visibly and retain the objection. Review test isolation and per-operation limits without disabling abuse protection. | Rohan |
| P1 | Field pain, adoption and measured benefit remain unknown. | Interview both sides; measure disputed lots and days-to-pay without inventing national savings. | Both |
| P2 | More analytics, native packaging, more languages, fancy intro, state/country prices. | Defer until the core workflow is field-validated. | Both |

**Submission identity:** “Keypad-accessible workflow. A right to dispute settlement.
A record both sides can check.” This is more accurate than an unrestricted promise
of “no unilateral changes” or a claim that live national infrastructure is already running.
