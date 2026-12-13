# API, module and configuration inventory

12 December 2026. This appendix accompanies the [feature-by-feature audit](RELEASE_AUDIT.md).

## API verification

The opt-in pytest recorder observed all 92 HTTP operations in the application OpenAPI schema and 4 WebSocket routes. The table shows response codes and one representative test for each route. The separate real-server SSE check opened each authorized stream and received its initial event. An HTTP 200 can carry a business refusal or an empty result. Each cited test asserts the relevant response or state.

The speech and vision positive paths used provider fixtures. Carrier XML, signatures, tickets and frame handling ran locally. The two carrier sockets below were exercised in their disabled configuration. A physical carrier connection, a new provider account transaction and independent WhatsApp handset delivery remain outstanding.

From the isolated backend directory in the [release instructions](RELEASE_AUDIT.md), run the following. The report stores templates, status codes and test names. Request bodies, private link values and credentials are omitted.

```sh
env -u TEST_DATABASE_URL uv run python -m pytest -q -p tests.route_audit --route-report=../route-report.json
```

| Method | Route | Observed responses | Representative test |
|---|---|---|---|
| GET | `/api/agent/desk` | 200 | [test_desk_and_today_routes](../backend/tests/integration/test_p1_features.py) |
| POST | `/api/ask` | 200 | [test_ask_route](../backend/tests/integration/test_p1_features.py) |
| POST | `/api/auth/login` | 200, 401, 429 | [test_add_karigar_validation](../backend/tests/api/test_api_flow.py) |
| POST | `/api/auth/logout` | 200 | [test_partial_return_close_and_export](../backend/tests/api/test_manual_workflows.py) |
| GET | `/api/auth/me` | 200, 401 | [test_rates_and_settings](../backend/tests/api/test_api_flow.py) |
| GET | `/api/calls/{call_id}` | 200 | [test_the_owner_sees_the_trace_on_the_jobs_call_detail_and_on_the_call](../backend/tests/telephony/test_call_trace.py) |
| POST | `/api/calls/{call_id}/answer` | 404, 409 | [test_tts_only_voices_lines_the_agent_said](../backend/tests/security/test_security.py) |
| POST | `/api/calls/{call_id}/hangup` | 200 | [test_voice_note_demo_rounds_and_call_cleanup](../backend/tests/api/test_manual_workflows.py) |
| POST | `/api/calls/{call_id}/say` | 200, 409 | [test_inbound_phone_line_answers_dues_from_the_database](../backend/tests/api/test_api_flow.py) |
| POST | `/api/calls/{call_id}/say-audio` | 200, 409, 503 | [test_speech_http_contract_for_owner_and_call](../backend/tests/api/test_manual_workflows.py) |
| GET | `/api/calls/{call_id}/session` | 200, 404 | [test_story_end_to_end](../backend/tests/api/test_api_flow.py) |
| POST | `/api/calls/{call_id}/tts` | 200, 403 | [test_speech_http_contract_for_owner_and_call](../backend/tests/api/test_manual_workflows.py) |
| GET | `/api/check/{code}` | 200, 429 | [test_receipt_code_public_check](../backend/tests/api/test_api_flow.py) |
| POST | `/api/demo/clock/reset` | 200 | [test_demo_ring_reuses_active_ring_and_clears_stale_calls](../backend/tests/api/test_api_flow.py) |
| POST | `/api/demo/create-job` | 200 | [test_demo_create_job_and_reset](../backend/tests/api/test_api_flow.py) |
| POST | `/api/demo/jump` | 200, 401 | [test_demo_ring_reuses_active_ring_and_clears_stale_calls](../backend/tests/api/test_api_flow.py) |
| POST | `/api/demo/reset` | 200, 401, 404 | [test_demo_create_job_and_reset](../backend/tests/api/test_api_flow.py) |
| POST | `/api/demo/ring` | 200 | [test_demo_ring_reuses_active_ring_and_clears_stale_calls](../backend/tests/api/test_api_flow.py) |
| GET | `/api/demo/state` | 200 | [test_demo_create_job_and_reset](../backend/tests/api/test_api_flow.py) |
| POST | `/api/demo/tamper/app-edit` | 200 | [test_story_end_to_end](../backend/tests/api/test_api_flow.py) |
| POST | `/api/demo/tamper/insider-edit` | 200, 404 | [test_story_end_to_end](../backend/tests/api/test_api_flow.py) |
| POST | `/api/demo/tick` | 200 | [test_voice_note_demo_rounds_and_call_cleanup](../backend/tests/api/test_manual_workflows.py) |
| GET | `/api/f/{token}` | 200 | [test_refiner_link_report_and_apply_rerun_the_loss_check](../backend/tests/integration/test_p1_features.py) |
| POST | `/api/f/{token}` | 200, 400, 409, 415 | [test_itc04_counts_a_job_s_losses_once_after_a_refiner_recheck](../backend/tests/integration/test_p1_features.py) |
| GET | `/api/health` | 200 | [test_health](../backend/tests/api/test_api_flow.py) |
| GET | `/api/jobs` | 200, 401 | [test_voice_parse_prefills_but_does_not_issue](../backend/tests/api/test_api_flow.py) |
| POST | `/api/jobs` | 201, 400, 401, 403, 404, 409, 422 | [test_calls_respect_consent](../backend/tests/api/test_api_flow.py) |
| GET | `/api/jobs/{job_id}` | 200, 401, 404 | [test_story_end_to_end](../backend/tests/api/test_api_flow.py) |
| POST | `/api/jobs/{job_id}/calls` | 200, 409 | [test_demo_ring_reuses_active_ring_and_clears_stale_calls](../backend/tests/api/test_api_flow.py) |
| POST | `/api/jobs/{job_id}/close` | 200, 409 | [test_partial_return_close_and_export](../backend/tests/api/test_manual_workflows.py) |
| POST | `/api/jobs/{job_id}/corrections` | 200 | [test_dispute_from_parchi_link_and_owner_correction](../backend/tests/api/test_api_flow.py) |
| PUT | `/api/jobs/{job_id}/due-date` | 200 | [test_two_staff_are_attributed_and_revocation_blocks_existing_cookie](../backend/tests/api/test_pilot_workflows.py) |
| POST | `/api/jobs/{job_id}/due-date/decision` | 200 | [test_story_end_to_end](../backend/tests/api/test_api_flow.py) |
| POST | `/api/jobs/{job_id}/payments` | 200, 404 | [test_story_end_to_end](../backend/tests/api/test_api_flow.py) |
| POST | `/api/jobs/{job_id}/payments/{payment_seq}/bank-match` | 200, 401, 409 | [test_payment_evidence_preserves_record_and_objection](../backend/tests/api/test_pilot_workflows.py) |
| POST | `/api/jobs/{job_id}/refiner` | 201, 409 | [test_itc04_counts_a_job_s_losses_once_after_a_refiner_recheck](../backend/tests/integration/test_p1_features.py) |
| POST | `/api/jobs/{job_id}/refiner/{request_id}/apply` | 200, 400 | [test_itc04_counts_a_job_s_losses_once_after_a_refiner_recheck](../backend/tests/integration/test_p1_features.py) |
| POST | `/api/jobs/{job_id}/returns` | 200, 400, 409, 422 | [test_story_end_to_end](../backend/tests/api/test_api_flow.py) |
| POST | `/api/jobs/{job_id}/settlement` | 200 | [test_story_end_to_end](../backend/tests/api/test_api_flow.py) |
| POST | `/api/jobs/{job_id}/top-up` | 200, 400 | [test_whatsapp_language_choice_changes_the_next_receipt](../backend/tests/api/test_delivery_channels.py) |
| GET | `/api/k/{token}` | 200, 404 | [test_his_own_page_shows_both_jewellers_but_each_shop_sees_only_its_own](../backend/tests/integration/test_p1_features.py) |
| POST | `/api/k/{token}/call-line` | 200 | [test_inbound_phone_line_answers_dues_from_the_database](../backend/tests/api/test_api_flow.py) |
| GET | `/api/k/{token}/calls/active` | 200 | [test_demo_ring_reuses_active_ring_and_clears_stale_calls](../backend/tests/api/test_api_flow.py) |
| GET | `/api/k/{token}/helpline/callers` | 200 | [test_call_as_another_karigar_is_demo_only_and_stays_in_the_shop](../backend/tests/telephony/test_browser_helpline.py) |
| DELETE | `/api/k/{token}/record-share` | 200 | [test_work_record_share_expiry_and_revocation](../backend/tests/api/test_api_flow.py) |
| POST | `/api/k/{token}/record-share` | 201, 400 | [test_work_record_share_expiry_and_revocation](../backend/tests/api/test_api_flow.py) |
| POST | `/api/k/{token}/shops` | 200, 400 | [test_live_portals_and_lender_shares_require_each_shop_link](../backend/tests/integration/test_p1_features.py) |
| GET | `/api/karigars` | 200, 401 | [test_today_and_karigars](../backend/tests/api/test_api_flow.py) |
| POST | `/api/karigars` | 201, 400, 409, 422 | [test_add_karigar_validation](../backend/tests/api/test_api_flow.py) |
| GET | `/api/karigars/{karigar_id}` | 200 | [test_inbound_phone_line_answers_dues_from_the_database](../backend/tests/api/test_api_flow.py) |
| PUT | `/api/karigars/{karigar_id}/consent` | 200 | [test_calls_respect_consent](../backend/tests/api/test_api_flow.py) |
| DELETE | `/api/karigars/{karigar_id}/personal-data` | 200 | [test_erasure_clears_pin_fields_and_codes](../backend/tests/auth/test_owner_pin.py) |
| POST | `/api/karigars/{karigar_id}/pin-reset` | 200, 401, 404 | [test_reset_clears_pin_and_lock_and_is_in_chain](../backend/tests/auth/test_owner_pin.py) |
| POST | `/api/karigars/{karigar_id}/pin-setup-code` | 200, 401, 404 | [test_code_shown_once_and_stored_hashed](../backend/tests/auth/test_owner_pin.py) |
| PUT | `/api/karigars/{karigar_id}/upi` | 200, 400 | [test_upi_id_is_checked_shown_to_the_owner_and_erased_with_him](../backend/tests/integration/test_p1_features.py) |
| POST | `/api/ledger/backup` | 200 | [test_partial_return_close_and_export](../backend/tests/api/test_manual_workflows.py) |
| POST | `/api/ledger/fingerprint` | 200 | [test_partial_return_close_and_export](../backend/tests/api/test_manual_workflows.py) |
| GET | `/api/ledger/verify` | 200, 401 | [test_demo_create_job_and_reset](../backend/tests/api/test_api_flow.py) |
| GET | `/api/p/{token}` | 200, 404 | [test_dispute_from_parchi_link_and_owner_correction](../backend/tests/api/test_api_flow.py) |
| POST | `/api/p/{token}/confirm` | 200, 404 | [test_dispute_from_parchi_link_and_owner_correction](../backend/tests/api/test_api_flow.py) |
| POST | `/api/p/{token}/dispute` | 200 | [test_dispute_from_parchi_link_and_owner_correction](../backend/tests/api/test_api_flow.py) |
| POST | `/api/p/{token}/payment-confirm` | 200 | [test_payment_evidence_preserves_record_and_objection](../backend/tests/api/test_pilot_workflows.py) |
| POST | `/api/p/{token}/payment-dispute` | 200 | [test_payment_evidence_preserves_record_and_objection](../backend/tests/api/test_pilot_workflows.py) |
| POST | `/api/p/{token}/settlement` | 200, 400 | [test_story_end_to_end](../backend/tests/api/test_api_flow.py) |
| POST | `/api/p/{token}/voice-note` | 201 | [test_spoken_objection_survives_without_transcription](../backend/tests/api/test_pilot_workflows.py) |
| GET | `/api/r/{token}` | 200, 404 | [test_work_record_share_expiry_and_revocation](../backend/tests/api/test_api_flow.py) |
| GET | `/api/rates` | 200, 401 | [test_rates_and_settings](../backend/tests/api/test_api_flow.py) |
| POST | `/api/rates` | 201, 400 | [test_rates_and_settings](../backend/tests/api/test_api_flow.py) |
| GET | `/api/reports/itc04` | 200, 400 | [test_itc04_counts_a_job_s_losses_once_after_a_refiner_recheck](../backend/tests/integration/test_p1_features.py) |
| PUT | `/api/shop/settings` | 200, 400 | [test_rates_and_settings](../backend/tests/api/test_api_flow.py) |
| GET | `/api/sim/owner` | 200, 401 | [test_voice_note_demo_rounds_and_call_cleanup](../backend/tests/api/test_manual_workflows.py) |
| POST | `/api/sim/owner/send` | 200 | [test_voice_note_demo_rounds_and_call_cleanup](../backend/tests/api/test_manual_workflows.py) |
| GET | `/api/sim/whatsapp/{token}` | 200 | [test_story_end_to_end](../backend/tests/api/test_api_flow.py) |
| POST | `/api/sim/whatsapp/{token}/send` | 200, 404 | [test_whatsapp_simulator_buttons_and_commands](../backend/tests/api/test_api_flow.py) |
| POST | `/api/sim/whatsapp/{token}/voice-note` | 200 | [test_voice_note_demo_rounds_and_call_cleanup](../backend/tests/api/test_manual_workflows.py) |
| GET | `/api/stream` | 401 + 200 (SSE) | [test_owner_routes_need_login](../backend/tests/security/test_security.py) |
| GET | `/api/stream/calls/{call_id}` | 404 + 200 (SSE) | [test_stream_rejects_an_unknown_link](../backend/tests/api/test_manual_workflows.py) |
| GET | `/api/stream/k/{token}` | 404 + 200 (SSE) | [test_stream_rejects_an_unknown_link](../backend/tests/api/test_manual_workflows.py) |
| GET | `/api/stream/p/{token}` | 404 + 200 (SSE) | [test_stream_rejects_an_unknown_link](../backend/tests/api/test_manual_workflows.py) |
| POST | `/api/telephony/plivo/answer/{call_id}` | 200 | [test_voice_note_demo_rounds_and_call_cleanup](../backend/tests/api/test_manual_workflows.py) |
| POST | `/api/telephony/plivo/hangup/{call_id}` | 200 | [test_voice_note_demo_rounds_and_call_cleanup](../backend/tests/api/test_manual_workflows.py) |
| POST | `/api/telephony/plivo/inbound` | 200, 403 | [test_signed_inbound_creates_a_single_use_carrier_connection](../backend/tests/api/test_delivery_channels.py) |
| GET | `/api/today` | 200, 401 | [test_today_and_karigars](../backend/tests/api/test_api_flow.py) |
| POST | `/api/uploads/scale-photo` | 201, 415 | [test_only_saved_scale_photos_are_attached_to_new_ledger_entries](../backend/tests/api/test_manual_workflows.py) |
| GET | `/api/uploads/{upload_id}` | 200, 401 | [test_scale_reading_requires_an_explicit_gram_unit_and_a_steady_display](../backend/tests/api/test_manual_workflows.py) |
| POST | `/api/voice/dictate` | 200, 401, 413, 422, 503 | [test_dictation_validates_before_provider](../backend/tests/api/test_dictation.py) |
| POST | `/api/voice/parse-job` | 200, 401 | [test_voice_parse_prefills_but_does_not_issue](../backend/tests/api/test_api_flow.py) |
| POST | `/api/voice/speak` | 200, 503 | [test_speech_http_contract_for_owner_and_call](../backend/tests/api/test_manual_workflows.py) |
| POST | `/api/voice/transcribe` | 200, 503 | [test_speech_http_contract_for_owner_and_call](../backend/tests/api/test_manual_workflows.py) |
| POST | `/api/whatsapp/openwa/webhook` | 200, 401, 403, 503 | [test_openwa_confirmation_updates_owner_job_once](../backend/tests/api/test_openwa.py) |
| GET | `/api/whatsapp/webhook` | 200, 403 | [test_meta_webhook_signature](../backend/tests/security/test_security.py) |
| POST | `/api/whatsapp/webhook` | 200, 401 | [test_meta_webhook_signature](../backend/tests/security/test_security.py) |
| WS | `/api/telephony/browser/call/{call_id}` | 101, 4403, 4503 | [test_answering_runs_language_name_and_pin_then_the_call_screen_takes_over](../backend/tests/telephony/test_browser_call.py) |
| WS | `/api/telephony/browser/helpline` | 101, 4403, 4503 | [test_key_9_on_the_keypad_helpline_hands_the_assistant_to_the_call_screen](../backend/tests/telephony/test_browser_call.py) |
| WS | `/api/telephony/plivo/inbound-stream/{call_ref}` | 4403 | [test_carrier_streams_stay_closed_when_using_browser_phone](../backend/tests/api/test_manual_workflows.py) |
| WS | `/api/telephony/plivo/stream/{call_id}` | 4403 | [test_carrier_streams_stay_closed_when_using_browser_phone](../backend/tests/api/test_manual_workflows.py) |

## Module map

Modules sharing a row collaborate on the same workflow. Python package initializers expose the corresponding package or select its provider. The API entry point and screens meet through the same-origin /api proxy.

| Location | Modules and responsibility |
|---|---|
| backend/app | main starts the API, middleware and background services. config validates settings. context wires dependencies. db owns tables, triggers and additive upgrades. cli provides operator commands. seed loads synthetic shops. evals and evals_brain run provider and conversation checks. i18n and i18n_indic_messages supply business messages. |
| api/ | owner handles authenticated shop operations. public handles token-scoped worker, refiner, lender and call actions. channels terminates messaging and media callbacks. demo controls practice-only state. deps supplies authentication and limits. schemas validates request shapes. |
| core/ | clock supplies actual and demo time. realtime publishes and subscribes to local events. security signs tokens and verifies credentials. |
| domain/ | units converts weights and currency. job applies authorized events to job state. loss calculates mass balance and tolerance. ledger hashes and checks event history. hinglish parses job descriptions. grounding validates numbers against supplied facts. |
| services/ | jobs handles business commands. store handles sequence locking, append, replay and transactions. idempotency coalesces retried writes. views and desk build dashboard, job and agent read models. ledger exports, anchors and verifies. |
| services/ | directory and names resolve workers, contact and display names. staff handles employee authentication and attribution. pin handles codes, PIN setup and lockouts. links derives capability URLs. records builds and scopes private shareable history. |
| services/ | notify manages the delivery outbox and acknowledgements. inbound routes received actions. scheduler plans reminders and calls. demo_reset manages practice resets. assistant answers incoming questions. ask computes owner-facing answers. voice prepares draft values. loss_note grounds explanatory text. gst produces drafts. refiner manages assay requests and corrections. |
| integrations/ | ai dispatches model tasks. lyzr is the Lyzr client, lyzr_agents defines agents, lyzr_dictation and its voice guide handle dictation. gemini covers model fallback and vision. sarvam handles recognition, synthesis and quotas. whatsapp and openwa adapt messaging providers. storage validates and stores attachments. |
| agent/ | calls owns sessions and call state. policy, brain, script and script_indic choose the next turn. tools restrict effects. audio handles codecs. trace records policy decisions. prompts contains the call instructions. plivo provides compatibility with the transport layer. |
| helpline/ and telephony/ | machine and language implement keypad and language navigation. ports specifies the actions and persistence interface. service connects them to the ledger. prompts, prompts_actions and prompts_indic provide spoken menus. Telephony base, browser and plivo adapt transport frames. bridge drives both the media stream and keypad handoff. |
| web/app | layout and globals supply layout and styles. login signs in. The owner route group holds Today, jobs, issue, detail, return, workers, ledger, settings and demo screens. Public paths /p, /k, /r and /f show job slips, worker portals, lender records and refiner reports. /phone runs the practice phone and /check verifies a receipt. |
| web/components | owner components implement the shell, job panels/rows, agent desk, date changes, timeline, voice capture, scale upload, call transcript, café setup, offline status, questions and refiner controls. karigar implements the public header, keypad, conversation and WhatsApp thread. parchi renders the slip and loss. ui, help and brand supply common controls, onboarding and identity. |
| web/lib and public | api handles HTTP and errors. types defines payloads. hooks and live handle reads and SSE invalidation. speech controls browser audio. offline queues demo writes. format handles display units. The i18n modules hold the four locales. public contains the service worker, fonts, icons and help media. |
| deploy, backend/scripts and video | Caddy and systemd examples configure hosts and processes. setup.sh targets the resettable demo. staging.env.example documents isolated staging. check_postgres.sh performs a disposable database restore drill. openwa_self_reply.py supports the explicit one-number pilot. video scripts prepare voice samples, artwork, narration and encoded help clips. |

## Configuration inventory

All 82 backend Settings fields are listed below as environment variable names. Defaults, types and startup validators are in [config.py](../backend/app/config.py). Use the [environment example](../backend/.env.example) for setup. This inventory reads the source declaration only.

| Area | Variables | Purpose |
|---|---|---|
| Runtime, public origins and locale | `APP_ENV`, `DEMO_MODE`, `DEMO_LANGUAGE`, `TIMEZONE`, `PUBLIC_WEB_URL`, `PUBLIC_API_URL`, `CORS_ORIGINS` | Deployment mode gates demo features. Origins govern cookie-based browser access. |
| Database, files and evidence | `DATABASE_URL`, `DATABASE_ADMIN_URL`, `STORAGE_DIR`, `BACKUP_DIR`, `MAX_UPLOAD_BYTES` | Use restricted runtime credentials and private file storage. The separate administrative URL supports specific demo operations. |
| Session, PIN and throttling | `SECRET_KEY`, `SESSION_COOKIE_SECURE`, `SESSION_MAX_AGE_S`, `PIN_PEPPER`, `RATE_LIMIT_PER_MINUTE`, `LOGIN_RATE_LIMIT_PER_MINUTE` | Signing and PIN secrets must survive restart. Apply secure cookies for HTTPS. |
| Sarvam voice | `SARVAM_API_KEY`, `SARVAM_BASE_URL`, `SARVAM_STT_MODEL`, `SARVAM_STT_MODE`, `SARVAM_STT_REALTIME_MODEL`, `SARVAM_TTS_MODEL`, `SARVAM_TTS_SPEAKER`, `SARVAM_TTS_SPEAKER_HI`, `SARVAM_TTS_SPEAKER_EN`, `SARVAM_TTS_SPEAKER_TE`, `SARVAM_TTS_SPEAKER_KN`, `SARVAM_TIMEOUT_S`, `SARVAM_DAILY_CHAR_CAP`, `SARVAM_TOTAL_CHAR_CAP` | Speech and realtime models, language-specific speakers, timeout and database-backed character budgets. |
| Gemini | `GEMINI_API_KEY`, `GEMINI_API_KEY_SECONDARY`, `GEMINI_MODEL`, `GEMINI_FAST_MODEL`, `GEMINI_BASE_URL`, `GEMINI_TIMEOUT_S`, `GEMINI_RETRY_DELAY_S`, `GEMINI_FALLBACK_MODEL`, `GEMINI_DAILY_CAP` | Model and credential fallback, vision, request timing and daily budget. |
| Lyzr | `LYZR_API_KEY`, `LYZR_DICTATION_ENABLED`, `LYZR_DICTATION_DAILY_CAP`, `LYZR_BASE_URL`, `LYZR_TIMEOUT_S`, `LYZR_PROVIDER_ID`, `LYZR_CREDENTIAL_ID`, `LYZR_MODEL`, `LYZR_DAILY_RUN_CAP`, `LYZR_AGENT_EXTRACT`, `LYZR_AGENT_NOTE`, `LYZR_AGENT_CALL`, `LYZR_AGENT_CHAT` | Studio configuration, agent IDs, credential reference, chat and dictation limits. |
| WhatsApp | `WHATSAPP_PROVIDER`, `OPENWA_URL`, `OPENWA_API_KEY`, `OPENWA_SESSION_ID`, `OPENWA_WEBHOOK_SECRET`, `META_WA_TOKEN`, `META_WA_PHONE_NUMBER_ID`, `META_WA_APP_SECRET`, `META_WA_VERIFY_TOKEN`, `META_GRAPH_VERSION`, `META_WA_TEMPLATE_NAME`, `META_WA_TEMPLATE_LANG`, `META_WA_TEMPLATE_CODES` | Select the simulator, linked OpenWA session or optional Meta adapter. Configure only the intended adapter. |
| Phone | `TELEPHONY_PROVIDER`, `PLIVO_AUTH_ID`, `PLIVO_AUTH_TOKEN`, `PLIVO_NUMBER`, `CALL_BRAIN`, `CALL_MAX_SECONDS` | Choose browser or physical carrier transport, the turn policy and call limit. |
| Rounds and resets | `CALL_HOURS_START`, `CALL_HOURS_END`, `CALL_MAX_ATTEMPTS_PER_DAY`, `UNCONFIRMED_REMINDER_HOURS`, `UNPAID_NUDGE_DAYS`, `SCHEDULER_INTERVAL_S`, `SCHEDULER_ENABLED`, `DEMO_NIGHTLY_RESET`, `DEMO_RESET_HOUR` | Control automatic actions, time windows and demo-only reset. |

The web build reads `API_URL` for its backend rewrite, `HGH_WEB_BUILD_DIR` for build output and `NEXT_PUBLIC_LYZR_HELPLINE_NUMBER` for the displayed dial link. A browser-visible phone number is public configuration. Production mode also controls service-worker registration. `TEST_DATABASE_URL` selects a disposable backend test database. The optional `--route-report` recorder runs inside pytest only.
