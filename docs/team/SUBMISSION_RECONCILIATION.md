# Submission reconciliation

Branch: `sai/submission-main`, created from `origin/main@739fb5f`.
Reference work: `sai/vobiz-helpline@fcf94cd`. No push or live call is part of this work.

## Conflict report and ordered reconciliation

No cherry-pick was needed: main already includes the requested application work
and has extended it. Replacing these files with older copies would undo newer
authentication, sharing, validation and tour behaviour. There were no Git merge
conflicts. The deployment plan has semantic conflicts with main and is adapted,
not restored verbatim.

| Order | Requested work | Result |
| --- | --- | --- |
| 1 | Kannada/Telugu strings and karigar pages | Retained main's existing four-language dictionaries, owner strings, karigar home, parchi, work record and checker. Main also retains missing-key/glossary tests and 360 px Kannada/Telugu browser coverage. |
| 2 | Intro videos and welcome links | All `web/public/intro` assets are byte-for-byte unchanged from `fcf94cd`. Main links Quick in en/hi/kn/te and Full in en/hi, and enables the guided tour. Kept its newer subtitles and demo-only welcome behaviour. Restored the `npm run e2e` alias to the fresh-build test command. |
| 3 | Seed fixes | Retained main's deterministic historical receipts and relative Today jobs, including its newer second shop and demo PINs. Strengthened the existing receipt regression test to exercise `GET /api/check/3DEF-33F7` through the actual app. No seed changes or ledger changes. |
| 4 | DEPLOY_PLAN.md | Restored a root entry point based on main's same-host Caddy/Next.js/FastAPI deployment, linked from the team plan. Did not restore Vobiz, the old Vercel split, or an unimplemented `APP_ENV=demo` setting. |

## Full story closing line

Keep “Try the demo below” and its existing Hindi equivalent. The enabled guided
tour and Skip to app buttons are below the video in the welcome screen. The line
does not say that no tour exists, so it is still accurate. No script, audio,
subtitles or video files need changing. No 3D output was substituted.

## OpenWA default

The existing switch is `WHATSAPP_PROVIDER`, default `simulator`, in
`backend/app/config.py`. The backend example environment, deployment template and
Playwright backend also select `simulator`. Added explicit comments and a
regression that supplies unused OpenWA credentials while leaving the provider
unset: simulator sends stay local, health reports simulator, and the OpenWA
webhook returns 404. OpenWA remains in the code for deliberate pilot opt-in.
An existing shell/host `.env` can override the default; set
`WHATSAPP_PROVIDER=simulator` explicitly in the submitted environment.

## Validation

Initial reconciliation results (14 December 2026, commit `3fa9369`):

| Check | Result |
| --- | --- |
| Backend, SQLite | **591 passed**, one Starlette/httpx deprecation warning, 99.67 s. Includes the public HTTP receipt check, relative seed dates and simulator-default regression. |
| Frontend unit | **30 passed** across 5 files. |
| Ruff | Passed (`.venv/bin/ruff check app tests`). |
| ESLint | Passed (`npm run lint`). |
| TypeScript | Passed (`npm run typecheck`). |
| Browser suite | **43 discovered; blocked before execution; 0 tests ran.** `npm run e2e` attempted a fresh production build, but Turbopack failed while processing `app/globals.css`: “creating new process → binding to a port → Operation not permitted (os error 1)”. The failure persisted in approved elevated runs on both Node 26.14.0 and installed Node 24.21.0. No browser pass count is claimed. |

Provider keys were blank, WhatsApp used the simulator, calls used the browser,
and the scheduler was off. No live APIs or carrier calls were used. Backend tests
used disposable databases. The browser suite is configured for its own database
and ports 8100/3100, but did not reach server startup or test execution.

The initial backend environment lacked main's locked Plivo/LiveKit dependencies;
`uv sync --frozen --cache-dir /tmp/hgh-submission-uv-cache` installed them without
changing the lockfile. An initial sandboxed backend run was interrupted; the
reported 591 results are from the completed elevated run, not that partial run.
The first browser build also could not fetch Google Fonts in the sandbox; the
approved network-enabled retries reached the separate Turbopack failure above.

To finish browser validation on a machine that can run the build, use:

```sh
cd web
WHATSAPP_PROVIDER=simulator TELEPHONY_PROVIDER=browser SCHEDULER_ENABLED=false \
  DEMO_NIGHTLY_RESET=false GEMINI_API_KEY= GEMINI_API_KEY_SECONDARY= \
  LYZR_API_KEY= SARVAM_API_KEY= npm run e2e
```

No application workaround, weakened test assertion or old build was substituted
to manufacture a passing browser result.

## Browser blocker follow-up (14 December 2026)

The first unrestricted retry reproduced the Turbopack failure. A syscall trace
of a fresh build then showed its CSS worker successfully binding
`127.0.0.1:0` (kernel-selected ephemeral port) and listening, and that build
completed. There was no need to move the demo's ports or bind a privileged port.
The machine's ephemeral range is 32768–60999, entirely above 1024. Do not run
this build in an environment that denies local sockets.

The browser runner now builds into the ignored `web/build/` directory and clears
only its Turbopack cache before building. This isolates test output from the
demo's `.next/` and earlier sandbox build state. The build and Next test server
inherit the same `HGH_WEB_BUILD_DIR` and API target. No dependencies, app logic,
production build command or demo ports were changed.

Once the build ran, Playwright exposed a second setup failure: the local
`backend/.venv/bin/uvicorn` script's shebang pointed at the checkout's previous
`/run/media/...` location. The backend command now uses `uv run python -m uvicorn`
with `uv` on PATH, avoiding that stale console-script interpreter path.

The first complete browser run executed **43 tests: 42 passed, 1 failed**. The
failure was an after-21:00 assertion that the nightly backup would always appear
in the four visible plan rows. The app correctly schedules it for the following
night, behind earlier tasks. The test now checks the real API still schedules a
future nightly backup and checks the visible plan count and unpaid-work reminder.
No application ordering was changed and no test was skipped or retried.

Final clean-build rerun (`npm run e2e`, Node 26.14.0): **43 executed, 43 passed,
0 failed, 0 skipped, 0 retries**, in 1.4 minutes. This is one full run, not a
combination of partial reruns: 37 desktop cases, 3 Pixel Chrome emulation cases
and 3 iPhone Chrome emulation cases. These are not physical-device or WebKit tests.
The fresh production build and isolated servers completed successfully.

Frontend unit tests were also rerun: **30 passed**. ESLint and TypeScript passed.
Backend application code was unchanged in this follow-up; its previous 591-test
result above was not rerun or relabelled as a new result. Provider keys remained
blank, the scheduler stayed off, and no real messages or phone calls were sent.
