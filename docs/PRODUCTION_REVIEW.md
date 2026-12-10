# Production review and shop acceptance plan

**Release decision: internal staging with synthetic records.** Real gold, shop records, phone numbers and payments should enter the system after the shop and operator have demonstrated the controls below. Use a separate hostname, database, storage and secrets from the public demo. The existing deploy/setup.sh provisions a resettable public demo.

## Follow one job through the code

| Stage | Where to read | What to check yourself |
|---|---|---|
| Identity | backend/app/api/deps.py, core/security.py, services/directory.py | Owner login verifies a salted passcode hash and signs a cookie containing the shop ID. Open two different shops in separate browsers. Each owner should see only their own records. |
| Issue | web/app/(owner)/jobs/new, backend/app/services/jobs.py | Voice or typing fills a draft. The human approves the karigar, weight, purity, wastage, date and labour. Compare the issued parchi with the approved form. |
| Ledger | services/store.py, domain/job.py, domain/ledger.py | A transaction appends a sequenced event with the previous hash and updates the job summary. A receipt can witness earlier history. Save one receipt outside the shop database and verify it after a restore. A matching chain alone cannot establish the physical weight. |
| Returns and disputes | services/jobs.py, domain/loss.py, services/refiner.py | Weights use integer milligrams, amounts use paise. Corrections append a reason. Check partial returns, stones, scrap, dust recovery, two simultaneous updates and disputed settlement with a jeweller. |
| Payment | api/owner.py, web/components/owner/job-panels.tsx | The UPI link initiates payment in another app. Recording a payment is a human assertion. Reconcile the reference and amount against an actual statement before describing a payment as settled. |
| Shared access | api/public.py, services/links.py, services/records.py | A person who holds a bearer link can use its permitted actions. Check forwarding, revocation, phone reassignment and expiry with the shop. Review cross-shop linking separately. |
| Calls and messages | api/channels.py, agent/calls.py, agent/policy.py, telephony/bridge.py | The browser transports the conversation. Lyzr supplies answers when configured. Check PIN handling, consent, a provider timeout, a wrong amount, operator takeover and what appears in the transcript. Production Plivo outbound is gated pending identity verification. |
| Delivery and operations | services/notify.py, services/scheduler.py, app/main.py, deploy/ | Database writes and external delivery have different failure modes. Simulate an outage in staging and reconcile the outstanding notifications against committed events. |
| Browser storage | web/public/sw.js, web/lib/offline.ts | Only public assets go in the service worker cache. Non-demo issues and returns require a connection. Try logout with the network disconnected and confirm that the screen reports failure. |

## Decisions and evidence required before launch

| Priority | Decision or engineering work | Evidence for sign-off |
|---|---|---|
| Blocker | Give each employee a named account, roles, revocable sessions and a recovery path. The current cookie represents one shop and the login is shared. | Remove one employee and verify their existing session loses access while a second employee can still work. Attribute a correction to a named individual. |
| Blocker | Separate the schema owner from the application role in PostgreSQL. Production startup checks the schema and ledger triggers read-only. Use a migration role for init-db. Versioned upgrades, database grants and rollback still need a rehearsal. | Start using restricted database credentials, upgrade a copy of an earlier shop, compare event counts, receipt codes and balances. |
| Blocker | Choose a recovery time and acceptable data-loss window. Back up the database, uploads and keys in separately controlled encrypted storage. Keep receipt witnesses or signed checkpoints off the application host. | Restore to a blank environment. Verify all expected shops, event counts, hashes, images, PINs and links. Record elapsed time and the latest restored event. PostgreSQL documents dump, filesystem and continuous recovery options. [PostgreSQL backup and restore](https://www.postgresql.org/docs/current/backup.html) |
| Blocker | Approve the payment reconciliation workflow. The payment form reuses a retry key on a repeat submission with the same details while it stays open. Establish reconciliation for a page reload, two devices, cash and manual references. | Submit a payment twice, disconnect after the first response, then reconcile one accounting entry against one bank reference. |
| Blocker | Review possession-based links and the phone-number-based multi-shop match. Decide which actions need stronger identity, individual expiry, revocation and re-verification. | A recycled phone number or a forwarded link cannot disclose a previous worker's balances or approve a binding change. |
| Blocker | Agree which names, weights, financial details, transcripts and audio external AI or messaging providers may receive, their retention, and who can delete or export records. | Review example outbound payloads using fictitious people. Test opt-out, export, deletion and retained ledger evidence with the shop. |
| Before real calls | Pick browser-only or a telephone carrier, budget per shop, explicit opt-in, retry hours and escalation contact. Lyzr provides reasoning. Carrier delivery and third-party settings need separate verification. | Complete a consented staging call on each supported language and device. A wrong recipient hears no job facts. Capture delivery, cost and fallback evidence. |
| Before multiple workers | Rate limits and live update subscriptions are process-local. Coordinate scheduling, webhook deduplication, background delivery and retry ownership across workers. | Restart during delivery and run two workers under load. Check no duplicate calls, lost updates or duplicate ledger writes. |
| Before public traffic | Verify TLS and trusted proxy settings, secret rotation, dependency advisories, access logs across every layer, upload validation, resource limits, monitoring and rollback. | Independent security review, dependency inventory, staging load results, redaction checks and a tested incident contact. |
| Before field rollout | Validate Kannada first with native-speaking karigars, especially consent, numbers, corrections and settlement. Then review other languages. | Each participant completes issue, confirmation, disagreement and payment tasks without coaching. Record ambiguities and obtain consent before recording audio. |

## Small product decisions to review

- Verify the new payment labels with the shop. Opening a UPI link does not establish payment. A worker confirms from the parchi, and the shop records a match after reviewing its bank statement.
- Show the most recent successful backup and the most recent **tested restore** as separate timestamps.
- Check that a recorded weight or settlement objection remains playable after the shop publishes a correction.
- Give the owner a single queue for delivery failures, requested callbacks and unresolved differences. Include who owns each follow-up and when it is due.
- Put expiry and “revoke access” next to every share action. Ask for fresh confirmation when a phone number or UPI ID changes.
- Offer offline entry on real shared phones only after defining device enrollment, encryption, shop isolation and recovery for unsent work.

## Operating boundaries

Use a protected secret store or root-owned environment file. Generate independent SECRET_KEY and PIN_PEPPER values and keep their recovery copies. Set APP_ENV=prod, DEMO_MODE=false, SESSION_COOKIE_SECURE=true, and explicit HTTPS public API, web and CORS origins. Leave demo reset, administrative database credentials and automatic calls disabled. Start with the browser transport and simulated delivery on staging. Confirm the active provider at /api/health and verify a controlled delivery separately.

Provision a new staging shop from the backend directory with the staging environment already loaded:

```sh
uv run python -m app.cli init-db
uv run python -m app.cli create-shop pilot_shop "Pilot Jewellers"
uv run python -m app.cli verify pilot_shop
```

The second command prompts privately for a password. Put it in a password manager. Verify the expected shop and event count when interpreting the third command. Generate secrets privately with `openssl rand -hex 32` once per secret. Keep those outputs out of chat, logs and source control. Run production services behind HTTPS and bind application ports to loopback. The same signing secret is used by multiple link types; rehearse replacement and reissuing links on a restored copy first.

For proposed recovery targets, ask the shop how many minutes of data it can reconstruct from signed receipts and how long it can work by hand. Use those answers to set the backup schedule and on-call response. Assign a person and date to each unresolved gate before a real deployment.

## Rehearse on a dedicated staging host

Use synthetic records and the [staging environment example](../deploy/staging.env.example). Keep the existing demo on its own host. On a server with the application installed at /opt/hgh/app, Caddy configured for the staging name, and the two systemd units installed, these commands prepare a fresh environment file. Run them on that server. The initial test guards against replacing an existing file.

```sh
sudo install -d -m 700 /etc/hgh
sudo test ! -e /etc/hgh/backend.env && sudo install -m 600 /opt/hgh/app/deploy/staging.env.example /etc/hgh/backend.env
sudoedit /etc/hgh/backend.env
sudo install -d -o hgh -g hgh -m 700 /var/lib/hgh-staging/uploads /var/lib/hgh-staging/backups
```

Set DATABASE_URL to the SQLAlchemy PostgreSQL URL supplied by your operator, using the postgresql+psycopg scheme. Use a separate schema owner for the one-time init-db invocation and the restricted application account for the service. Leave provider credentials empty for the synthetic rehearsal, then configure commercial accounts after approval. The service account needs access to its data folders. Add /var/lib/hgh-staging to the systemd writable paths if your host restricts them.

After schema provisioning, start the services, inspect their status and confirm the HTTPS endpoint from outside the server. Replace the example hostname in the last command.

```sh
sudo systemctl daemon-reload
sudo systemctl restart hgh-backend hgh-web
sudo systemctl status hgh-backend hgh-web --no-pager
sudo journalctl -u hgh-backend -n 40 --no-pager
curl -fsS https://example.invalid/api/health
```

A healthy non-demo response includes demo=false. The health endpoint reports configured capabilities. Use synthetic jobs for a real end-to-end delivery check. Real delivery requires a configured provider. Give the operator a private path to report incidents and inspect logs before sharing them with anyone.

## Evidence from the local review

The full SQLite backend suite passed 554 tests. The frontend passed 30 unit tests, type checking, lint, a production build and 42 Playwright cases. The PostgreSQL 16 drill ran 20 targeted API and concurrency tests, restored the database, compared its ordered event hashes, and reopened it with a restricted application login. A separate SQLite restore verified the original ledger head and event count. Both drills used synthetic records. Runtime dependency audits reported zero known vulnerabilities in the installed web and backend dependency sets. Repeat the checks for the release commit.

The live Lyzr job dictation check sent synthetic English, Kannada, Telugu and Hindi recordings. In Chrome, the English recording produced “Give Ramesh 62.4 grams of 22 karat gold.” Weight stayed blank during transcript review, then the draft contained 62.4 grams after acceptance. The Kannada, Telugu and Hindi samples returned the expected weight of 10 grams. This sample covers one recording per language.

Real handset calls, WhatsApp delivery, the staging hostname, bank settlement, physical weights, shop-floor microphone accuracy and native-speaker comprehension still require field checks. Assign a shop representative to sign off weights and settlement, a fluent worker to sign off consent and call language, and an operator to sign off access, backup recovery and incident response.

## Kannada shop pilot

Use one jeweller, two Kannada-speaking karigars, a basic handset and practice records. Ask each person to perform the steps aloud without hints. Note each time they need someone else to read, type or explain a prompt.

1. On the browser phone, select Kannada, enter the practice PIN, press a wrong key, then press 0 to repeat. Hear dues with 2 and request a shop callback with 6. Check the owner desk for the request.
2. Assign a carrier number to **Har Gram Hisab Voice Guide** in Lyzr Studio and dial it from the handset. Ask in Kannada how to replay a prompt or reach a person. Configure a staffed escalation destination and verify the transfer with the person who answers it. Private ledger access on the public line requires a tested keypad and caller verification integration. [Lyzr phone setup](https://docs.lyzr.ai/enterprise/learn/cookbooks/voice-agent-knowledge-base)
3. Dictate a job and compare the spoken readback to the scale. Start a separate draft for the other karigar without saying a weight. Confirm that the old weight and date have cleared. Try an explicit correction on the same draft.
4. Record an objection to a settlement with transcription unavailable. On the owner account, open the job history and play the saved objection. Open a revised proposal and check that the original objection remains on the earlier entry.
5. With practice money, record a payment, confirm receipt from the parchi, and match a synthetic statement reference from the shop account. Report that the payment did not arrive. Both views should show the dispute and preserve the previous evidence. The balance uses recorded payments and flags the dispute. Shop staff enter the match after reviewing the bank statement.
6. Have two staff members update one job. Confirm that the history identifies each by name. Revoke one account and verify that its existing session can no longer read the job.

Include the upload directory in the restore exercise. Voice recordings are stored there, while their references and digests are in the ledger. Review the new Kannada, Hindi and Telugu text with fluent speakers before field use.
