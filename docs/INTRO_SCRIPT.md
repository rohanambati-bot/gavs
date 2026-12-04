# Intro videos: Quick intro (40 s) and Full story (128 s), four languages

Status: **scripts only. Nothing rendered, no Sarvam characters spent.** Waiting for your review. Kannada, Telugu and Hindi are machine-made spoken-register drafts (the Kannada fixes you sent are applied); a native speaker must confirm them (`docs/team/REVIEW_TRANSLATIONS.md`).

Marks: `[p]` = a pause (a silent gap between clips, 0.6 s, 1.0 s after the last line of a beat); **bold** = emphasis (that phrase is its own short clip, slightly slower and louder). Subtitles on screen are the same text without the marks.

## Decisions (from your answers)

- Karigar word: the app's own **ಕಾರಿಗರ್ / కారీగర్** everywhere; first mention in each video adds "gold worker" (ಚಿನ್ನದ ಕೆಲಸಗಾರ / బంగారు పనివారు). ಅಕ್ಕಸಾಲಿಗ and కంసాలి are gone (they are also community names).
- ₹61.5 lakh: 500 g/month (Mumbai karigar association) x ₹12,313/g (22K, IBJA, 17 Nov 2026), caption "Example: 500 g/month at the 17 Nov 2026 rate".
- "Nearly four times his monthly pay": ₹61,565 / ₹16,000 = 3.8, caption "Source: World Gold Council (₹15,000-16,000 a month)".
- Tamper-evident: plain meaning ("a record nobody can quietly change"), not "chain" words. Flagged in `docs/team/REVIEW_TRANSLATIONS.md`.
- "No new app for the karigar" replaces the removed line (not yet placed in a beat; tell me where, default: the last line of Full beat 5).

## Earlier notes (kept for the record)

1. **"Four times his monthly pay" is removed.** I have no source for the karigar's pay, and a judge may ask. If you have a figure, send it and I will put it back.
2. **₹61 lakh / ₹61,565.** ₹61,565 is 1% of ₹61.565 lakh, so I say "about ₹61.5 lakh" and show it as an **example figure**, not a measurement (caption on screen). Is there a source for "about ₹61 lakh a month"? If not, it stays an example.
3. **₹19,947 and 1.620 g** come from the demo loss card; on screen they are captioned "Demo data". I say "1.620 grams over the agreed wastage", which is what the card shows.
4. **"No ERP. No setup." is removed.** The karigar's PIN needs a one-time setup code, so "no setup" is not true. A line I can stand behind: "No new app for the karigar." Say if you want it.
5. **The spoken example.** "bashath" is not a word I recognise; I used "baasath dashamlav chaar gram" (62.4 g), the Hindi number, for English, and wrote the numbers out in each language.
6. **(Superseded.)** **Word for the karigar.** Your Kannada suggestion uses ಅಕ್ಕಸಾಲಿಗ (goldsmith); I used it and used Telugu కంసాలి the same way, but the app still says ಕಾರಿಗರ / కారీగర్. A judge may notice the difference. Decide whether to change the app words or the video.
7. "It remembers his choice", "the owner's screen updates while the call is still on" and "it never touches gold or money" are all true today (saved language; live connection; the agent can only propose, the owner approves).

## Delivery (checked against Sarvam's Bulbul docs)

Bulbul takes `pace` 0.5-2.0, `pitch` -0.5 to 0.5, `loudness` 0.1-2.5 (default 1.0, 0.0, 1.0), and `temperature` 0.01-1.0 per request, up to 2,500 characters per call, both on `bulbul:v3` and `bulbul:v4-flash`. The app's own Sarvam client does not send these, so the video uses its own small render script.

| Beats | pace | pitch | loudness | Why |
|---|---|---|---|---|
| Full 1-2 (the problem) | 0.90 | -0.15 | 0.9 | slower, lower, quiet |
| Full 3-5 (the reveal) | 1.00 | 0.00 | 1.0 | normal, warm |
| Full 6-8 (the agent, the live update, the loss) | 1.05 | 0.05 | 1.05 | livelier |
| Full 9 (tamper) | 0.95 | -0.05 | 1.0 | deliberate |
| Full 10 and Quick 6 (close) | 0.95 | 0.00 | 1.1 | firm |
| Emphasis clips (bold) | -0.05 pace | 0 | +0.1 | slower and a little louder |
| Quick | 1.0 | 0.0 | 1.0, except Quick 1 at 0.95 | one steady register |

Pauses are separate silent clips placed by the render script, not punctuation. Same voice per language for Quick and Full. Which speaker per language I will pick from the Bulbul list after your review, and try short samples of (about 40 characters each, counted below).

## Sound

An original music bed made with a synthesiser script (no copyrighted music): low pad for beats 1-2, rising arpeggio from beat 3, peak at beat 10 then a drop to silence for the last line; a soft chime on every green tick; a short glitch burst on the tamper beat. The music sits 12 dB under the voice and ducks a further 6 dB while the voice speaks.

## Format

Quick: about 40 s, MP4 H.264 main + AAC, yuv420p, faststart, `veryfast`, 1080x1080, 24 fps, up to 3 MB. Full: about 128 s, same encoding, up to 8 MB per language (about 500 kbps video leaves room for audio). Each also gets a WebM, a poster JPG (under 80 KB) and a VTT. Files: `web/public/intro/{quick,full}-{en,kn,hi,te}.{mp4,webm,jpg,vtt}`. Under the player a toggle "Quick intro / Full story", Quick by default (built after the files exist).

## Scenes: Quick intro

| # | Time | Picture |
|---|---|---|
| 1 | 0-6 s | Hook: a clay jeweller hands a gold necklace to a clay karigar; it turns into a paper slip; month-end arguing (scribble bubbles). |
| 2 | 6-14 s | Two phones show the same parchi; two green ticks, a chime on each. |
| 3 | 14-23 s | A phone rings; his language's script in a bubble; a keypad phone with big keys, a finger presses four keys (dots only). |
| 4 | 23-30 s | Mid-call: "two more days" bubble; the owner's laptop shows a date-change card while the call light is still on. |
| 5 | 30-36 s | A chain of linked bricks, one per call and change; a hand swaps an old brick, glitch, the chain points at it in red. |
| 6 | 36-40 s | End card: the mark and the tour line. |

## Scenes: Full story

| # | Time | Picture |
|---|---|---|
| 1 | 0-10 s | Slow, dim. Gold pieces leave a counter one by one, each landing on a paper slip. Music: soft, low. |
| 2 | 10-24 s | A karigar at his bench; a stack of slips grows. Caption: "Example figures". Big numbers ₹61.5 lakh, then 1% = ₹61,565. |
| 3 | 24-34 s | Music lifts. The mark appears; the slips fold into one clean parchi. |
| 4 | 34-48 s | Jeweller speaks; speech bubble fills the form fields one by one (item, weight, karat, wastage, date). Caption: "Demo data". He checks it, a tick. |
| 5 | 48-60 s | The karigar's phone shows his copy; his thumb taps confirm; chime; both phones show the same parchi. |
| 6 | 60-76 s | The agent icon calls; language script in a bubble; keypad phone, four dots. |
| 7 | 76-94 s | Call bubble "two more days"; the owner's screen updates with a date-change card while the call light is on; two cards: "AI proposes" and "Owner decides"; a locked chest labelled gold and money. |
| 8 | 94-106 s | The balance scale; loss card with 1.620 g and ₹19,947 and the line "A question, not an accusation". Caption: "Demo data". |
| 9 | 106-118 s | The brick chain grows; a hand swaps an old brick; glitch sound; the Verify button lights and the chain points at the swapped brick. |
| 10 | 118-128 s | Music peaks then drops to silence; the mark; the tour line. |

> **Quick v4 (keypad-phone-first, voice Aditya, about 28 s).** Claims limited to what works on a call today. Left out on purpose: gold rate on a call (NO), gold balance by keypad (NO), reminder calls (work in tests only; scheduler off).

## English: Quick intro

1. `00-04 s` Gold goes to a karigar, a gold worker, on trust. Nothing is written down.
2. `04-09 s` Many have only a keypad phone. No app. No website.
3. `09-17 s` So they just call, or the AI calls them, in their own language: their jobs, due dates, even a new date.
4. `17-21 s` The jeweller's screen updates while the call is still on.
5. `21-25 s` Every entry joins a record nobody can quietly change.
6. `25-28 s` Har Gram Hisab. Works on any phone.

Spoken characters: **371**

> **Full story v2 (English and Hindi only so far)**: leads with the keypad-phone idea, adds automatic reminder calls (works in tests; scheduler is off by default, so the video says what it does, not that it is running). The Kannada and Telugu Full sections below are still the old v3 text and are redone only after the English/Hindi script is approved and a native speaker is available.

## English: Full story

1. `000-010 s` Gold goes to a karigar, a gold worker, on trust. [p] Nothing is written down, or only a **paper slip**.
2. `010-022 s` Picture a karigar who handles about 500 grams of gold a month, about ₹61.5 lakh. A 1% gap is 5 grams: **₹61,565**. That is nearly **four times his monthly pay** of about ₹16,000. [p] And **nobody can prove anything.**
3. `022-030 s` This is **Har Gram Hisab**. [p] Every gram accounted for.
4. `030-044 s` Many karigars have only a **keypad phone**. No app. No website. [p] So **they just call, or the AI calls them**, in their own language. They type a PIN, and hear their jobs and due dates.
5. `044-058 s` The jeweller just **speaks**: "Ramesh ko baasath dashamlav chaar gram, bais carat, aath percent wastage." The form **fills itself**, and he checks it before it is issued. [p] The karigar confirms, and **both sides hold the same record**. No new app for the karigar.
6. `058-072 s` He needs two more days. He says so on the call, [p] and the owner's screen **updates while the call is still on**. The AI proposes. **The owner decides.**
7. `072-084 s` Before a job is due, an **automatic reminder call** goes out. [p] Two missed calls become a WhatsApp message.
8. `084-096 s` When the piece returns, the loss is checked **the same day**: 1.620 grams over the agreed wastage, **₹19,947**. [p] A question, **not an accusation.**
9. `096-108 s` Every call, every change, joins a **record nobody can quietly change**. Change one old entry… [p] and Verify **points straight to it**. Every receipt carries its own code.
10. `108-118 s` **Har Gram Hisab.** [p] Works on any phone. Try the demo below.

Spoken characters: **1324**

## Kannada (ಕನ್ನಡ): Quick intro

1. `00-04 s` ಕಾರಿಗರ್, ಅಂದರೆ ಚಿನ್ನದ ಕೆಲಸಗಾರರಿಗೆ, ಚಿನ್ನವನ್ನು ನಂಬಿಕೆಯ ಮೇಲೆ ಕೊಡಲಾಗುತ್ತದೆ. ಎಲ್ಲಿಯೂ ಏನೂ ಬರೆದಿಡುವುದಿಲ್ಲ.
2. `04-09 s` ಹಲವರ ಬಳಿ ಕೀಪ್ಯಾಡ್ ಫೋನ್ ಮಾತ್ರ ಇರುತ್ತದೆ. ಆ್ಯಪ್ ಇಲ್ಲ, ವೆಬ್‌ಸೈಟ್ ಇಲ್ಲ.
3. `09-17 s` ಹಾಗಾಗಿ ಅವರೇ ಕರೆ ಮಾಡಬಹುದು, ಇಲ್ಲವೇ ಎಐ ಸಹಾಯಕ ಅವರದೇ ಭಾಷೆಯಲ್ಲಿ ಕರೆ ಮಾಡುತ್ತದೆ: ಅವರ ಕೆಲಸ, ಗಡುವು, ಹೊಸ ದಿನಾಂಕವೂ.
4. `17-21 s` ಕರೆ ನಡೆಯುತ್ತಿರುವಾಗಲೇ ಮಾಲೀಕರ ಪರದೆ ಬದಲಾಗುತ್ತದೆ.
5. `21-25 s` ಪ್ರತಿ ನಮೂದು ಯಾರೂ ಗುಟ್ಟಾಗಿ ಬದಲಿಸಲಾಗದ ದಾಖಲೆಗೆ ಸೇರುತ್ತದೆ.
6. `25-28 s` ಹರ್ ಗ್ರಾಮ್ ಹಿಸಾಬ್. ಯಾವ ಫೋನ್‌ನಲ್ಲೂ ಕೆಲಸ ಮಾಡುತ್ತದೆ.

Spoken characters: **417**

## Kannada (ಕನ್ನಡ): Full story

1. `000-010 s` ಪ್ರತಿ ತಿಂಗಳು **ಲಕ್ಷಗಟ್ಟಲೆ ರೂಪಾಯಿಯ ಚಿನ್ನ** ಅಂಗಡಿಯ ಕೌಂಟರ್‌ನಿಂದ ಹೊರಡುತ್ತದೆ… [p] ಒಂದು **ಕಾಗದದ ಚೀಟಿಯ** ಮೇಲೆ.
2. `010-024 s` ಒಬ್ಬ ಕಾರಿಗರ್, ಅಂದರೆ ಚಿನ್ನದ ಕೆಲಸಗಾರ, ತಿಂಗಳಿಗೆ ಸುಮಾರು ₹61.5 ಲಕ್ಷದ ಚಿನ್ನ ನಿಭಾಯಿಸುತ್ತಾನೆ ಎಂದುಕೊಳ್ಳಿ. ಶೇಕಡಾ 1 ವ್ಯತ್ಯಾಸ ಅಂದರೆ **₹61,565**, ಅವನ ಮಾಸಿಕ ಸಂಬಳದ **ಸುಮಾರು ನಾಲ್ಕು ಪಟ್ಟು**. [p] ಯಾರಿಗೂ **ಏನನ್ನೂ ಸಾಬೀತು ಮಾಡಲು ಆಗುವುದಿಲ್ಲ.**
3. `024-034 s` ಇದು **ಹರ್ ಗ್ರಾಮ್ ಹಿಸಾಬ್**. [p] ಪ್ರತಿ ಗ್ರಾಂಗೂ ಲೆಕ್ಕ. ಪ್ರತಿ ಒಪ್ಪಂದವೂ ನೆನಪಿನಲ್ಲಿ.
4. `034-048 s` ಅಂಗಡಿಯವರು ಸುಮ್ಮನೆ **ಹೇಳುತ್ತಾರೆ**: "ರಮೇಶ್‌ಗೆ ಅರವತ್ತೆರಡು ಪಾಯಿಂಟ್ ನಾಲ್ಕು ಗ್ರಾಂ, ಇಪ್ಪತ್ತೆರಡು ಕ್ಯಾರೆಟ್, ಎಂಟು ಪರ್ಸೆಂಟ್ ವೇಸ್ಟೇಜ್." [p] ರಸೀದಿ **ತಾನಾಗಿ ತುಂಬಿಕೊಳ್ಳುತ್ತದೆ**. ಕೊಡುವ ಮೊದಲು ಅವರು ಒಮ್ಮೆ ಪರಿಶೀಲಿಸುತ್ತಾರೆ.
5. `048-060 s` ಕಾರಿಗರ್‌ಗೆ **ಅವರದೇ ಪ್ರತಿ** ಸಿಗುತ್ತದೆ, ಅವರು ಖಚಿತಪಡಿಸುತ್ತಾರೆ. [p] ಮೊದಲ ಬಾರಿ, **ಇಬ್ಬರ ಬಳಿಯೂ ಒಂದೇ ದಾಖಲೆ**. ಕಾರಿಗರ್‌ಗೆ ಹೊಸ ಆ್ಯಪ್ ಬೇಡ.
6. `060-076 s` ನಂತರ ನಮ್ಮ ಎಐ ಸಹಾಯಕ **ಅವರದೇ ಭಾಷೆಯಲ್ಲಿ ಕರೆ ಮಾಡುತ್ತದೆ**. ಅವರ ಆಯ್ಕೆಯನ್ನು ನೆನಪಿಟ್ಟುಕೊಳ್ಳುತ್ತದೆ. [p] ಸ್ಮಾರ್ಟ್‌ಫೋನ್ ಇಲ್ಲವೇ? **ಪರವಾಗಿಲ್ಲ.** ಯಾವ ಕೀಪ್ಯಾಡ್ ಫೋನ್‌ನಲ್ಲೂ ಪಿನ್ ಹಾಕಬಹುದು.
7. `076-094 s` ಅವರಿಗೆ ಇನ್ನೂ ಎರಡು ದಿನ ಬೇಕು. ಕರೆಯಲ್ಲೇ ಹೇಳುತ್ತಾರೆ, [p] ಕರೆ ನಡೆಯುತ್ತಿರುವಾಗಲೇ ಮಾಲೀಕರ ಪರದೆ **ಬದಲಾಗುತ್ತದೆ**. ಎಐ ಪ್ರಸ್ತಾಪಿಸುತ್ತದೆ. **ಮಾಲೀಕರು ನಿರ್ಧರಿಸುತ್ತಾರೆ.** ಚಿನ್ನವನ್ನಾಗಲೀ ಹಣವನ್ನಾಗಲೀ ಅದು ಮುಟ್ಟುವುದೇ ಇಲ್ಲ.
8. `094-106 s` ಆಭರಣ ವಾಪಸ್ ಬಂದಾಗ **ಅದೇ ದಿನ** ನಷ್ಟ ಪರಿಶೀಲನೆ: ಒಪ್ಪಿದ ವೇಸ್ಟೇಜ್‌ಗಿಂತ 1.620 ಗ್ರಾಂ ಹೆಚ್ಚು, **₹19,947**. [p] ಇದು ಒಂದು ಪ್ರಶ್ನೆ, **ಆರೋಪ ಅಲ್ಲ.**
9. `106-118 s` ಪ್ರತಿ ಕರೆ, ಪ್ರತಿ ಬದಲಾವಣೆ **ಯಾರೂ ಗುಟ್ಟಾಗಿ ಬದಲಿಸಲಾಗದ ದಾಖಲೆಗೆ** ಸೇರುತ್ತದೆ. ಒಂದು ಹಳೆಯ ನಮೂದನ್ನು ಬದಲಿಸಿ ನೋಡಿ… [p] ಪರಿಶೀಲನೆ **ನೇರವಾಗಿ ಅದನ್ನೇ ತೋರಿಸುತ್ತದೆ**.
10. `118-128 s` **ಹರ್ ಗ್ರಾಮ್ ಹಿಸಾಬ್.** [p] ಟೂರ್ ಮಾಡಿ, ನೀವೇ ಪ್ರಯತ್ನಿಸಿ.

Spoken characters: **1217**

## Hindi (हिंदी): Quick intro

1. `00-04 s` सोने का काम करने वाले कारीगर को सोना भरोसे पर दिया जाता है। कहीं कुछ लिखा नहीं जाता।
2. `04-09 s` बहुत से कारीगरों के पास सिर्फ़ कीपैड वाला फ़ोन होता है। न ऐप, न वेबसाइट।
3. `09-17 s` इसलिए वे बस फ़ोन करते हैं, या एआई सहायक उन्हें फ़ोन करता है, उनकी अपनी भाषा में: उनके काम, तारीख़ें, और नई तारीख़ भी।
4. `17-21 s` मालिक की स्क्रीन कॉल चलते-चलते ही बदल जाती है।
5. `21-25 s` हर एंट्री ऐसे रिकॉर्ड में जुड़ती है जिसे कोई चुपके से बदल नहीं सकता।
6. `25-28 s` हर ग्राम हिसाब। हर फ़ोन पर चलता है।

Spoken characters: **422**

## Hindi (हिंदी): Full story

1. `000-010 s` सोने का काम करने वाले कारीगर को सोना भरोसे पर दिया जाता है। [p] कहीं कुछ लिखा नहीं जाता, या बस एक **कागज़ की पर्ची**।
2. `010-022 s` सोचिए एक कारीगर महीने में क़रीब 500 ग्राम, यानी ₹61.5 लाख का सोना सँभालता है। एक प्रतिशत यानी 5 ग्राम का फ़र्क **₹61,565** है। यह उसकी क़रीब ₹16,000 की महीने की कमाई का **लगभग चार गुना** है। [p] और **कोई कुछ साबित नहीं कर सकता।**
3. `022-030 s` यह है **हर ग्राम हिसाब**। [p] हर ग्राम का हिसाब।
4. `030-044 s` बहुत से कारीगरों के पास सिर्फ़ **कीपैड वाला फ़ोन** होता है। न ऐप, न वेबसाइट। [p] इसलिए **वे बस फ़ोन करते हैं, या एआई सहायक उन्हें फ़ोन करता है**, उनकी अपनी भाषा में। वे पिन डालते हैं, और अपने काम और तारीख़ें सुनते हैं।
5. `044-058 s` जौहरी बस **बोलता है**: "रमेश को बासठ दशमलव चार ग्राम, बाईस कैरेट, आठ प्रतिशत वेस्टेज।" फ़ॉर्म **अपने आप भर जाता है**, और जारी करने से पहले वह उसे जाँचता है। [p] कारीगर पुष्टि करता है, और **दोनों के पास एक ही रिकॉर्ड** होता है। कारीगर के लिए कोई नया ऐप नहीं।
6. `058-072 s` उसे दो दिन और चाहिए। वह कॉल पर यही कहता है, [p] और मालिक की स्क्रीन **कॉल चलते-चलते ही बदल जाती है**। एआई सुझाता है। **मालिक तय करता है।**
7. `072-084 s` काम की तारीख़ से पहले **अपने आप रिमाइंडर कॉल** जाती है। [p] दो कॉल छूट जाएँ, तो व्हाट्सऐप संदेश चला जाता है।
8. `084-096 s` जब सामान लौटता है, नुक़सान **उसी दिन** जाँच लिया जाता है: तय वेस्टेज से 1.620 ग्राम ज़्यादा, **₹19,947**। [p] एक सवाल, **इल्ज़ाम नहीं।**
9. `096-108 s` हर कॉल, हर बदलाव ऐसे **रिकॉर्ड में जुड़ता है जिसे कोई चुपके से नहीं बदल सकता**। कोई पुरानी एंट्री बदलिए… [p] और जाँच **सीधे उसी पर उँगली रखती है।** हर रसीद का अपना कोड होता है।
10. `108-118 s` **हर ग्राम हिसाब।** [p] हर फ़ोन पर चलता है। डेमो नीचे आज़माइए।

Spoken characters: **1344**

## Telugu (తెలుగు): Quick intro

1. `00-04 s` కారీగర్‌కు, అంటే బంగారు పనివారికి, బంగారం నమ్మకం మీద ఇస్తారు. ఎక్కడా ఏమీ రాయరు.
2. `04-09 s` చాలామంది దగ్గర కీప్యాడ్ ఫోన్ మాత్రమే ఉంటుంది. యాప్ లేదు, వెబ్‌సైట్ లేదు.
3. `09-17 s` అందుకే వారే ఫోన్ చేయవచ్చు, లేదా ఏఐ సహాయకుడు వారి సొంత భాషలో ఫోన్ చేస్తాడు: వారి పనులు, గడువులు, కొత్త తేదీ కూడా.
4. `17-21 s` కాల్ జరుగుతుండగానే యజమాని స్క్రీన్ మారుతుంది.
5. `21-25 s` ప్రతి నమోదు ఎవరూ రహస్యంగా మార్చలేని రికార్డులో చేరుతుంది.
6. `25-28 s` హర్ గ్రామ్ హిసాబ్. ఏ ఫోన్‌లోనైనా పనిచేస్తుంది.

Spoken characters: **411**

## Telugu (తెలుగు): Full story

1. `000-010 s` ప్రతి నెలా **లక్షల రూపాయల బంగారం** దుకాణం కౌంటర్ నుంచి బయటకు వెళ్తుంది… [p] ఒక **కాగితం చీటీ** మీద.
2. `010-024 s` ఒక కారీగర్, అంటే బంగారు పనివాడు, నెలకు సుమారు ₹61.5 లక్షల బంగారం చూస్తాడనుకోండి. ఒక శాతం తేడా అంటే **₹61,565**, అతని నెల సంపాదనకు **దాదాపు నాలుగు రెట్లు**. [p] **ఎవరూ ఏమీ నిరూపించలేరు.**
3. `024-034 s` ఇదే **హర్ గ్రామ్ హిసాబ్**. [p] ప్రతి గ్రాముకూ లెక్క. ప్రతి ఒప్పందమూ గుర్తు.
4. `034-048 s` దుకాణం వారు **చెప్పేస్తారు**: "రమేష్‌కు అరవై రెండు పాయింట్ నాలుగు గ్రాములు, ఇరవై రెండు క్యారెట్, ఎనిమిది శాతం వేస్టేజ్." [p] రసీదు **దానంతట అదే నిండుతుంది**. ఇచ్చే ముందు వారు ఒకసారి సరిచూస్తారు.
5. `048-060 s` కారీగర్‌కు **తన సొంత కాపీ** వస్తుంది, ఆయన నిర్ధారిస్తారు. [p] మొదటిసారి, **ఇద్దరి దగ్గరా ఒకే రికార్డు**. కారీగర్‌కు కొత్త యాప్ అవసరం లేదు.
6. `060-076 s` తర్వాత మా ఏఐ సహాయకుడు **వారి సొంత భాషలో ఫోన్ చేస్తాడు**. వారి ఎంపికను గుర్తుంచుకుంటాడు. [p] స్మార్ట్‌ఫోన్ లేదా? **పర్వాలేదు.** ఏ కీప్యాడ్ ఫోన్‌లోనైనా పిన్ వేయవచ్చు.
7. `076-094 s` వారికి ఇంకో రెండు రోజులు కావాలి. కాల్‌లోనే చెబుతారు, [p] కాల్ జరుగుతుండగానే యజమాని స్క్రీన్ **మారుతుంది**. ఏఐ ప్రతిపాదిస్తుంది. **యజమాని నిర్ణయిస్తారు.** బంగారాన్నీ డబ్బునీ అది ఎప్పుడూ ముట్టదు.
8. `094-106 s` నగ తిరిగి వచ్చినప్పుడు **అదే రోజు** నష్టం తనిఖీ: ఒప్పుకున్న వేస్టేజ్ కంటే 1.620 గ్రాములు ఎక్కువ, **₹19,947**. [p] ఇది ఒక ప్రశ్న, **ఆరోపణ కాదు.**
9. `106-118 s` ప్రతి కాల్, ప్రతి మార్పు **ఎవరూ రహస్యంగా మార్చలేని రికార్డులో** చేరుతుంది. ఒక పాత నమోదు మార్చి చూడండి… [p] తనిఖీ **నేరుగా దాన్నే పట్టుకుంటుంది**.
10. `118-128 s` **హర్ గ్రామ్ హిసాబ్.** [p] టూర్ తీసుకోండి, మీరే ప్రయత్నించండి.

Spoken characters: **1164**

## Sarvam budget

| Language | Quick | Full | Both |
|---|---|---|---|
| en | 468 | 1137 | 1605 |
| kn | 464 | 1217 | 1681 |
| hi | 438 | 1083 | 1521 |
| te | 445 | 1164 | 1609 |
| **All four** | 1815 | 4601 | **6416** |

Remaining of the 25,000 cap: 15,768. Voice samples: about 160. One pass of everything: **6,416**. With a full retake of everything: **12,992**.
Result: **fits with a full retake buffer.**
