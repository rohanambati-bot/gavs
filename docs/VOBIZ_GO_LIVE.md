# Outbound Vobiz demo

On the practice dashboard, **Let our AI call you** calls one consenting Indian mobile number. The call starts in the selected language and asks for the PIN shown in that workspace. During the call, the dashboard shows the conversation and job updates. A deadline request stays pending until the owner approves it. The guided tour uses the browser phone simulator.

## Configure Render

Keep the existing database, HTTPS origins, and production secrets. Enter carrier credentials in Render's environment settings.

| Variable | Value or purpose |
|---|---|
| `APP_ENV` | `jury` |
| `DEMO_MODE` | `true` |
| `WHATSAPP_PROVIDER` | `simulator` |
| `TELEPHONY_PROVIDER` | `browser` |
| `SCHEDULER_ENABLED`, `DEMO_NIGHTLY_RESET` | `false` |
| `VOBIZ_AUTH_ID`, `VOBIZ_AUTH_TOKEN` | Account credentials with outbound voice and INR balance access |
| `VOBIZ_NUMBER` | Assigned outbound caller ID in E.164 format |
| `VOBIZ_WEBHOOK_TOKEN` | Random URL-safe secret of 32–128 characters |
| `VOBIZ_SARVAM_API_KEY` | Carrier-only speech recognition and synthesis |
| `PUBLIC_API_URL` | `https://har-gram-hisab-api.onrender.com` |
| `PUBLIC_WEB_URL`, `CORS_ORIGINS`, `PIN_PEPPER`, `SECRET_KEY` | Retain the existing production values |
| `VOBIZ_TEST_ALLOWLIST` | Optional comma-separated handsets for a test period. Unset = public dialing (caps still apply). Replaced `VOBIZ_DIAL_ALLOWLIST`, which is now ignored. |
| `VOBIZ_CALLS_PER_NUMBER_PER_DAY` | `1` |
| `VOBIZ_CALLS_PER_DAY` | `15`, or lower |
| `VOBIZ_MIN_BALANCE_RUPEES` | `10`, or higher. An unreadable INR balance blocks dialing. |
| `CALL_MAX_SECONDS` | `180`, or lower |
| `VOBIZ_LIVE_ENABLED` | Keep `false` through deployment. Switch to `true` only after separate approval. Set `false` to restore browser-only access. |

Keep the standard public speech and model API keys unset. The carrier demo uses a deterministic conversation for job status, deadline proposals and labour feedback, and carrier-only speech. English captions are generated from the scripted lines and recognized responses.

## Callbacks and first approved test

1. Check that the Vobiz account can place an outbound call and read the INR balance. Each outbound REST request sets an Answer URL at `/api/telephony/vobiz/answer` and a Hangup URL at `/api/telephony/vobiz/hangup` on the public API origin. The app attaches the webhook token, call ID and binding signature to both URLs. The trial caller ID needs no inbound Voice XML application. [Vobiz outbound call API](https://www.vobiz.ai/docs/call/make-call)
2. Check that the carrier supplies both V3 and form signatures to callbacks. The server verifies both signatures and the per-call token before returning the short-lived media stream URL. [Vobiz callback validation](https://www.vobiz.ai/docs/concepts/validating-callbacks)
3. With the switch off, confirm that a fresh practice workspace offers the browser phone simulator. After separate call approval, set the allowlist and switch on. Place one approved test call, answer, and enter the workspace PIN followed by `#`. Ask for two more days and confirm the readback. Verify that the original date stays in effect until the owner acts, and check the live panel and call summary.
4. Compare the test with the Vobiz account's call and balance records. Failed and ambiguous requests consume the daily reservation so a retry cannot dial the same number again. Check provider-level charging before authorizing public calls. [Vobiz balance API](https://www.vobiz.ai/docs/account/balance)

## Optional judging-window readiness monitor

Create GitHub repository Actions variables `VOBIZ_JUDGING_START` and `VOBIZ_JUDGING_END` with explicit timezone offsets such as `2026-12-27T10:00:00+05:30`. Set `VOBIZ_JUDGING_HEALTH_ENABLED=true` only for an approved period of real judging. The default is off. The schedule checks the existing readiness endpoint every ten minutes inside the window, without calls, messages, or inference. GitHub schedules may be delayed. Leave the variable off if recurring checks are incompatible with your hosting terms.

A four-hour judging window can keep one free Render service active for about four instance-hours plus its idle tail. Render documents 750 free instance-hours per workspace per calendar month, shared across its free web services. Confirm the actual remaining allowance in Render before enabling. [Render free service limits](https://render.com/docs/free)
