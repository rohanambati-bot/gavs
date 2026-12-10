# Your first run on a Mac

Start here with simulated people and gold. Use two Terminal windows. The first runs the Python API and talks to the database. The second serves the website. Leave both windows open while you use the app.

## 1. Check the tools

On Rohan's existing Mac, run this in each new terminal window. The PATH line selects the installed Node 24 and uv.

```sh
export PATH="$HOME/.local/share/node/node-v24.22.3-darwin-arm64/bin:$HOME/.local/bin:$PATH"
cd /Users/rohanambati/Projects/gavs
pwd
git status --short --branch
node --version
npm --version
uv --version
```

On a new Mac with Homebrew, install the tools with the following commands. Install Google Chrome for the browser tests. Clone only when you do not already have a checkout.

```sh
brew install git uv node@24
export PATH="$(brew --prefix node@24)/bin:$PATH"
mkdir -p ~/Projects
cd ~/Projects
git clone https://github.com/rohanambati-bot/gavs.git
cd gavs
```

## 2. Start the API in window one

These commands use a separate practice database, turn off real delivery and prevent paid AI calls. An existing backend/.env can contain live credentials. The overrides below apply only in this terminal. Keep this window for practice work only.

```sh
cd ~/Projects/gavs/backend
uv sync --frozen
export APP_ENV=dev DEMO_MODE=true DEMO_NIGHTLY_RESET=false SCHEDULER_ENABLED=false
export DATABASE_URL="sqlite:///$PWD/data/practice.db" DATABASE_ADMIN_URL=""
export STORAGE_DIR="$PWD/data/practice-uploads" BACKUP_DIR="$PWD/data/practice-backups"
export WHATSAPP_PROVIDER=simulator TELEPHONY_PROVIDER=browser
export LYZR_API_KEY="" GEMINI_API_KEY="" GEMINI_API_KEY_SECONDARY="" SARVAM_API_KEY=""
export PUBLIC_WEB_URL=http://localhost:3000 PUBLIC_API_URL=http://127.0.0.1:8000
export SESSION_COOKIE_SECURE=false CORS_ORIGINS=http://localhost:3000
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

Wait for “Application startup complete”. On its first launch the empty practice database receives sample jobs. You can start the same database again later. Creating or replacing an .env file is unnecessary.

## 3. Start the website in window two

```sh
export PATH="$HOME/.local/share/node/node-v24.22.3-darwin-arm64/bin:$HOME/.local/bin:$PATH"
cd ~/Projects/gavs/web
npm ci
API_URL=http://127.0.0.1:8000 npm run dev -- --hostname 127.0.0.1
```

In a third terminal run the following. The health response should say `ok: true`, `demo: true`, `whatsapp: simulator` and `telephony: browser`.

```sh
curl -fsS http://127.0.0.1:8000/api/health
open http://localhost:3000/login
```

Sign in with practice shop **shop_sharma** and passcode **2026**. Open a job, note its issued weight, then open its parchi and compare its receipt code against the checker. Issue a second practice job, confirm it from the karigar view and log a return. Compare the displayed fine gold, loss and balance to a hand calculation. For a demo phone call use PIN **2468**. The practice run uses the scripted fallback.

## 4. Stop, restart and troubleshoot

Press **Control+C** once in each server window. To restart, run the last server command in each window again. If you closed window one, repeat its environment exports too. A port error means another process already listens there. Identify it before stopping anything.

```sh
lsof -nP -iTCP:8000 -sTCP:LISTEN
lsof -nP -iTCP:3000 -sTCP:LISTEN
```

If login fails, check the health response through the website too (`curl -fsS http://localhost:3000/api/health`). If the API works directly but this command fails, check the web terminal's API_URL. If the response says demo is false, return to the practice settings before using sample credentials.

## 5. Run the automated checks

Use an ordinary development terminal and stop the web dev server before building. TEST_DATABASE_URL selects a database which the test suite can wipe. The command below clears that override and uses temporary SQLite databases.

```sh
cd ~/Projects/gavs/backend
uv run ruff check app tests
env -u TEST_DATABASE_URL uv run pytest -q
cd ../web
npm test
npm run lint
npm run typecheck
npm run test:e2e
```

Playwright builds the web project, starts its own services on ports 3100 and 8100, uses installed Chrome, and recreates backend/data/e2e.db. Reserve that filename for tests. From window one, after stopping the practice API, these read and export the practice ledger. Check the number of verified entries as well as the ok flag.

```sh
uv run python -m app.cli verify shop_sharma
uv run python -m app.cli backup shop_sharma
```

The export covers ledger events. A recovery copy must also cover the database, uploads and secrets. See [Production review](PRODUCTION_REVIEW.md) before configuring a real installation.

## What the commands mean

| Command | Why you use it |
|---|---|
| pwd, cd, ls | Show your current folder, change folders and list files. |
| export | Set a value for programs started from this terminal window. |
| git status | See your current branch and local changes. |
| uv sync --frozen | Install the backend packages recorded in uv.lock. |
| uv run | Run a command inside the project's Python environment. |
| npm ci | Install the web packages recorded in package-lock.json. |
| curl -fsS | Request a URL, show its response and report HTTP errors. |
| Control+C | Stop the foreground server in the current terminal. |

Optional dependency checks run from the appropriate project folder:

```sh
cd ~/Projects/gavs/backend
uv audit --no-dev --frozen
cd ../web
npm audit --omit=dev
```

## Check the PostgreSQL version of the ledger

With Docker Desktop running, the following exercise creates a new local database, runs the API workflow and simultaneous retry tests, takes a database dump and restores it into another database. It starts the application in production mode under a restricted database login and verifies the restored ledgers. It removes its disposable container on exit. The postgres:16-alpine image is downloaded if absent.

```sh
cd ~/Projects/gavs
docker info
bash backend/scripts/check_postgres.sh
```

The final line gives the number of restored events. This exercise uses generated records and keys. A real recovery rehearsal also needs the original signing key, PIN pepper, upload files and any separately stored budget counters.

## Try the microphone with Lyzr credits

For the practice database above, stop the API with Control+C in window one. Keep that terminal's practice database and simulator exports. If your Lyzr key is already saved in backend/.env, run these commands in the same window. They enable billed Lyzr requests and set the daily dictation limit.

```sh
cd ~/Projects/gavs/backend
unset LYZR_API_KEY
export LYZR_DICTATION_ENABLED=true LYZR_DICTATION_DAILY_CAP=25
uv run python -m app.cli lyzr-check
uv run uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

Sign in, select English, then open **New job**. Press the microphone, say “Give Ramesh 62.4 grams of 22 karat gold” and press stop. Use **Listen to these words** or edit the transcript. Press **Fill the form** and compare the draft with your scale before issuing it. Repeat in Kannada, Hindi or Telugu by changing the language before recording.

## Try individual staff logins

Run these commands from the backend terminal with the practice database settings from step 2. The add command prompts twice for a password of at least 16 characters. Choose a unique password for each person and share it privately. Leave the username blank on the login form when you sign in as the shop owner.

```sh
cd ~/Projects/gavs/backend
uv run python -m app.cli staff-add shop_sharma anu "Anu"
uv run python -m app.cli staff-add shop_sharma ravi "Ravi"
uv run python -m app.cli staff-list shop_sharma
```

Sign in as Anu and issue a practice job. Sign in as Ravi and change its due date. The job history displays each staff member on their entries. Revoke Ravi and refresh the page in his original session. The next request requires a new sign-in. Account management requires access to the backend terminal. An existing production database needs `init-db` run with the migration role before the new API starts.

```sh
uv run python -m app.cli staff-revoke shop_sharma ravi
```
