# Vobiz go-live

The browser phone and WhatsApp simulator remain available. The single live-carrier switch is `VOBIZ_LIVE_ENABLED`. An unset or false switch hides the phone-line card and disables its endpoints. When switched on, live calls are limited to isolated practice workspaces. The application does not dial from ordinary job pages or from the scheduler.

## Before enabling

1. Wait for approval to merge and deploy. Live testing requires a separate “go”.
2. In the Vobiz dashboard, confirm that the assigned number can receive and originate calls, the account has INR balance, and the application can receive POST callbacks for Answer and Hangup. Vobiz documents automatic callback signing. Verify both callback types on the approved handset check. A trial number does not support inbound calls. [Vobiz FAQ](https://www.vobiz.ai/faqs/)
3. Keep the Render service pointed at the existing jury database and keep the existing HTTPS origins and secure cookie settings. Validate the new application with the carrier disabled before enabling it.

## Render environment

Set secret values in Render's environment settings. Use the existing public API origin in the callback URLs.

| Variable | Value or purpose |
|---|---|
| `APP_ENV` | `jury` |
| `DEMO_MODE` | `true` |
| `WHATSAPP_PROVIDER` | `simulator` |
| `TELEPHONY_PROVIDER` | `browser`. This keeps ordinary calls and the simulation on their existing provider. |
| `SCHEDULER_ENABLED`, `DEMO_NIGHTLY_RESET` | `false` |
| `VOBIZ_LIVE_ENABLED` | Leave `false` until the carrier test is approved. Set `true` to enable it. |
| `VOBIZ_AUTH_ID`, `VOBIZ_AUTH_TOKEN` | Vobiz account credentials with voice and balance access |
| `VOBIZ_NUMBER` | Assigned number in E.164 format |
| `VOBIZ_WEBHOOK_TOKEN` | Random URL-safe secret, 32–128 letters, digits, underscores or hyphens |
| `PUBLIC_API_URL` | `https://har-gram-hisab-api.onrender.com` |
| `PUBLIC_WEB_URL`, `CORS_ORIGINS`, `PIN_PEPPER`, `SECRET_KEY` | Keep the existing production jury values |
| `VOBIZ_SARVAM_API_KEY` | Speech for the carrier stream only. Keep the regular public demo speech key unset. |
| `CALL_BRAIN` | `lyzr` for Lyzr → Gemini → script |
| `VOBIZ_LYZR_API_KEY`, `VOBIZ_LYZR_AGENT_CALL` | Optional carrier-only Lyzr credentials and call agent |
| `VOBIZ_GEMINI_API_KEY` | Optional carrier-only Gemini fallback |
| `CALL_MAX_SECONDS` | `180` by default for the carrier. A lower value is allowed. |
| `VOBIZ_CALLS_PER_NUMBER_PER_DAY` | `3` |
| `VOBIZ_CALLS_PER_DAY` | `15` |
| `VOBIZ_MIN_BALANCE_RUPEES` | `10`. Can be raised. An unreadable INR balance closes admission. |
| `VOBIZ_INBOUND_ALLOWLIST` | Comma-separated numbers approved for inbound test calls |
| `VOBIZ_DIAL_ALLOWLIST` | Comma-separated numbers approved for test callbacks |

Keep normal jury credentials for speech and AI unset. Carrier AI and speech use separate environment settings. For **test mode**, set both allowlists to the approved handset numbers, with country codes. Setting just one restricts only that direction. For **public mode**, clear both lists after approval. Codes and caps still apply. To disable live service, set `VOBIZ_LIVE_ENABLED=false` and detach the Voice XML application from the DID if you also want the provider to stop routing calls there.

## Voice XML application

In Vobiz, create or edit the Voice XML application attached to the number. Set both methods to **POST** and associate the application with that number.

- **Answer URL** `https://har-gram-hisab-api.onrender.com/api/telephony/vobiz/answer?k=<VOBIZ_WEBHOOK_TOKEN>`
- **Hangup URL** `https://har-gram-hisab-api.onrender.com/api/telephony/vobiz/hangup?k=<VOBIZ_WEBHOOK_TOKEN>`

Replace the placeholder directly in the console. The application requires V3 and its nonce to authenticate origin, plus V1 (`X-Vobiz-Signature`) to authenticate form fields such as caller ID. The query token is a separate application check. [Vobiz signature validation](https://www.vobiz.ai/docs/concepts/validating-callbacks) Callback calls provide their signed-route URLs automatically. The carrier receives a short-lived, single-use stream URL in the Answer XML. No websocket URL needs to be pasted into the console. [Vobiz Stream XML](https://www.vobiz.ai/docs/xml/stream) · [Vobiz callback lifecycle](https://staging.vobiz.ai/resources/guides/outbound-ai-calling-campaign/)

## First approved handset check

1. Open a fresh practice workspace from the public site, then open **Try the phone line** on its dashboard. A successful health and balance check reveals the number.
2. Enter the approved handset's number and generate a four-digit code. Call from that handset and enter the code followed by `#`. Wait for the separate PIN flow. Try a confirmed action and observe the dashboard update.
3. End the call. Use **Call me back** with the same handset number and verify language recall and the PIN flow. A network timeout on dialing consumes the callback reservation because the provider may already have accepted it.
4. Check provider call records against the configured limits. A carrier connection can incur charges, including when a remote caller reaches the provider but is rejected by the app. Application limits are admission controls and do not replace carrier-level budget settings. [Vobiz balance API](https://www.vobiz.ai/docs/account/balance)

## Optional judging-window readiness monitor

Create GitHub repository Actions variables `VOBIZ_JUDGING_START` and `VOBIZ_JUDGING_END` with explicit timezone offsets such as `2026-12-27T10:00:00+05:30`. Set `VOBIZ_JUDGING_HEALTH_ENABLED=true` only for an approved period of real judging. The default is off. The schedule checks the existing readiness endpoint every ten minutes inside the window, without calls, messages, or inference. GitHub schedules may be delayed. Leave the variable off if recurring checks are incompatible with your hosting terms.

A four-hour judging window can keep one free Render service active for about four instance-hours plus its idle tail. Render documents 750 free instance-hours per workspace per calendar month, shared across its free web services. Confirm the actual remaining allowance in Render before enabling. [Render free service limits](https://render.com/docs/free)
