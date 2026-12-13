# Har Gram Hisab release audit

**12 December 2026 · Decision: ready for a synthetic staging rehearsal. Hold live shop rollout.**

A jeweller and a karigar can issue, confirm, return, settle and record payment for a practice job. The receipt, job timeline and ledger agree in the tested lifecycle. OpenWA job confirmations now recover across a backend crash. Live shop sign-off still needs independent handset and carrier tests, off-host recovery, and an agreed operating and privacy policy. The last recorded live Kannada Lyzr call evaluation also falls below the team's own threshold.

The release candidate was tested from an isolated copy of the working tree, including uncommitted edits, with synthetic shops, empty provider credentials and disposable databases. The feature baseline is the [numbered manual](FEATURES.md). The [endpoint and configuration inventory](API_VERIFICATION.md) gives individual API results. The [first-run guide](RUN_LOCALLY.md) explains the terminal commands from the beginning.

## What happens to one job

1. The owner signs into the Next.js app. A voice recording, typed sentence or scale photo can prepare a draft. The owner reviews and issues it. Staff actions carry the employee's identity.
2. FastAPI verifies shop, role and inputs. The command takes a database lock, appends a hash-linked event, calculates the job state and queues the receipt in the transaction. Quantities use integer milligrams and paise. SQLAlchemy supports SQLite for practice and PostgreSQL for deployment.
3. An outbox worker sends the message through the configured adapter. An acknowledgement updates delivery status. The karigar confirms through a signed-in keypad flow, WhatsApp or the private job link. The applicable event changes the job, then server-sent events refresh connected screens.
4. The jeweller logs the return. The loss calculator handles stones, scrap and dust. A refiner can report fine gold separately. A settlement needs both parties. Recording a payment, attaching a bank reference, matching a statement and receiving a worker's confirmation are distinct actions.
5. A verifier recomputes event hashes and compares receipts and anchors. A lender share exposes permitted aggregate figures for a limited time. Restoring a full shop also requires its database, files, signing material and operator procedures.

## Results on the release candidate

| Check | Actual result |
|---|---|
| Backend, SQLite | 590 tests passed in 52.63 seconds. Ruff passed. |
| PostgreSQL 16 | 49 targeted tests passed. Dump and restore reproduced 54 ordered event hashes. The restored application reopened with a restricted login, accepted a pre-backup owner session and worker PIN, opened an existing parchi link and retrieved a scale image with its original digest. These 49 cases repeat selected backend scenarios on a second engine. |
| Frontend | 30 unit tests passed. TypeScript and ESLint passed. The optimized Next.js build completed and generated 19 pages. All 43 Playwright cases passed with zero retries. The initial browser run had three failures in mic recovery and mobile loading. |
| API surface | 92/92 HTTP operations and four WebSocket routes exercised. Four authorized SSE streams returned HTTP 200 and an initial event over a real connection. Carrier media verification is partial. |
| Provider-free call evaluation | The scripted policy went from 75/80 to 80/80 correct outcomes across four languages. All 12 dates were correct and no ungrounded number was spoken in these cases. Current live Lyzr, Sarvam and Gemini quality was outside the zero-cost run. [Earlier Kannada provider evaluation](EVALS_LYZR_KN.md). |
| Dependency scans | npm audit found zero known vulnerabilities in the locked web tree after the updates. uv audit and pip-audit found zero known advisories across 44 backend runtime packages. One Starlette/httpx test-client deprecation remains. |
| Data and access | SQLite integrity check passed with zero foreign-key errors. In non-demo Chrome, the first worker link opened one shop, a separately held link added the second shop, the lender share showed both, reload restored the initial single-shop scope and revocation made the lender link return 404. |

**Performance sample.** The local API served 100 reads per endpoint, four requests at a time, on a synthetic SQLite shop with 11 jobs and 62 events. Median / p95 were 7.5 / 10.3 ms for Today, 4.5 / 5.6 ms for the jobs list and 9.4 / 13.9 ms for ledger verification. All 300 reads succeeded. The API process occupied about 91 MiB after the run. The final in-process OpenWA fixture took 12.9 ms from webhook submission to the owner's confirmed-job API read. That measurement excludes phone, provider and browser latency. Capacity and peak-load targets remain open.

**Phone UI.** With Fast 3G emulation, the shop header appeared 37 ms after the first byte on both the Pixel 7 and iPhone 13 Chrome profiles. The real poster loaded at 2.157 s and 2.175 s respectively. Selected text-pair contrast checks on the CSS tokens gave 4.66:1 for faint on paper, 5.07:1 for faint on card, 5.13:1 for gold on paper, 5.58:1 for gold on card and 4.70:1 for gold on gold-soft. Full-page accessibility and physical iPhone behavior remain field checks.

## Feature test matrix

**Complete / Pass** means the documented software behavior in the row was verified in this review. **Partial** identifies an outstanding implementation, verification or field acceptance item. “Local pass” identifies the particular portion exercised. Test filenames refer to backend/tests or web/tests. Service doubles exercise provider contracts without establishing recognition accuracy, delivery or call quality on the public network.

| # and feature | Manual requirement | Implementation | Test status | Evidence and remaining issue |
|---|---|---|---|---|
| 1 Login | Sign into one shop and return to an authorized screen | Complete | Pass | security.spec.ts, test_security.py, test_pilot_workflows.py. Wrong credentials, cookie, origin, rate limit, staff attribution/revocation and logout exercised. |
| 2 Today | Show balances, outstanding work and updates after a worker acts | Complete | Pass | test_today_and_karigars, demo-story.spec.ts, p1.spec.ts and a real SSE connection. Local timing estimates appear below. |
| 3 New job | Prepare a draft by typing or speaking, review and issue | Partial | Local pass, speech field check blocked | test_dictation.py, dictation.spec.ts and test_voice_parse_prefills_but_does_not_issue. Permission denial leaves an editable draft. Test a shop microphone, ambient noise and the user's chosen language. |
| 4 Scale photo | Attach evidence and read a scale in grams | Partial | Contract pass, optical accuracy blocked | test_scale_reading_requires_an_explicit_gram_unit_and_a_steady_display and test_security.py. Wrong/unknown units and a visibly unstable reading leave weight empty. Actual model and physical scale need paired readings. |
| 5 Parchi, QR and receipt | Give both sides the same job and verifiable receipt | Complete | Pass, browser and API | demo-story.spec.ts, screens.spec.ts, test_seed_receipts.py and test_full_lifecycle. Hardware camera and printed paper remain pilot checks. |
| 6 Job page | Show the timeline, six steps, top-ups, corrections, call and return actions | Complete | Pass | demo-story.spec.ts, p1.spec.ts, test_api_flow.py and test_lifecycle.py. Mobile next action, correction and resulting state exercised. Physical printing depends on the device. |
| 7 Dates | Propose a date, read it back and let the owner decide | Complete | Pass | test_agent.py, test_lyzr.py, test_job_state.py and demo-story.spec.ts exercise date confirmation and owner approval. Live voice quality is assessed in row 23. |
| 8 Return and loss | Reconcile partial/final returns, purity, stones, scrap and dust | Complete | Pass | test_loss.py covers tolerance boundaries, mixed purity and over-return. test_partial_return_close_and_export and test_full_lifecycle verify the API and resulting record. |
| 9 Loss note | Produce a neutral question grounded in actual weights | Partial | Guard and fallback pass, live model blocked | test_lyzr.py checks grounded output and rejection. The deterministic calculator owns the result. A shop reviewer must judge generated wording. |
| 10 Settlement | Both sides agree or dispute before settlement changes | Complete | Pass | test_full_lifecycle, test_job_state.py, settlement-voice.spec.ts and test_delivery_channels.py cover both roles and a spoken objection. |
| 11 Payments | Record instalments and retain receipts, confirmations and disputes | Complete | Pass for recording | test_pilot_workflows.py, test_full_lifecycle and p1.spec.ts. Bank evidence can coexist with a later dispute. Recording does not itself observe a bank transfer. |
| 12 Karigars | Maintain contact, consent, balances, PIN setup and erase directory identity | Complete | Pass for directory and access | test_owner_pin.py, test_p1_features.py and test_security.py. Erasure retires worker, parchi and call access. Free-text and attachment retention needs its own policy. |
| 13 Ledger and Verify | Expose history and identify a changed entry | Complete | Pass | test_ledger.py, test_lifecycle.py and demo-story.spec.ts. CLI also rejects unknown shops and missing arguments. |
| 14 Settings | Update rates, tolerances and language, view integration status | Complete | Pass | test_rates_and_settings, test_health, language and screen tests. Bad dates/settings refused. Provider readiness needs a delivery check. |
| 15 Language selection | English, Hindi, Kannada and Telugu across screens and communications | Partial | Automated pass, native acceptance blocked | i18n.test.ts, lang-switcher.test.tsx, lang-phone.spec.ts and test_delivery_channels.py. Review comprehension, consent and terms with native speakers. |
| 16 WhatsApp | Send job updates, apply replies and display delivery status | Partial | Simulator and adapter pass, independent handset blocked | test_openwa.py, test_delivery_channels.py, demo-story.spec.ts. test_openwa_recovery.py killed and restarted the HTTP server on both database engines. Four concurrent redeliveries preserved one ledger confirmation and one queued receipt. A one-number pilot cannot measure independent recipient delivery. |
| 17 WhatsApp helper | Answer a worker's question from that worker's facts | Partial | Rules and provider contracts pass, live blocked | test_lyzr.py and test_lifecycle.py cover facts, routing and safe fallback. Repeat spoken/typed work questions with field users. |
| 18 Private job link | Confirm, dispute, inspect receipts and act on settlement/payment | Complete | Pass | test_api_flow.py, test_pilot_workflows.py, screens.spec.ts and settlement-voice.spec.ts. Missing and retired links rejected. |
| 19 Worker page | Show the worker's jobs, dues, record and shop phone entry point | Complete | Pass | screens.spec.ts and non-demo Chrome two-shop journey. Reopening the page returns to the issuing shop. |
| 20 Work record | Share a confirmed aggregate history with expiry and revocation | Complete | Pass | test_work_record_share_expiry_and_revocation, screens.spec.ts and non-demo Chrome journey. Current and pre-upgrade shares tested. |
| 21 Receipt checker | Display intact, unknown and previously sent but missing receipts | Complete | Pass | test_public_receipt_witness_requires_a_sent_message_and_the_same_entry, test_receipt_code_public_check and screens.spec.ts. A colliding short code can have an intact match and a missing witness. Failed/queued sends supply no witness. |
| 22 AI routing | Try available providers, enforce budgets and fall back on unsafe output/failure | Partial | Local routing and fallback pass, live providers blocked | test_lyzr.py, test_gemini_fallback.py and test_brain.py. Missing credentials, malformed answers, budgets and handoffs covered. |
| 23 Phone agent | Identify the worker, accept keypad choices, ground replies and record allowed actions | Partial | Browser and carrier contracts pass, live Kannada below bar | helpline.spec.ts, test_outbound_pin.py, test_plivo_characterization.py, test_delivery_channels.py and four-language scripted eval. Test a carrier call including DTMF, noise and a dropped connection. |
| 24 Scheduler | Remind, call in allowed windows, nudge late pay and create nightly evidence | Complete | Pass on controlled clock | test_scheduler.py and test_p1_features.py exercise time jumps, outstanding work and pause. Multi-instance ownership and alerting remain operational work. |
| 25 Lyzr commands | Set up, check and evaluate four agents | Partial | Missing-key and contract checks pass, live provisioning blocked | In the clean copy lyzr-setup, lyzr-check and lyzr-eval exited 1 with no credential. lyzr-ids exited 0. Live commands consume runs and can create remote agents. |
| 26 Tamper evidence and backup | Append-only records, outside receipts, daily fingerprint and export | Partial | Local integrity and DB restore pass, off-host drill blocked | test_ledger.py, test_lifecycle.py, test_manual_workflows.py and PG16 dump/restore. Interrupted export preserves the prior complete copy. The local PostgreSQL drill restored a synthetic shop’s evidence files and signing/PIN material. An independent off-host rehearsal remains open. |
| 27 Security | Tenant separation, role checks, signed hooks, rate limits and protected uploads | Partial | Automated controls pass, operational sign-off blocked | test_security.py, test_no_secret_logging.py, test_delivery_channels.py, test_owner_pin.py and restricted PG login. Remaining access and retention decisions appear below. |
| 28 Demo controls | Replay story, advance/reset clock and demonstrate verification | Complete | Pass | demo-story.spec.ts, test_api_flow.py and test_p1_features.py. Tested against a disposable database. Production-mode access checks covered. |
| 29 Practice phone | Receive a call, use the keypad and reply in a simulated chat | Complete | Pass | demo-story.spec.ts, helpline.spec.ts, test_browser_call.py and test_browser_helpline.py. PIN failure and successful handoff covered. |
| 30 Multi-shop worker | Combine the worker's confirmed jobs without sharing one jeweller's records with another | Complete | Pass in non-demo Chrome and API | test_live_portals_and_lender_shares_require_each_shop_link plus a separate non-demo UI journey. Both links required. One shop's knowledge of a phone number is insufficient. |
| 31 Agent desk | Show upcoming, waiting, completed and recovered work | Complete | Pass | test_p1_features.py and p1.spec.ts cover paused state, decisions, recovery and job/shop scope. |
| 32 UPI and days to pay | Prepare an amount, record the owner's action and show payment delay | Partial | Internal workflow pass, banking handoff blocked | p1.spec.ts and test_days_to_pay. Validate deep link, recipient, amount and statement with the shop's own payment app. |
| 33 Refiner | Share dust details, attach assay, approve a valid recovery and recalculate | Complete | Pass | test_refiner_link_report_and_apply_rerun_the_loss_check and p1.spec.ts. A real PNG crossed the browser boundary. The owner cannot apply an assay above a subsequently reduced dust weight. |
| 34 Lender view | Share bounded, consented totals and payment history | Complete | Pass for display and scope | p1.spec.ts, test_p1_features.py and non-demo Chrome. Revoke the link and it returns 404. Metrics summarize work recorded here. |
| 35 Café assisted setup | Read consent aloud and print a one-use phone setup slip | Partial | UI, PIN and reset pass, assisted-use validation blocked | p1.spec.ts, test_owner_pin.py and test_pin_entry.py. Ask a worker to complete setup without reading the screen. |
| 36 Offline practice | Cache public assets and retry demo writes once when connectivity returns | Complete | Pass within documented demo scope | p1.spec.ts, p1.test.ts and test_an_issue_sent_twice_with_the_same_key_is_recorded_once. Real-shop entry needs connectivity. |
| 37 Ask your book | Answer common shop questions from recorded numbers | Complete | Pass | test_questions_find_their_topic, test_answers_use_only_numbers_from_the_record and test_ask_route use deterministic data. |
| 38 GST drafts | Produce challan and ITC-04 draft data for an accountant | Partial | Calculation and export pass, accountant acceptance blocked | test_p1_features.py covers sent/returned gold, periods and a refiner recheck. Have the shop's CA approve worked examples before operational use. |
| 39 Hallmark | Accept an optional six-character HUID on a returned piece | Complete | Pass for recorded identifier | test_a_hallmark_huid_is_recorded_on_the_return and return validation. Physical hallmark authenticity requires separate evidence. |
| 40 Small-screen and accessible UI | Show next actions, readable status, locale controls and demo hints | Partial | Responsive Chrome checks pass, physical accessibility blocked | p1.spec.ts, intro-phone.spec.ts, screens.spec.ts and dictionary/component tests. Phone profiles use Chromium. Physical Safari, screen readers, contrast across all states and low-literacy tasks still need acceptance. |

The later pilot manuals add named employees, spoken objections, bank matching, real handset operation and video onboarding. Staff revocation, retained audio when transcription fails, bank matching and later dispute are covered in test_pilot_workflows.py and settlement-voice.spec.ts. Browser onboarding and playback were tested in welcome-tour.spec.ts and intro-phone.spec.ts. Short introductions ship in all four languages. Full-length Kannada and Telugu recordings await native script approval. The OpenWA self-chat pilot and an independent handset rehearsal have different evidence requirements. See the [OpenWA pilot](OPENWA_PILOT.md), [phone pilot](LIVE_PHONE_PILOT.md) and [translation review](team/REVIEW_TRANSLATIONS.md).

## What changed during review

| Area | Initial finding | Implemented change and regression check |
|---|---|---|
| Private sharing | Real-shop links combined records based on phone and confirmation alone | Require independent possession of each added shop link. Store selected worker IDs with a lender share. Keep additional secrets in the current page's memory. Test the legacy schema upgrade, revocation and erasure. Changes span api/public.py, db.py, directory.py, records.py and the worker portal. |
| Retired links | Previously issued job or call credentials could still resolve after erasure | Resolve the worker's active status alongside the job/call lookup. An initially ambiguous join caused test failures on both databases. An explicit relationship fixed it. |
| Weighing and assays | A missing scale unit defaulted to grams. Assay photos used the audio allowlist. A corrected dust weight could make an older assay physically impossible | Require a recognized gram unit, reject visibly unstable readings and preserve the photo. Verify a referenced scale photo belongs to this shop before issuing, topping up or logging a return. Serialize assay edits with application, store upload metadata with the report, and check the latest dust weight before a correction is recorded. Covered across voice.py, refiner.py, jobs.py and storage.py. |
| Verifier and exports | A short-code collision could hide a missing receipt. An interrupted/repeated export could obscure the last usable copy | Match the sent receipt to its shop and sequence, honor delivery state, publish a unique completed export and verify its manifest. Correct the public checker and the CLI's unknown-shop result. Covered by ledger.py, cli.py and the API/integration tests. |
| Speech | A closed or unverified turn could reach transcription. The scripted fallback missed short incident reports | Gate audio before transcription. Recognize short incident reports in English, Kannada and Telugu. Grade every policy in the evaluation report. Exercise speech bytes and language routing through a local provider contract. |
| Web and retries | An allowed browser origin could not preflight a retry key. Mobile loading and mic-denial tests targeted obsolete elements | Allow the retry header for trusted origins. Render the shop header while loading, test the visible permission recovery and time a real poster request. Test the current demo gate and isolate e2e provider settings. |
| Dependencies | The npm audit flagged two transitive tool dependencies | Updated cross-spawn from 7.0.6 to 7.1.2 and the affected minimatch from 11.0.9 to 11.0.12 in package-lock.json. Installed from the lock and repeated the full audit. |
| Manuals | Some instructions overstated field coverage, live offline support, anonymity or the absence of employee accounts | Updated README, the architecture, feature, integration, run, production, intro and translation guides. Distinguish historical account tests from this run. |

### OpenWA confirmation recovery drill

The signed webhook stores the received message and a pending confirmation in the same transaction. A second transaction consumes the pending command, checks the worker and slip, confirms the job and queues its receipt. The HTTP handler runs this immediately. The OpenWA worker also drains pending confirmations at startup and during normal operation. A duplicate delivery retains the original message identity.

On SQLite and PostgreSQL, the test terminated an actual disposable Uvicorn process after writing the event and receipt but before commit, then repeated the drill after commit but before the HTTP response. Each new process recovered before any gateway redelivery. Four concurrent deliveries of the original signed message produced one confirmation and one matching receipt. Separate cases covered a corrected slip and worker erasure during the interruption. The external send used a local gateway fixture. See the [operator and migration instructions](OPENWA_PILOT.md#recovering-a-job-confirmation).

## What should change before launch

| Priority | Work and benefit | Complexity | Dependency and acceptance check |
|---|---|---|---|
| High | Extend restart recovery beyond OpenWA job confirmations. Settlement, payment and multi-message dispute flows involve different effects and still need transactional intake and completion. | High | Agree replay rules for the individual commands. Test interrupted intake, receipt dispatch and dialogue state before enabling each channel for real records. |
| Critical | Rehearse a whole-shop restore and schema upgrade off host. Ledger JSONL alone cannot restore worker access, staff, delivery state or evidence files. | Medium | Operations owns encrypted DB, uploads, keys, grants and a recovery copy. Restore to a fresh restricted environment, compare event heads and retrieve a known photo. Record elapsed time and the latest recovered job. |
| High | Assign ownership for uncertain sends, lag and missed updates. Expose pending/unknown counts, oldest message and a reconciliation action. | Medium | External sends can succeed before an acknowledgement is saved. Agree how an operator confirms delivery before resending. Measure p50/p95 user-observed delay on two phones and compare provider vs internal time. |
| High | Approve retention, access expiry and operator recovery. Directory deletion alone cannot remove identifiers in comments, transcripts, uploads or backups. | Medium–high | Shop and operator decide retention by data type, lost-phone handling, owner session invalidation, backup expiry and secret rotation. Rehearse each decision with synthetic records. |
| High | Validate the Kannada voice and keypad route before enabling automated calls. Record native readings and rehearse missed/ambiguous input. | Medium | Fluent workers, a basic handset and a separately approved provider budget. The previous live Kannada run scored 16/20 actions and 2/3 dates. Repeat the published release threshold for each language plus a comprehension test without coaching. |
| High | Validate physical handover and payment evidence with a shop representative. Have the accountant approve GST drafts. | Medium | Use independently weighed samples and statement references. Check partial returns, changed assays, over-return, disputed payment and month/period boundaries. Record who signed off. |
| Medium | Establish peak-load and multi-worker behavior. SSE subscriptions and some process-local state need explicit coordination across replicas. | Medium–high | Agree expected connections, jobs per shop and peak message rates. Rehearse reconnect, queue drain, scheduler ownership and rolling restart before scaling out. |
| Medium | Make delivery/field checks repeatable in CI and watch dependency lifecycle. Add cross-browser and assistive-technology acceptance on devices. | Medium | Disposable database and browser runners, a test phone, an accessibility reviewer and versioned migrations. Upgrade the deprecated test client and lint tooling in a separately tested change. |
| Low | Evaluate an encrypted offline workflow for real shared devices if shops request it. | High | Requires device enrollment, revocation, conflict handling and protection of queued financial data. Measure actual connectivity failures before building it. |

## Run and verify on your own computer

For normal use, start the API in one terminal and the web app in another using the [beginner guide](RUN_LOCALLY.md). It includes the practice login, expected health output and commands to stop both servers. To reproduce this audit while keeping the pilot database and .env separate, start at the repository root on a Mac with uv, Node 24, npm, Chrome and Docker available.

```sh
audit_dir="$(mktemp -d)"
git ls-files -co --exclude-standard -z | rsync -a --from0 --files-from=- ./ "$audit_dir/"
cd "$audit_dir/backend"
export WHATSAPP_PROVIDER=simulator TELEPHONY_PROVIDER=browser
export LYZR_API_KEY="" GEMINI_API_KEY="" GEMINI_API_KEY_SECONDARY="" SARVAM_API_KEY=""
export DATABASE_URL="sqlite:///$audit_dir/backend/data/audit.db" DATABASE_ADMIN_URL=""
unset TEST_DATABASE_URL
export APP_ENV=dev DEMO_MODE=true DEMO_NIGHTLY_RESET=false SCHEDULER_ENABLED=false
uv sync --frozen
uv run ruff check app tests
uv run python -m pytest -q -p tests.route_audit --route-report=../route-report.json
bash scripts/check_postgres.sh
uv run python -m app.cli brain-eval
uv audit --frozen --no-dev
cd "$audit_dir/web"
npm ci
npm test
npm run lint
npm run test:e2e
npm run typecheck
npm audit
```

The browser command builds for production first and uses ports 8100 and 3100. The PostgreSQL script starts and removes its own local container. The zero-key brain evaluation writes its report inside the audit copy. For a schema upgrade, take and restore-test a backup first. Run `uv run python -m app.cli init-db` in the backend using the **schema owner's DATABASE_URL**, then start the application using its restricted runtime login. Existing lender shares with no saved multi-shop scope resolve to the issuing shop in real-shop mode.
