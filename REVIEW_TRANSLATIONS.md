# Translations that need a native check

Machine-made (by Claude), not yet read by a native speaker. Do not show them to real karigars before they have been checked.

| Language | Where | What to check |
|---|---|---|
| Hindi (hi) | `web/lib/i18n-help.ts` (welcome, tour) | The older Hindi in `web/lib/i18n.tsx` was already on the review list. |
| Kannada (kn) | `web/lib/i18n-kn.ts`, `web/lib/i18n-help.ts`, `web/lib/format.ts` (months, days, due labels, item names), `components/parchi/slip.tsx`, `components/owner/timeline.tsx`, `app/(owner)/jobs/jobs-list.tsx` | Trade words: parchi, bahi, wastage, karigar. Dates and the "tomorrow / in N days" wording. |
| Telugu (te) | the same files as Kannada | The same. |
| Intro video lines (Quick 6 lines, Full 10 beats, each in kn, hi, te) | `docs/INTRO_SCRIPT.md` | Spoken register, not formal. The karigar is ಕಾರಿಗರ್ / కారీగర్ (the app's word) with "gold worker" (ಚಿನ್ನದ ಕೆಲಸಗಾರ / బంగారు పనివారు) on first mention: confirm both read naturally. The numbers are read out in words ("aravattereḍu point nālku"); check they sound natural. Hindi: "सुनार", "कारीगर". Words for tamper-evident (ಸರಪಳಿಯ ದಾಖಲೆ, जुड़ी कड़ी, గొలుసు రికార్డు) are the least sure. |

Not translated yet (these screens fall back to English for Kannada and Telugu, and are still Hindi/English only):
- The karigar's own pages: `app/p/[token]/parchi.tsx`, `app/k/[token]/home.tsx`, `app/r/[token]/record.tsx`, `app/check/check.tsx`.
- Short inline strings inside `new-job.tsx`, `job.tsx`, `today.tsx`, `karigars.tsx`, `job-panels.tsx` and the whole `/demo` screen.


## Quick intro v4 (keypad-phone-first), Kannada and Telugu: native check needed
See docs/INTRO_SCRIPT.md, Kannada and Telugu Quick sections. Uses ಕಾರಿಗರ್ / కారీగర్ with the gold-worker gloss on first mention (ಚಿನ್ನದ ಕೆಲಸಗಾರ / బంగారు పనివారు); never ಅಕ್ಕಸಾಲಿಗ / కంసాలి. Least sure: ಗಡುವು / గడువులు (due dates), ನಂಬಿಕೆಯ ಮೇಲೆ / నమ్మకం మీద (on trust), ಯಾವ ಫೋನ್‌ನಲ್ಲೂ / ఏ ఫోన్‌లోనైనా (on any phone), and the plain tamper wording.
Quick v4 edits: beat 1 adds 'nothing is written down' (ಎಲ್ಲಿಯೂ ಏನೂ ಬರೆದಿಡುವುದಿಲ್ಲ / ఎక్కడా ఏమీ రాయరు); beat 3 says they can call in too (ಅವರೇ ಕರೆ ಮಾಡಬಹುದು / వారే ఫోన్ చేయవచ్చు). Please check both.
