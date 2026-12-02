# Translations that need a native check

Machine-made (by Claude), not yet read by a native speaker. Do not show them to real karigars before they have been checked.

| Language | Where | What to check |
|---|---|---|
| Hindi (hi) | `web/lib/i18n-help.ts` (welcome, tour) | The older Hindi in `web/lib/i18n.tsx` was already on the review list. |
| Kannada (kn) | `web/lib/i18n-kn.ts`, `web/lib/i18n-help.ts`, `web/lib/format.ts` (months, days, due labels, item names), `components/parchi/slip.tsx`, `components/owner/timeline.tsx`, `app/(owner)/jobs/jobs-list.tsx` | Trade words: parchi, bahi, wastage, karigar. Dates and the "tomorrow / in N days" wording. |
| Telugu (te) | the same files as Kannada | The same. |
| Intro video lines | `docs/INTRO_SCRIPT.md` | All four languages, before they are voiced. |

Not translated yet (these screens fall back to English for Kannada and Telugu, and are still Hindi/English only):
- The karigar's own pages: `app/p/[token]/parchi.tsx`, `app/k/[token]/home.tsx`, `app/r/[token]/record.tsx`, `app/check/check.tsx`.
- Short inline strings inside `new-job.tsx`, `job.tsx`, `today.tsx`, `karigars.tsx`, `job-panels.tsx` and the whole `/demo` screen.
