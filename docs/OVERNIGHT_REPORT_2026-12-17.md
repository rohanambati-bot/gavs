# Overnight report: 17 Dec 2026

Written at 07:45 IST, after the 06:00 cutoff. I didn't check the clock between 03:33 and 07:42, so the M3 release and its checks ran after 06:00. I stopped as soon as I noticed: PR #29 is **open, not merged**, and M4 was **not started**.

## Summary

| Milestone | State | Commit | Rollback tag |
|---|---|---|---|
| M1 Call fixes | Done earlier, released as PR #26 | 61884d4 | `pre-call-intents-2-2026-12-17` |
| M2 Guided tour with the real call | Done earlier, released as PR #27 | 40b3e4a | `pre-tour-real-call-2026-12-17` (61884d4) |
| M3 Speed, part 1 | **Live**, PR #28 | c3aa3f2 | `pre-speed-2026-12-17` (40b3e4a) |
| M3 Speed, part 2 | **PR #29 open, not merged** (past cutoff) | branch `feat/speed-2` | n/a |
| M4 Owner/karigar view switch | Not started | n/a | n/a |

## Before the run (Sai approved)
- Saved a copy of the call counter to `scratchpad/counter-snapshot-2026-12-17b.json`. Then deleted only today's entry for Sai's number (`callback_5e4fe8b154f2`), in one transaction. The 16 Dec entry is kept. Sai's number can take one live call today.
- Rollback: `scratchpad/counter-rollback-2026-12-17b.sql` (put the snapshot value back).

## M1: call fixes (PR #26, 61884d4)
Everything in M1 shipped in #26: purity, wastage and making-details reads; purity never mapped to fine gold; several questions in one turn; varied re-prompts (no identical line more than twice in a row); "Phone call (live)" / "Browser practice" labels; the 01:52 Kannada replay test; CALL_TEMPLATES.md.
Live Lyzr evaluation, run on the #26 branch before release: kn 11/11, te 11/11, hi 10/10, en 11/11, p95 ≤ 2.2 s. #26 itself passed the hosted tour 3/3 (run 49900726319).

## M2: guided tour with the real call (PR #27, 40b3e4a)
- Step 4 spotlights "Let our AI call you". Then the job page shows the large PIN, the menu hint and live captions for each change. After hangup, "Approve as owner" completes the step only when the server confirms.
- If the line can't be used, the tour gives the reason in plain words, with "Try again" (only where a retry can work) and "Skip this step". The simulator is no longer in the tour.
- The phone box shows how many live calls are left today. Tour text is in 4 languages; no sideways scroll at 360 px.
- Tests: backend 791, unit 74, browser 73. Hosted tour 3/3 (run 49908812974); it fakes Vobiz in the browser, so no call was placed.

## M3 part 1: speed (PR #28, c3aa3f2, live)
- **Pool of ready workspaces**: 3 English plus 1 each for Hindi, Kannada and Telugu, refilled in the background. Each one is still a separate fresh shop for one visitor; entries older than 2 h are dropped, never reused.
- **Welcome-page reservation**: `POST /api/demo/jury/reserve` sets a workspace aside without changing the session. The click redeems it, once only (signed, 20 min).
- **Dashboard data in the entry response** (`me` + `today`), so the dashboard renders with no further request.
- GZip on JSON over 1 KB (event streams and audio excluded). Route prefetch of `/`. Preconnect to the API origin. SWR cache kept in sessionStorage per tab (restored after hydration, then refetched; cleared on demo entry and logout).
- DB indexes checked: every per-shop lookup is covered by a unique key that starts with `shop_id`. No migration.
- New production browser check: `web/playwright.prod.config.ts` with `web/tests/prod/prod-check.spec.ts`. It never dials; the call step is skipped.
- Tests: backend 794 (3 skipped), unit 74, browser 74 (new: the click redeems the reservation and the dashboard renders while its own reads are held back).
- Post-deploy: Render and Vercel serve c3aa3f2, `/api/ready` returns 200, hosted tour 3/3 (run 49955092095).

### My browser check (production, fresh session; ms)
In both columns the click came right after the page could respond. A visitor who reads for a few seconds gets a finished reservation, which part 2 makes faster still.

| Viewport | Measure | Before (40b3e4a) | After (c3aa3f2) |
|---|---|---|---|
| 390 | welcome ready, cold | 472 | 1659 |
| 390 | demo shop → dashboard, cold | 4889 | 5901 (reservation not finished yet) |
| 390 | demo shop → dashboard, warm | 5390 | **2365** |
| 390 | start tour → first step, cold | 5387 | **3377** |
| 390 | start tour → first step, warm | 5389 | **3375** |
| 390 | dispute → owner page, no reload | 3246 | 2734 |
| 1440 | welcome ready, cold | 532 | 444 |
| 1440 | demo shop → dashboard, cold | 5403 | **2873** |
| 1440 | demo shop → dashboard, warm | 5889 | **2361** |
| 1440 | start tour → first step, cold | 4887 | **3873** |
| 1440 | start tour → first step, warm | 5397 | **2857** |
| 1440 | dispute → owner page, no reload | 3240 | 2732 |

- Full tour after the release (call step skipped): 29.2 s desktop, 34.5 s mobile. Most of it is my own typing and clicking in step 5.
- Job page load: 2.1 s desktop, 1.2 s mobile.
- Fast 3G throttling (`CHECK_3G=1`) is built into the check, but I did not run it.
- Raw API timings after the release: reserve 0.73 s; enter with a reservation 1.72 s (part 2 reduces this).
- Screenshots: `/tmp/claude-1000/s/037682233667/scratchpad/check-before/`, `…/check-after/`, `…/check-after-tour/`.

### Failures I didn't roll back for
- **Dispute → owner page: 2.7 s vs the 2 s target.** It was 3.2 s before the release, so this isn't a regression. The owner's job refresh arrives about 2.3 s after Send: the karigar's write, then the live event, then a re-read through Vercel. Next step: put the changed job in the live event so the owner page needs no re-read.
- **Intermittent "Can't reach the server" on production.** It hit 3 of 5 mobile tour runs before the release and 1 of 4 runs after. The browser reports `ERR_HTTP2_PING_FAILED`: the HTTP/2 connection to Vercel dies and every request on it fails. The hosted CI tour never shows it, so it may be my network, but judges on mobile data could see it. Part 2 adds one automatic retry of safe requests (reads, and writes with an Idempotency-Key).
- Target "under 1.5 s warm" is **not met** (2.4–3.4 s after part 1).

## M3 part 2 (PR #29, open, not merged)
- The reservation now carries the first screen, so the click only redeems (no data built at click time).
- Preloads the guide's code on the welcome page.
- Retries reads and idempotent writes once after a dropped connection (unit-tested; a write without an Idempotency-Key is never repeated).
- Suites on the branch: backend 794, unit 76, browser 74.
- To release: tag `pre-speed-2-2026-12-17`, squash-merge #29, deploy both, hosted tour 3/3, `npx playwright test -c playwright.prod.config.ts`.

## M4: not started
Nothing was written for the owner/karigar view switch.

## Rollback commands
Commits:
- Before #28 (M3 part 1): `40b3e4acdd58cbed7bdbcf367d3986f7d785bf2a`
- Before #27 (M2): `61884d45f568578035183e03644042fd25af178e`

For the chosen commit:
```
render deploys create srv-dcgc7pon74is73eaa0c0 --commit <SHA> --confirm
D=$(mktemp -d); git archive <SHA> | tar -x -C $D
printf '.env*\n**/.env*\nCLAUDE.md\nbackend/\nvideo/\n' > $D/.vercelignore
cd $D && vercel deploy --prod --yes --project har-gram-hisab --meta commit=<SHA> --meta branch=main
```
Then check `/api/ready` and run the hosted tour.

## For Sai
1. **Test call (M2):** open https://har-gram-hisab.vercel.app/welcome, then "Start guided experience". At step 4, enter your number. Your counter is clear for one call today.
2. Decide whether to merge PR #29 (speed part 2), and whether M4 should start.
3. Still open: `DRY_RUN_TOKEN` is not set on Render (the production dry-run returns 404). `docs/CALL_TEMPLATES.md` awaits your Telugu review and your friend's Kannada review.
4. One unrelated folder was committed by mistake on the #28 branch, then removed: `backend/supabase/.temp` (the Supabase CLI's link cache, holding project name and ref only, no keys). The squash-merge kept it out of main, and it is now in `.gitignore`.
