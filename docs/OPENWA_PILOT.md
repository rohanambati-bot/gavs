# OpenWA WhatsApp pilot

**Separate opt-in pilot instructions.** The submitted demo defaults to the
simulator with OpenWA disabled. This guide does not establish handset delivery
on the submitted revision; no pairing or sends were run in the final check.

Har Gram Hisab supports the [self-hosted OpenWA gateway](https://github.com/rmyndharis/OpenWA) as a WhatsApp provider. OpenWA links a dedicated test account as a WhatsApp device. Use a separate test shop and a second consenting WhatsApp account as the recipient. Pairing gives the gateway access to the linked account's chats. Keep the gateway dashboard private. OpenWA uses a linked WhatsApp session, so account restrictions or WhatsApp Web changes can interrupt service.

## Start and pair

On Docker Desktop, start the version used for this pilot. The port is only available locally. The host allowlist entry lets this container reach the laptop's webhook without a public tunnel.

```bash
docker run -d --name hgh-openwa -p 127.0.0.1:2785:2785 \
  -e CSP_UPGRADE_INSECURE_REQUESTS=false \
  -e SSRF_ALLOWED_HOSTS=host.docker.internal \
  -e SIMULATE_TYPING=false -e AUTO_START_SESSIONS=true \
  -v hgh-openwa-data:/app/data ghcr.io/rmyndharis/openwa:0.36.0
```

If the container exists, use `docker start hgh-openwa`. Open [the local dashboard](http://127.0.0.1:2785). On a Mac, copy the generated dashboard key directly to the clipboard with `docker exec hgh-openwa cat /app/data/.api-key | pbcopy`. Sign in, create or select `har-gram-hisab-pilot`, start the session, and scan its QR from WhatsApp **Linked devices → Link a device**. Wait for **Ready**. [OpenWA quick start](https://docs.open-wa.org/getting-started/quick-start)

The pilot disables OpenWA's simulated typing pause so receipts go out immediately after the gateway can send. This setting is separate from send pacing controls. To apply it to an older container, recreate the container with the same named volume so the session and webhooks persist. [OpenWA text sending](https://docs.open-wa.org/guides/sending-messages#send-a-text-message)

## Connect Har Gram Hisab

Use a fresh database and `SCHEDULER_ENABLED=false`. The backend settings are `WHATSAPP_PROVIDER=openwa`, `OPENWA_URL=http://127.0.0.1:2785`, `OPENWA_API_KEY`, `OPENWA_SESSION_ID` (the session UUID), and `OPENWA_WEBHOOK_SECRET` (generate with `openssl rand -hex 32`). Keep the credentials in a private env file. For a persistent install, use an OpenWA operator key scoped to this session for the backend.

Subscribe the OpenWA session to `message.received`, `message.ack`, and `message.failed`. For a backend listening on port 8101 on the Docker Desktop host, use `http://host.docker.internal:8101/api/whatsapp/openwa/webhook` and the matching webhook secret. OpenWA signs each event. Use the dashboard's Test button to verify the connection. [OpenWA webhook guide](https://docs.open-wa.org/guides/webhooks)

## Test with a handset

1. Create a test worker with the second account's number in international format. Send `language` from that account to the linked sender and select English. Issue one test job and watch the notice on the phone and its delivery status in the owner view.
2. Copy and send the `reply ...` text shown below the action on the notice. The backend checks the sender, job and version through the existing confirmation flow. Repeat the reply and verify the ledger records only one confirmation. Try another language and issue a second test job.
3. If Sarvam is configured, try a short voice note. The gateway can relay inline audio within its webhook size limits.

OpenWA sends plain-text notices with text replies for job actions. The browser practice phone and the physical keypad carrier use their own settings. A link in a message opens on the handset only when `PUBLIC_WEB_URL` is reachable from that handset.

## Recovering a job confirmation

OpenWA job confirmation replies are stored with the received message before the webhook acknowledges success. The API normally applies the reply immediately. After a restart, the OpenWA worker resumes any pending confirmation automatically, even with the scheduler paused. It uses the worker and slip version captured on arrival. A correction or an erased worker cannot turn a delayed reply into a confirmation of another slip.

**Upgrading an existing shop.** Back up the shop and run `uv run python -m app.cli init-db` with the schema owner's database connection. Give the restricted application role SELECT, INSERT and DELETE access to the new `pending_confirmations` table and restart the webhook instances with their normal runtime credentials. Historical inbox entries continue to deduplicate. For a pre-upgrade reply whose outcome is uncertain, check the job timeline and ask the worker to confirm the current slip if it is still issued. Historical messages are not replayed on upgrade.

**Repeating the drill.** From the isolated backend directory described in the [release audit](RELEASE_AUDIT.md), run the following. The first command terminates disposable test servers on loopback. The second repeats the checks in a new local PostgreSQL container and tests restoring the database, synthetic keys and a scale photo.

```sh
env -u TEST_DATABASE_URL uv run pytest -q tests/api/test_openwa_recovery.py
bash scripts/check_postgres.sh
```

One ledger confirmation and one queued receipt establish the business outcome. For handset delivery, check the outbound receipt status and the receiving phone. A send whose gateway result is uncertain still requires reconciliation. The restart drill covers job confirmations. Settlement, payment and multi-message dispute replies have separate recovery requirements.

## Test with one WhatsApp number

Start Docker Desktop and make sure the [OpenWA session](http://127.0.0.1:2785/sessions) shows **Ready** and the [local OpenWA pilot](http://127.0.0.1:3101/login) is running. Run this from the repository:

```bash
cd backend
uv run --frozen python scripts/openwa_self_reply.py
```

The command creates one fictitious job in `openwa_pilot` and sends its notice to the linked account. Open the printed job link on your computer. On your phone, open **WhatsApp → Message yourself** and send the printed `CONFIRM TEST …` code as a new message. The command confirms that one receipt and prints the time from signed webhook arrival to the owner API showing **Confirmed**. It also prints an approximate send-to-confirmation time when WhatsApp provides a timestamp.

The listener expires after three minutes by default, or when you press **Ctrl+C**. The command removes its OpenWA webhook. Use `--timeout 300` for five minutes or `--check` to verify the local pilot login and signed webhook without creating a job or sending a notice. The self-chat test uses the receipt confirmation path. A reply from a separate worker account follows the regular WhatsApp confirmation path.

Run the pilot web app from the project's `web` directory so Turbopack can compile Tailwind CSS. The pilot uses a separate build directory and talks to its own backend on port 8101.

```bash
cd web
HGH_WEB_BUILD_DIR=build API_URL=http://127.0.0.1:8101 npm run build
HGH_WEB_BUILD_DIR=build API_URL=http://127.0.0.1:8101 npm run start -- --hostname 127.0.0.1 --port 3101
```

For the New job microphone, set `LYZR_DICTATION_ENABLED=true` and supply `LYZR_API_KEY` in the private pilot env file. If you use both loopback addresses, set `CORS_ORIGINS=http://localhost:3101,http://127.0.0.1:3101` so the browser can submit its recording from either address.
