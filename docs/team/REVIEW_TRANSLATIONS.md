# Translations that need a native check

Machine-made (by Claude), not yet read by a native speaker. Do not show them to real karigars before they have been checked.

| Language | Where | What to check |
|---|---|---|
| Hindi (hi) | `web/lib/i18n-help.ts` (welcome, tour) | The older Hindi in `web/lib/i18n.tsx` was already on the review list. |
| Kannada (kn) | `web/lib/i18n-kn.ts`, `web/lib/i18n-help.ts`, `web/lib/format.ts` (months, days, due labels, item names), `components/parchi/slip.tsx`, `components/owner/timeline.tsx`, `app/(owner)/jobs/jobs-list.tsx` | Trade words: parchi, bahi, wastage, karigar. Dates and the "tomorrow / in N days" wording. |
| Telugu (te) | the same files as Kannada | The same. |
| Intro video lines (Quick 6 lines, Full 10 beats, each in kn, hi, te) | `docs/INTRO_SCRIPT.md` | Spoken register, not formal. The karigar is ಕಾರಿಗರ್ / కారీగర్ (the app's word) with "gold worker" (ಚಿನ್ನದ ಕೆಲಸಗಾರ / బంగారు పనివారు) on first mention: confirm both read naturally. The numbers are read out in words ("aravattereḍu point nālku"); check they sound natural. Hindi: "सुनार", "कारीगर". Words for tamper-evident (ಸರಪಳಿಯ ದಾಖಲೆ, जुड़ी कड़ी, గొలుసు రికార్డు) are the least sure. |

~~Still English-only for Kannada and Telugu: short inline strings inside `new-job.tsx`, `job.tsx`, `today.tsx`, `karigars.tsx`, `job-panels.tsx` and the whole `/demo` screen.~~ Done on 3 and 4 Dec: see the next section.


## Quick intro v4 (keypad-phone-first), Kannada and Telugu: native check needed
See docs/INTRO_SCRIPT.md, Kannada and Telugu Quick sections. Uses ಕಾರಿಗರ್ / కారీగర్ with the gold-worker gloss on first mention (ಚಿನ್ನದ ಕೆಲಸಗಾರ / బంగారు పనివారు); never ಅಕ್ಕಸಾಲಿಗ / కంసాలి. Least sure: ಗಡುವು / గడువులు (due dates), ನಂಬಿಕೆಯ ಮೇಲೆ / నమ్మకం మీద (on trust), ಯಾವ ಫೋನ್‌ನಲ್ಲೂ / ఏ ఫోన్‌లోనైనా (on any phone), and the plain tamper wording.
Quick v4 edits: beat 1 adds 'nothing is written down' (ಎಲ್ಲಿಯೂ ಏನೂ ಬರೆದಿಡುವುದಿಲ್ಲ / ఎక్కడా ఏమీ రాయరు); beat 3 says they can call in too (ಅವರೇ ಕರೆ ಮಾಡಬಹುದು / వారే ఫోన్ చేయవచ్చు). Please check both.


## Karigar pages in Kannada and Telugu (new, 2 Dec): native check needed
Files: `web/app/k/[token]/home.tsx`, `web/app/p/[token]/parchi.tsx`, `web/app/r/[token]/record.tsx`, `web/app/check/check.tsx` (the `W` tables, `kn:` and `te:` entries) plus the demo ribbon, copy-link buttons and the dispute placeholder. All are machine-made by Claude.
Please check, in this order: (1) parchi screen: confirm / wrong buttons (ಸರಿಯಾಗಿದೆ / ಏನೋ ತಪ್ಪಾಗಿದೆ; సరిగ్గా ఉంది / ఏదో తప్పుంది), the dispute prompt, settlement words (ಲೆಕ್ಕ ಇತ್ಯರ್ಥ / లెక్క తేల్చడం); (2) home: "Owed to you" (ನಿಮಗೆ ಬರಬೇಕಾದ ಬಾಕಿ / మీకు రావలసిన బాకీ) and the ledger-line call button; (3) record page: wastage wording (ವೇಸ್ಟೇಜ್ / వేస్టేజ్ kept as the trade word); (4) receipt-code checker sentences ("the record was rewritten": ದಾಖಲೆಯನ್ನು ಬದಲಾಯಿಸಲಾಗಿದೆ / రికార్డు మార్చబడింది).
Glossary used: karigar = ಕಾರಿಗರ್ / కారీగర్ (plural ಕಾರಿಗರರು / కారీగర్లు in menus), parchi = ಪರ್ಚಿ / పర్చీ, wastage = ವೇಸ್ಟೇಜ್ / వేస్టేజ్. Never ಅಕ್ಕಸಾಲಿಗ / కంసాలి (a unit test fails if either appears).
Changed: `welcome.sub` now glosses the karigar on first use: ಕಾರಿಗರರಿಗೆ (ಚಿನ್ನದ ಕೆಲಸಗಾರರಿಗೆ) / కారీగర్‌కు (బంగారు పనివారికి).


## Owner screens, agent desk, UPI, refiner, café, offline, GST, questions (new, 3 and 4 Dec): native check needed
All machine-made by Claude, in Hindi, Kannada and Telugu.
- `web/lib/i18n-more.ts`: about 400 lines per language. The owner screens' leftover English (job page, panels,
  timeline, return form, new job, karigars, settings, ledger, Demo page), plus the agent desk, UPI pay, the
  refiner panel, the café card and its consent text, the offline banner, GST papers and "Ask your book".
- `web/app/f/[token]/refiner.tsx` (`W` table): the refiner's page.
- `web/app/k/[token]/home.tsx` and `web/app/r/[token]/record.tsx` (`W` tables): "your work with other jewellers",
  the credit line, and the lender's view.
- `backend/app/services/ask.py` (`T` table): the answers to the owner's questions.

Check first, in this order:
1. **Café consent (`cafe.consent`)**: it is read aloud to a karigar who then agrees by voice. It must be plain and
   complete: the shop keeps a record of gold taken and returned, may call about due dates, uses the number only for
   this, and he can stop the calls any time.
2. **The helpline slip (`cafe.slip_steps`, `cafe.expires`)**: printed and taken home; the steps must match the
   keypad (language, 1, the code and #, then his own 4-digit PIN).
3. **Money and pay words**: `pay.upi_button`, `pay.upi_hint` ("the app never moves money"), `pay.waiting_days`,
   `wait.pay`, `settle.he_gets`.
4. **Agent desk lines** (`plan.*`, `wait.*`, `done.*`, `rec.*`): short, and natural when the karigar's name is put in.
5. **GST words** (`gst.*`, `challan.*`): the owner's CA will read these; "chalan" (ಚಲನ್ / చలాన్), "ITC-04", "HSN" stay as is.

Glossary kept: karigar ಕಾರಿಗರ್ / కారీగర్, parchi ಪರ್ಚಿ / పర్చీ, wastage ವೇಸ್ಟೇಜ್ / వేస్టేజ్, bahi ಬಹಿ / బహి;
refiner kept as ರಿಫೈನರ್ / రిఫైనర్ / रिफ़ाइनर (please say if the market uses another word); Latin digits only.

The live worker portal now asks for a private link from the other shop before combining its jobs. Include the additional-shop field and button in the comprehension check, particularly the distinction between a worker portal and a single-job parchi.

Jury walkthrough and agreed-term changes: review all Hindi, Kannada and Telugu entries in
`web/lib/i18n-jury.ts`, particularly the difference between a proposal and effective terms,
worker rejection versus owner cancellation, the browser phone PIN instructions, and synthetic
communications. These are machine translations awaiting native comprehension review.

Review the public introduction and evidence copy in `web/lib/submission-copy.ts`
and the ten jury stages in `web/lib/i18n-jury.ts`. Check the language-selection
and returning-call prompts with Telugu speakers.


## Six-step guided tour and server readiness

The dashboard tour and waking banner include English, Hindi, Kannada and Telugu. No translation keys are missing. English is the fallback for tour copy if a locale entry is unavailable.

Native review is still open for the tour headlines, receipt and settlement instructions, the Telugu redial instruction, the readiness banner and its retry state. The translations are in [tour copy](../../web/components/tour/copy.ts) and [readiness banner](../../web/components/public/server-waking.tsx). Check that the wording matches the actual controls on a narrow phone.
