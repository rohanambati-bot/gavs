# Intro videos: Quick intro (40 s) and Full story (128 s), four languages

Status: **scripts only. Nothing rendered, no Sarvam characters spent.** Waiting for your review. Kannada, Telugu and Hindi are machine-made spoken-register drafts (the Kannada fixes you sent are applied); a native speaker must confirm them (`REVIEW_TRANSLATIONS.md`).

Marks: `[p]` = a pause (a silent gap between clips, 0.6 s, 1.0 s after the last line of a beat); **bold** = emphasis (that phrase is its own short clip, slightly slower and louder). Subtitles on screen are the same text without the marks.

## Decisions (from your answers)

- Karigar word: the app's own **ಕಾರಿಗರ್ / కారీగర్** everywhere; first mention in each video adds "gold worker" (ಚಿನ್ನದ ಕೆಲಸಗಾರ / బంగారు పనివారు). ಅಕ್ಕಸಾಲಿಗ and కంసాలి are gone (they are also community names).
- ₹61.5 lakh: 500 g/month (Mumbai karigar association) x ₹12,313/g (22K, IBJA, 17 Nov 2026), caption "Example: 500 g/month at the 17 Nov 2026 rate".
- "Nearly four times his monthly pay": ₹61,565 / ₹16,000 = 3.8, caption "Source: World Gold Council (₹15,000-16,000 a month)".
- Tamper-evident: plain meaning ("a record nobody can quietly change"), not "chain" words. Flagged in `REVIEW_TRANSLATIONS.md`.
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

## English: Quick intro

1. `00-06 s` Gold on a paper slip. At month end, the arguments begin.
2. `06-14 s` With Har Gram Hisab, both confirm the same receipt, each on their own phone.
3. `14-23 s` An AI agent calls the karigar, a gold worker, in his own language. He types his PIN on any phone, even a keypad phone.
4. `23-30 s` On the call he asks for more time, and the owner's screen updates while the call is still on.
5. `30-36 s` Every call and every change joins a record nobody can quietly change. Change one old entry, and Verify points straight to it.
6. `36-40 s` Take the tour and try it yourself.

Spoken characters: **468**

## English: Full story

1. `000-010 s` Every month, **lakhs of rupees of gold** leave a jeweller's counter… [p] on a **paper slip**.
2. `010-024 s` Picture a karigar, a gold worker, who handles about ₹61.5 lakh of gold a month. A 1% gap is **₹61,565**: nearly **four times his monthly pay**. [p] And **nobody can prove anything.**
3. `024-034 s` This is **Har Gram Hisab**. [p] Every gram accounted for. Every agreement remembered.
4. `034-048 s` The jeweller just **speaks**: "Ramesh ko baasath dashamlav chaar gram, bais carat, aath percent wastage." [p] The receipt **fills itself**. He checks it before it is issued.
5. `048-060 s` The karigar gets **his own copy** and taps confirm. [p] For the first time, **both sides hold the same record**. No new app for the karigar.
6. `060-076 s` Then our AI agent **calls him, in his own language**. It remembers his choice. [p] No smartphone? **No problem.** He types his PIN on any keypad phone.
7. `076-094 s` He needs two more days. He says so on the call, [p] and the owner's screen **updates while the call is still on**. The AI proposes. **The owner decides.** It never touches gold or money.
8. `094-106 s` When the piece returns, the loss is checked **the same day**: 1.620 grams over the agreed wastage, **₹19,947**. [p] A question, **not an accusation.**
9. `106-118 s` Every call, every change, joins a **record nobody can quietly change**. Change one old entry… [p] and Verify **points straight to it**.
10. `118-128 s` **Har Gram Hisab.** [p] Take the tour, and try it yourself.

Spoken characters: **1137**

## Kannada (ಕನ್ನಡ): Quick intro

1. `00-06 s` ಕಾಗದದ ಚೀಟಿಯಲ್ಲಿ ಚಿನ್ನದ ಲೆಕ್ಕ. ತಿಂಗಳ ಕೊನೆಗೆ ಜಗಳ ಶುರು.
2. `06-14 s` ಹರ್ ಗ್ರಾಮ್ ಹಿಸಾಬ್‌ನಲ್ಲಿ ಇಬ್ಬರೂ ತಮ್ಮ ತಮ್ಮ ಫೋನ್‌ನಲ್ಲಿ ಒಂದೇ ರಸೀದಿಯನ್ನು ಖಚಿತಪಡಿಸುತ್ತಾರೆ.
3. `14-23 s` ಎಐ ಸಹಾಯಕ ಕಾರಿಗರ್, ಅಂದರೆ ಚಿನ್ನದ ಕೆಲಸಗಾರರಿಗೆ, ಅವರದೇ ಭಾಷೆಯಲ್ಲಿ ಕರೆ ಮಾಡುತ್ತದೆ. ಕೀಪ್ಯಾಡ್ ಫೋನ್‌ನಲ್ಲೂ ಪಿನ್ ಹಾಕಬಹುದು.
4. `23-30 s` ಕರೆಯಲ್ಲಿ ಅವರು ಹೆಚ್ಚು ಸಮಯ ಕೇಳುತ್ತಾರೆ, ಕರೆ ನಡೆಯುತ್ತಿರುವಾಗಲೇ ಮಾಲೀಕರ ಪರದೆ ಅದೇ ಕ್ಷಣದಲ್ಲಿ ಬದಲಾಗುತ್ತದೆ.
5. `30-36 s` ಪ್ರತಿ ಕರೆ, ಪ್ರತಿ ಬದಲಾವಣೆ ಯಾರೂ ಗುಟ್ಟಾಗಿ ಬದಲಿಸಲಾಗದ ದಾಖಲೆಗೆ ಸೇರುತ್ತದೆ. ಹಳೆಯ ನಮೂದನ್ನು ಬದಲಿಸಿದರೆ, ಪರಿಶೀಲನೆ ನೇರವಾಗಿ ಅದನ್ನೇ ತೋರಿಸುತ್ತದೆ.
6. `36-40 s` ಟೂರ್ ಮಾಡಿ, ನೀವೇ ಪ್ರಯತ್ನಿಸಿ.

Spoken characters: **464**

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

1. `00-06 s` काग़ज़ की पर्ची पर सोने का हिसाब। महीने के आख़िर में झगड़ा शुरू।
2. `06-14 s` हर ग्राम हिसाब में दोनों अपने-अपने फ़ोन पर एक ही रसीद पक्की करते हैं।
3. `14-23 s` एआई सहायक कारीगर, यानी सोने के कारीगर को, उसकी अपनी भाषा में फ़ोन करता है। कीपैड वाले फ़ोन से भी वह पिन डाल सकता है।
4. `23-30 s` कॉल पर वह और समय माँगता है, और कॉल चलते-चलते ही मालिक की स्क्रीन बदल जाती है।
5. `30-36 s` हर कॉल, हर बदलाव ऐसे रिकॉर्ड में जुड़ता है जिसे कोई चुपके से बदल नहीं सकता। पुरानी एंट्री बदलिए, तो जाँच सीधे उसी पर उँगली रखती है।
6. `36-40 s` टूर लीजिए, और खुद आज़माइए।

Spoken characters: **438**

## Hindi (हिंदी): Full story

1. `000-010 s` हर महीने **लाखों रुपये का सोना** दुकान के काउंटर से निकलता है… [p] एक **काग़ज़ की पर्ची** पर।
2. `010-024 s` सोचिए एक कारीगर, यानी सोने का कारीगर, महीने में क़रीब ₹61.5 लाख का सोना सँभालता है। एक प्रतिशत का फ़र्क यानी **₹61,565**, उसकी महीने की कमाई का **लगभग चार गुना**। [p] और **कोई कुछ साबित नहीं कर सकता।**
3. `024-034 s` यह है **हर ग्राम हिसाब**। [p] हर ग्राम का हिसाब। हर बात याद।
4. `034-048 s` सुनार बस **बोलते** हैं: "रमेश को बासठ दशमलव चार ग्राम, बाईस कैरेट, आठ परसेंट वेस्टेज।" [p] रसीद **अपने आप भर जाती है**। देने से पहले वे उसे एक बार जाँच लेते हैं।
5. `048-060 s` कारीगर को **उसकी अपनी कॉपी** मिलती है, और वह पक्का दबाता है। [p] पहली बार, **दोनों के पास एक ही रिकॉर्ड**। कारीगर के लिए कोई नया ऐप नहीं।
6. `060-076 s` फिर हमारा एआई सहायक उसे **उसकी अपनी भाषा में फ़ोन करता है**। उसकी पसंद याद रखता है। [p] स्मार्टफ़ोन नहीं है? **कोई बात नहीं।** किसी भी कीपैड फ़ोन से वह पिन डाल सकता है।
7. `076-094 s` उसे दो दिन और चाहिए। वह कॉल पर ही कह देता है, [p] और मालिक की स्क्रीन **कॉल चलते-चलते ही बदल जाती है**। एआई सुझाता है। **मालिक तय करते हैं।** सोना या पैसा वह कभी नहीं छूता।
8. `094-106 s` गहना लौटता है तो **उसी दिन** कमी की जाँच: तय वेस्टेज से 1.620 ग्राम ज़्यादा, **₹19,947**। [p] यह एक सवाल है, **इलज़ाम नहीं।**
9. `106-118 s` हर कॉल, हर बदलाव ऐसे **रिकॉर्ड में जुड़ता है जिसे कोई चुपके से नहीं बदल सकता**। कोई पुरानी एंट्री बदलकर देखिए… [p] जाँच **सीधे उसी को पकड़ लेती है**।
10. `118-128 s` **हर ग्राम हिसाब।** [p] टूर लीजिए, और खुद आज़माइए।

Spoken characters: **1083**

## Telugu (తెలుగు): Quick intro

1. `00-06 s` బంగారం లెక్క ఒక కాగితం చీటీలో. నెలాఖరున గొడవ మొదలు.
2. `06-14 s` హర్ గ్రామ్ హిసాబ్‌లో ఇద్దరూ తమ తమ ఫోన్‌లో ఒకే రసీదును నిర్ధారిస్తారు.
3. `14-23 s` ఏఐ సహాయకుడు కారీగర్‌కు, అంటే బంగారు పనివారికి, వారి సొంత భాషలో ఫోన్ చేస్తాడు. కీప్యాడ్ ఫోన్‌లో కూడా పిన్ వేయవచ్చు.
4. `23-30 s` కాల్‌లో వారు ఇంకా సమయం అడుగుతారు, కాల్ జరుగుతుండగానే యజమాని స్క్రీన్ అప్పటికప్పుడే మారుతుంది.
5. `30-36 s` ప్రతి కాల్, ప్రతి మార్పు ఎవరూ రహస్యంగా మార్చలేని రికార్డులో చేరుతుంది. పాత నమోదు మారిస్తే, తనిఖీ నేరుగా దాన్నే చూపిస్తుంది.
6. `36-40 s` టూర్ తీసుకోండి, మీరే ప్రయత్నించండి.

Spoken characters: **445**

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
