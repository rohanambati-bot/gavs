# Translations that need a native check

Machine-made (by Claude), not yet read by a native speaker. Do not show them to real karigars before they have been checked.

| Language | Where | What to check |
|---|---|---|
| Hindi (hi) | `web/lib/i18n-help.ts` (welcome, tour) | The older Hindi in `web/lib/i18n.tsx` was already on the review list. |
| Kannada (kn) | `web/lib/i18n-kn.ts`, `web/lib/i18n-help.ts`, `web/lib/format.ts` (months, days, due labels, item names), `components/parchi/slip.tsx`, `components/owner/timeline.tsx`, `app/(owner)/jobs/jobs-list.tsx` | Trade words: parchi, bahi, wastage, karigar. Dates and the "tomorrow / in N days" wording. |
| Telugu (te) | the same files as Kannada | The same. |
| Intro video lines (Quick 6 lines, Full 10 beats, each in kn, hi, te) | `docs/INTRO_SCRIPT.md` | Spoken register, not formal. The karigar is ಕಾರಿಗರ್ / కారీగర్ (the app's word) with "gold worker" (ಚಿನ್ನದ ಕೆಲಸಗಾರ / బంగారు పనివారు) on first mention: confirm both read naturally. The numbers are read out in words ("aravattereḍu point nālku"); check they sound natural. Hindi: "सुनार", "कारीगर". Words for tamper-evident (ಸರಪಳಿಯ ದಾಖಲೆ, जुड़ी कड़ी, గొలుసు రికార్డు) are the least sure. |

Still English-only for Kannada and Telugu: short inline strings inside `new-job.tsx`, `job.tsx`, `today.tsx`, `karigars.tsx`, `job-panels.tsx` and the whole `/demo` screen (owner side). The karigar's own pages are now translated (see the section below).


## Quick intro v4 (keypad-phone-first), Kannada and Telugu: native check needed
See docs/INTRO_SCRIPT.md, Kannada and Telugu Quick sections. Uses ಕಾರಿಗರ್ / కారీగర్ with the gold-worker gloss on first mention (ಚಿನ್ನದ ಕೆಲಸಗಾರ / బంగారు పనివారు); never ಅಕ್ಕಸಾಲಿಗ / కంసాలి. Least sure: ಗಡುವು / గడువులు (due dates), ನಂಬಿಕೆಯ ಮೇಲೆ / నమ్మకం మీద (on trust), ಯಾವ ಫೋನ್‌ನಲ್ಲೂ / ఏ ఫోన్‌లోనైనా (on any phone), and the plain tamper wording.
Quick v4 edits: beat 1 adds 'nothing is written down' (ಎಲ್ಲಿಯೂ ಏನೂ ಬರೆದಿಡುವುದಿಲ್ಲ / ఎక్కడా ఏమీ రాయరు); beat 3 says they can call in too (ಅವರೇ ಕರೆ ಮಾಡಬಹುದು / వారే ఫోన్ చేయవచ్చు). Please check both.


## Karigar pages in Kannada and Telugu (new, 2 Dec): native check needed
Files: `web/app/k/[token]/home.tsx`, `web/app/p/[token]/parchi.tsx`, `web/app/r/[token]/record.tsx`, `web/app/check/check.tsx` (the `W` tables, `kn:` and `te:` entries) plus the demo ribbon, copy-link buttons and the dispute placeholder. All are machine-made by Claude.
Please check, in this order: (1) parchi screen: confirm / wrong buttons (ಸರಿಯಾಗಿದೆ / ಏನೋ ತಪ್ಪಾಗಿದೆ; సరిగ్గా ఉంది / ఏదో తప్పుంది), the dispute prompt, settlement words (ಲೆಕ್ಕ ಇತ್ಯರ್ಥ / లెక్క తేల్చడం); (2) home: "Owed to you" (ನಿಮಗೆ ಬರಬೇಕಾದ ಬಾಕಿ / మీకు రావలసిన బాకీ) and the ledger-line call button; (3) record page: wastage wording (ವೇಸ್ಟೇಜ್ / వేస్టేజ్ kept as the trade word); (4) receipt-code checker sentences ("the record was rewritten": ದಾಖಲೆಯನ್ನು ಬದಲಾಯಿಸಲಾಗಿದೆ / రికార్డు మార్చబడింది).
Glossary used: karigar = ಕಾರಿಗರ್ / కారీగర్ (plural ಕಾರಿಗರರು / కారీగర్లు in menus), parchi = ಪರ್ಚಿ / పర్చీ, wastage = ವೇಸ್ಟೇಜ್ / వేస్టేజ్. Never ಅಕ್ಕಸಾಲಿಗ / కంసాలి (a unit test fails if either appears).
Changed: `welcome.sub` now glosses the karigar on first use: ಕಾರಿಗರರಿಗೆ (ಚಿನ್ನದ ಕೆಲಸಗಾರರಿಗೆ) / కారీగర్‌కు (బంగారు పనివారికి).

## /demo screen in Kannada and Telugu (new, 4 Dec): native check needed
File: `web/app/(owner)/demo/demo.tsx` (`W` table, `kn:` and `te:`). Judges may start here, so please read the whole screen once.
Check: the five step titles and their paragraphs (owner speaks the job, a judge plays Ramesh, the agent calls before the due date, return from a photo of the scale, nobody can quietly rewrite the record); the buttons (Jump to 1 day before due, Ring now, Try to edit from the app, Insider edit, Go to Verify, Reset); the reset confirmation text. Kept in English on purpose: the sample sentence “Ramesh ko 62.4 gram 22 carat diya…”, names, numbers and ₹19,947, “QR”, “WhatsApp”.
Glossary as above (karigar not used on this screen). Hindi was added too (the screen was English-only before), so hi needs a read as well.
