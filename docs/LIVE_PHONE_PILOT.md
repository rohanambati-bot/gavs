# Live WhatsApp and keypad pilot

**Operator plan, not a submission success claim.** Current submission verification
uses browser calls and simulated WhatsApp. These steps can contact providers,
send messages and incur charges; they were not run in the final submission check.

Use a dedicated HTTPS staging host, a fresh database, one consenting test worker, and a test job with fictitious weights and payments. The worker uses WhatsApp on a smartphone and voice or keypad on an ordinary phone. Register the calling number against the worker in Har Gram Hisab. Use the same number for both channels if you want to verify that a language change carries across channels.

## 1. Open the provider accounts

1. In [Meta for Developers](https://developers.facebook.com/apps/), create an app with WhatsApp Business messaging. In the app's WhatsApp **API Setup**, select the Meta test sender, add and verify your smartphone as a test recipient, and send the preconfigured test message. Copy the test access token and the sender's **Phone number ID** into `META_WA_TOKEN` and `META_WA_PHONE_NUMBER_ID`. Get `META_WA_APP_SECRET` from **App settings → Basic → App secret**. Generate your own random `META_WA_VERIFY_TOKEN`. [Meta Cloud API setup](https://developers.facebook.com/documentation/business-messaging/whatsapp/get-started)
2. In [Plivo Console](https://cx.plivo.com/), get a voice-enabled number and fill `PLIVO_AUTH_ID`, `PLIVO_AUTH_TOKEN`, and `PLIVO_NUMBER`. Enter the phone number with `+` and its country code. For a domestic Indian line, start with an India-registered business and complete Plivo's KYC before renting a number. Confirm that the number supports inbound Voice API calls and bidirectional Audio Streaming. [Plivo India calling requirements](https://docs.plivo.com/docs/voice/concepts/india-calling) · [Plivo Audio Streaming](https://docs.plivo.com/docs/voice-agents/audio-streaming/concepts/audio-streaming-guide)
3. Generate a `SARVAM_API_KEY` in the Sarvam dashboard for the audio. For Lyzr, reuse the existing `LYZR_API_KEY` and four agent IDs. To find the project’s configured IDs on your laptop, run `uv run python -m app.cli lyzr-ids` from `backend`. [Sarvam API setup](https://docs.sarvam.ai/api-reference/introduction) · [Lyzr Studio](https://studio.lyzr.ai/)

## 2. Configure the server

Use the reverse proxy and systemd services in [deploy](../deploy/README.md) on a dedicated Ubuntu staging server. Deploy a revision containing the live routes. Keep the browser practice installation in its own environment. Use [the staging env template](../deploy/staging.env.example) as the basis for `/etc/hgh/backend.env`. Give the file mode `0600` and put the keys directly into that file or your host's secret manager.

- Set `APP_ENV=prod`, `DEMO_MODE=false`, `SESSION_COOKIE_SECURE=true`, and `SCHEDULER_ENABLED=false`.
- Set `PUBLIC_WEB_URL`, `PUBLIC_API_URL` and `CORS_ORIGINS` to the same HTTPS origin when using the supplied Caddy config. It forwards both `/api/` requests and secure WebSockets to the app.
- Generate a separate secret for each of `SECRET_KEY`, `PIN_PEPPER` and `META_WA_VERIFY_TOKEN` with `openssl rand -hex 32`. Preserve the PIN pepper across restarts so PINs keep working.
- Fill `DATABASE_URL` with a fresh PostgreSQL database using `postgresql+psycopg://`. Run `uv run python -m app.cli init-db` as the migration role. Give the runtime role the necessary grants and keep event update, delete and truncate privileges off that role. See [database permissions](INTEGRATIONS.md#database).
- Fill the provider settings from step 1. Set `WHATSAPP_PROVIDER=meta`, `TELEPHONY_PROVIDER=plivo` and `CALL_BRAIN=lyzr` when their credentials are ready. Keep the scheduler off for the whole pilot.

For the supplied systemd service, create the test shop using the deployed environment. The command prompts for a 16–64 character password without it entering shell history.

```bash
sudo systemd-run --wait --collect --pty \
  --property=User=hgh \
  --property=WorkingDirectory=/opt/hgh/app/backend \
  --property=EnvironmentFile=/etc/hgh/backend.env \
  /opt/hgh/app/backend/.venv/bin/python -m app.cli create-shop phone_pilot "Phone Pilot"
sudo systemctl restart hgh-backend
curl -fsS https://YOUR-STAGING-HOST/api/health
```

Expect `demo: false`, `whatsapp: "meta"`, `telephony: "plivo"`, `speech: true` and `lyzr: true`. These are configuration checks. Provider acceptance and delivery are checked below.

## 3. Register the callbacks

1. In Meta's WhatsApp configuration, set the callback to `https://YOUR-STAGING-HOST/api/whatsapp/webhook`. Use the same value as `META_WA_VERIFY_TOKEN`, subscribe to the `messages` field, and confirm the app is subscribed to events for the WhatsApp Business Account that owns the test sender. [Meta webhook setup](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/overview/)
2. In Plivo **Voice → Applications**, create an application with **Answer URL** `https://YOUR-STAGING-HOST/api/telephony/plivo/inbound` and method **POST**. Under **Numbers**, select the number, choose **XML Application**, attach the new application, and save. Use the exact public HTTPS URL without a trailing slash or query string. [Plivo inbound call setup](https://docs.plivo.com/docs/voice/use-cases/receive-incoming-calls)

## 4. Test on the phones

1. Sign in as `phone_pilot`. In **Karigars**, add the test worker with the real test number in international format and record their consent. Open the worker's profile and generate a one-time setup code in the Café card.
2. From the real WhatsApp app, send `language` to the Meta test sender to open the 24-hour messaging window. Select English. Issue a test job on the owner screen. Time how long it takes for the message to arrive. Compare the job number, weight and due date. Check that the owner's status reflects Meta's delivery receipt. An accepted send means Meta took the request. A read receipt depends on the handset settings.
3. Tap the WhatsApp confirmation button on the first job. Verify the owner screen records the confirmation once. Issue a second job and keep it awaiting confirmation for the keypad test.
4. Call the Plivo number from the physical keypad handset. If this number has no saved language, choose **1** English, **2** Hindi, **3** Telugu or **4** Kannada. Confirm the identity with **1** when prompted. Enter the six-digit setup code followed by `#`, then choose and repeat a four-digit PIN followed by `#` each time. Hang up and verify that a wrong PIN exposes no job or balance details. Call again and enter the correct PIN.
5. With mobile data off, use **1** to hear jobs, **2** for dues, **4** to confirm the second job, and **3** to mark an eligible job ready. When prompted, enter the job number followed by `#`, listen to the details, then follow the confirmation prompt. Have the owner verify each change on the same job record.
6. Log a fictitious return and propose a settlement. Use **5** to hear the terms and confirm. Record a fictitious payment in the ledger and use **7** to hear the latest payment and confirm or dispute it. Check the owner view after each. Use **6** to request a human callback and verify it appears in the owner desk.
7. Press **8** on a verified call to change language. Check that the spoken menus update and that the next WhatsApp notice uses the saved language for the same worker. Repeat language, prompts and digits in English, Hindi, Kannada and Telugu. Press **9** and ask for the due date or weight. Check that the assistant replies in the chosen language and gives the same figures as the ledger. For the owner-initiated route, use **Call now** on the test job and verify that the handset rings and the call asks for the PIN before disclosing details.
8. Separately, after the messaging window closes, test a business-initiated notice with an approved template using `META_WA_TEMPLATE_NAME` and `META_WA_TEMPLATE_CODES`. The app sends one body parameter containing the notice. Confirm the recipient's exact approved locale and check the provider's delivery status. Start with one approved locale.

Record the channel, language, job number, expected result, observed result and time for each test. If WhatsApp reports accepted without delivering, inspect Meta's `messages` events before retrying. If a call rings but has no prompts, check the Answer URL response, WebSocket connection and Sarvam account usage. If anything differs from the job record, stop the pilot and preserve the test event and provider IDs for diagnosis.

For ongoing use, register a business-owned WhatsApp sender and replace the temporary dashboard token with a system-user token that has access to that sender and the necessary WhatsApp permissions. Recheck callbacks and approved templates after the sender switch. [Meta access tokens](https://developers.facebook.com/documentation/business-messaging/whatsapp/access-tokens#system-user-access-tokens)
