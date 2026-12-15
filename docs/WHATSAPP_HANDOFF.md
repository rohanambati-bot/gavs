# WhatsApp integration handoff

## Current behavior

The public jury service uses `APP_ENV=jury` and `WHATSAPP_PROVIDER=simulator`. It creates synthetic shops on demand. The browser phone displays a simulated chat, and replies run through the same business rules as provider messages. It supports parchi confirmation and objection, job and dues queries, language preferences and available voice-note workflows. The backend checks the worker and the current record before applying a decision. Browser access links are scoped bearer credentials. Keep them out of screenshots, logs and bug reports.

Meta Cloud API and OpenWA adapters are retained. The webhook verifies the provider signature, decodes inbound messages and delivery updates, and dispatches through the common handler. The outbox separates account changes from delivery, handles provider retries and deduplicates actions. A successful simulator reply is evidence of the workflow only.

| Area | Files |
| --- | --- |
| Provider selection and secret validation | [config.py](../backend/app/config.py), [context.py](../backend/app/context.py) |
| Meta payloads, interactive messages and media | [whatsapp.py](../backend/app/integrations/whatsapp.py) |
| OpenWA adapter | [openwa.py](../backend/app/integrations/openwa.py), [OpenWA pilot](OPENWA_PILOT.md) |
| Inbound webhooks, simulator routes and events | [channels.py](../backend/app/api/channels.py) |
| Worker lookup, replay handling, language and authorized actions | [inbound.py](../backend/app/services/inbound.py), [jobs.py](../backend/app/services/jobs.py), [notify.py](../backend/app/services/notify.py) |
| Browser chat and guided practice | [phone.tsx](../web/app/phone/%5Btoken%5D/phone.tsx), [jury-story.tsx](../web/components/owner/jury-story.tsx) |

## Provider settings

| Profile | Environment variables |
| --- | --- |
| Simulator | `WHATSAPP_PROVIDER=simulator`. No provider credentials. |
| Meta Cloud API | `WHATSAPP_PROVIDER=meta`, `META_WA_TOKEN`, `META_WA_PHONE_NUMBER_ID`, `META_WA_APP_SECRET`, `META_WA_VERIFY_TOKEN`. Review the configured `META_GRAPH_VERSION` against the app’s supported API versions before the pilot. Approved reminders outside the messaging window also need `META_WA_TEMPLATE_NAME` and the applicable `META_WA_TEMPLATE_CODES` or `META_WA_TEMPLATE_LANG`. |
| OpenWA | `WHATSAPP_PROVIDER=openwa`, `OPENWA_URL`, `OPENWA_API_KEY`, `OPENWA_SESSION_ID`, `OPENWA_WEBHOOK_SECRET`. Use an HTTPS provider endpoint for remote installation. |

The public service has no Meta or OpenWA provider credentials configured. For a live pilot, obtain access to a Meta business/app and test phone number, grant the token messaging permissions, confirm the webhook subscription and use an explicitly approved test recipient. Verify the pricing and account limits before sending. An OpenWA pilot requires a separately authorized gateway and linked session. Keep `APP_ENV=jury` on the public service. Its startup validation rejects live providers.

## Testing

For local testing without external services, run `./scripts/run_local_demo.sh` and open **Start guided experience**. Confirm the first parchi in the chat. Reload and verify the recorded decision, then try a fresh practice to check isolation.

```bash
cd backend
uv run python -m pytest tests/api/test_channel_replay.py tests/api/test_delivery_channels.py tests/api/test_openwa.py tests/api/test_openwa_recovery.py tests/api/test_api_flow.py tests/security/test_security.py tests/security/test_hosted_jury.py
```

The suite covers request signatures, duplicate deliveries, receipt replay after restart, language choice, simulator buttons, owner updates, delivery status and hosted-profile constraints. The Playwright tests `jury-story.spec.ts` and `visitor.spec.ts` cover the chat and language recall in a fresh practice. Use disposable local databases only.

For deployed simulator testing, use the public welcome page and start a new practice. Check the message receipt, the owner's updated job, repeated confirmation behavior, and language recall. Confirm that `/api/health` reports `simulator`. No provider webhook subscription or credentials are needed for this check.

For a separately approved Meta pilot, provision an isolated HTTPS service with a synthetic shop and a dedicated database. Keep the scheduler disabled. Register **GET and POST `/api/whatsapp/webhook`** for challenge verification and signed message events. Verify permitted reads and authorized actions with mocked traffic first. With approved recipients and cost authorization, verify one inbound message, one outbound response, a retry and its delivery status. For OpenWA, the corresponding endpoint is **POST `/api/whatsapp/openwa/webhook`**, which checks the signature and configured session. The [integration guide](INTEGRATIONS.md) and [PostgreSQL runbook](POSTGRES.md) cover deployment details.
