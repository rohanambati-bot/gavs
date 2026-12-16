# Practice call: every spoken sentence

The AI (Lyzr, then Gemini) only decides what the caller meant. The call speaks only these fixed sentences, filled with
values from the job record. Generated from `backend/app/agent/call_flow.py` (TEMPLATES) and the call's menu/PIN prompts;
a test fails if a sentence in the code is missing here. Edit the code, then regenerate this file.

Placeholders: `{item}` ornament name, `{weight}`/`{fine}` grams with 3 decimals (e.g. 62.400), `{karat}` e.g. 22,
`{due}`/`{date}` e.g. 20 డిసెంబర్, `{amount}` e.g. ₹12,500. Numbers are always digits.

Review: Telugu (Sai), Kannada (friend). Mark any line that sounds unnatural and suggest the everyday wording.

Call order: language menu → PIN → intro + job → on-time question → (days → date read-back → sent) → labour question → closing.

## Before the job talk (language menu and PIN)

### menu_greet
_Greeting, English only._

- **English:** Namaste. This is the Har Gram Hisab practice call.
- **Hindi:** नमस्ते। यह हर ग्राम हिसाब की अभ्यास कॉल है।
- **Telugu:** నమస్కారం. ఇది హర్ గ్రామ్ హిసాబ్ అభ్యాస కాల్.
- **Kannada:** ನಮಸ್ಕಾರ. ಇದು ಹರ್ ಗ್ರಾಮ್ ಹಿಸಾಬ್ ಅಭ್ಯಾಸ ಕರೆ.

### menu_option
_Each option in its own language: 1 English, 2 Hindi, 3 Telugu, 4 Kannada._

- **English:** For English press 1.
- **Hindi:** हिंदी के लिए 2 दबाएँ।
- **Telugu:** తెలుగు కోసం 3 నొక్కండి.
- **Kannada:** ಕನ್ನಡಕ್ಕೆ 4 ಒತ್ತಿ.

### lang_chosen
_After a language is picked._

- **English:** Okay, we will talk in English.
- **Hindi:** ठीक है, हिंदी में बात करते हैं।
- **Telugu:** సరే, తెలుగులో మాట్లాడుదాం.
- **Kannada:** ಸರಿ, ಕನ್ನಡದಲ್ಲಿ ಮಾತಾಡೋಣ.

### enter_pin
_PIN request._

- **English:** Please press your four digit PIN, then the hash key.
- **Hindi:** अपना चार अंक का पिन डालिए, फिर हैश दबाइए।
- **Telugu:** మీ నాలుగు అంకెల పిన్ నొక్కి, ఆ తర్వాత హాష్ నొక్కండి.
- **Kannada:** ನಿಮ್ಮ ನಾಲ್ಕು ಅಂಕೆಗಳ ಪಿನ್ ಒತ್ತಿ, ನಂತರ ಹ್ಯಾಶ್ ಒತ್ತಿ.

### wrong_pin_1
_Wrong PIN, first time._

- **English:** That PIN is not right, please try again. You have one try left.
- **Hindi:** यह पिन सही नहीं है, दोबारा कोशिश कीजिए। आपके पास एक कोशिश बाकी है।
- **Telugu:** ఈ పిన్ సరైనది కాదు, దయచేసి మళ్ళీ ప్రయత్నించండి. మీకు ఇంకా ఒక ప్రయత్నం ఉంది.
- **Kannada:** ಈ ಪಿನ್ ಸರಿಯಾಗಿಲ್ಲ, ದಯವಿಟ್ಟು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ. ನಿಮಗೆ ಇನ್ನೂ ಒಂದು ಪ್ರಯತ್ನವಿದೆ.

### wrong_pin_2
_Wrong PIN, second time._

- **English:** That PIN is not right, please try again. You have two tries left.
- **Hindi:** यह पिन सही नहीं है, दोबारा कोशिश कीजिए। आपके पास दो कोशिशें बाकी हैं।
- **Telugu:** ఈ పిన్ సరైనది కాదు, దయచేసి మళ్ళీ ప్రయత్నించండి. మీకు ఇంకా రెండు ప్రయత్నాలు ఉన్నాయి.
- **Kannada:** ಈ ಪಿನ್ ಸರಿಯಾಗಿಲ್ಲ, ದಯವಿಟ್ಟು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ. ನಿಮಗೆ ಇನ್ನೂ ಎರಡು ಪ್ರಯತ್ನಗಳಿವೆ.

### goodbye
_No answer / PIN failed: call ends._

- **English:** We did not hear from you. Thank you, goodbye.
- **Hindi:** कोई जवाब नहीं मिला। धन्यवाद, नमस्ते।
- **Telugu:** మీ నుండి సమాధానం రాలేదు. ధన్యవాదాలు, నమస్కారం.
- **Kannada:** ನಿಮ್ಮಿಂದ ಉತ್ತರ ಬರಲಿಲ್ಲ. ಧನ್ಯವಾದಗಳು, ನಮಸ್ಕಾರ.

### filler
_Played when the AI takes longer than 1.2 s to understand._

- **English:** One moment.
- **Hindi:** एक सेकंड।
- **Telugu:** ఒక్క నిమిషం.
- **Kannada:** ಒಂದು ನಿಮಿಷ.

## During the call

### intro
_First line after the PIN._

- **English:** Hello. This is the Har Gram Hisab practice call about your job.
- **Hindi:** नमस्ते। यह हर ग्राम हिसाब की अभ्यास कॉल है, आपके काम के बारे में।
- **Telugu:** నమస్కారం. ఇది హర్ గ్రామ్ హిసాబ్ నుంచి మీ పని గురించి అభ్యాస కాల్.
- **Kannada:** ನಮಸ್ಕಾರ. ಇದು ಹರ್ ಗ್ರಾಮ್ ಹಿಸಾಬ್‌ನಿಂದ ನಿಮ್ಮ ಕೆಲಸದ ಬಗ್ಗೆ ಅಭ್ಯಾಸ ಕರೆ.

### job
_Reads the job from the record, right after the intro._

- **English:** Your job: {item}. Gold given: {weight} grams of {karat} carat. Due date: {due}.
- **Hindi:** आपका काम: {item}। दिया गया सोना: {weight} ग्राम, {karat} कैरेट। तारीख: {due}।
- **Telugu:** మీ పని: {item}. ఇచ్చిన బంగారం: {weight} గ్రాములు, {karat} క్యారెట్. ఇవ్వాల్సిన తేదీ: {due}.
- **Kannada:** ನಿಮ್ಮ ಕೆಲಸ: {item}. ಕೊಟ್ಟ ಚಿನ್ನ: {weight} ಗ್ರಾಂ, {karat} ಕ್ಯಾರೆಟ್. ಕೊಡಬೇಕಾದ ದಿನಾಂಕ: {due}.

### ask_ready
_On-time question._

- **English:** Will the work be ready by {due}?
- **Hindi:** क्या काम {due} तक पूरा हो जाएगा?
- **Telugu:** పని {due} లోపు అయిపోతుందా?
- **Kannada:** ಕೆಲಸ {due} ಒಳಗೆ ಮುಗಿಯುತ್ತಾ?

### ask_days
_He said it won't be on time (or needs time without a number)._

- **English:** How many more days do you need?
- **Hindi:** आपको और कितने दिन चाहिए?
- **Telugu:** ఇంకా ఎన్ని రోజులు కావాలి?
- **Kannada:** ಇನ್ನೂ ಎಷ್ಟು ದಿನ ಬೇಕು?

### ask_confirm_date
_Reads the new date back (due date + the days he asked for)._

- **English:** So the new date is {date}. Shall I send it to the owner?
- **Hindi:** तो नई तारीख {date}। मालिक को भेज दूँ?
- **Telugu:** అయితే కొత్త తేదీ {date}. యజమానికి పంపమంటారా?
- **Kannada:** ಹಾಗಾದ್ರೆ ಹೊಸ ದಿನಾಂಕ {date}. ಮಾಲೀಕರಿಗೆ ಕಳಿಸಲಾ?

### ask_labour
_Labour question: always asked before the call ends._

- **English:** Your labour charge for this job is {amount}. Is that right?
- **Hindi:** इस काम की आपकी मज़दूरी {amount} है। ठीक है?
- **Telugu:** ఈ పనికి మీ కూలి {amount}. సరేనా?
- **Kannada:** ಈ ಕೆಲಸಕ್ಕೆ ನಿಮ್ಮ ಕೂಲಿ {amount}. ಸರಿನಾ?

### date_sent
_He said yes to the read-back: the date request is sent; the due date does not change until the owner approves._

- **English:** Sent. The new date needs the owner's approval.
- **Hindi:** भेज दिया। नई तारीख पर मालिक की मंज़ूरी बाकी है।
- **Telugu:** పంపాను. కొత్త తేదీకి యజమాని ఒప్పుకోవాలి.
- **Kannada:** ಕಳಿಸಿದ್ದೇನೆ. ಹೊಸ ದಿನಾಂಕಕ್ಕೆ ಮಾಲೀಕರು ಒಪ್ಪಿಗೆ ಕೊಡಬೇಕು.

### not_saved
_The date request could not be saved (e.g. one is already waiting)._

- **English:** I couldn't save that. The owner will check it.
- **Hindi:** यह दर्ज नहीं हो पाया। मालिक देख लेंगे।
- **Telugu:** అది నమోదు చేయలేకపోయాను. యజమాని చూస్తారు.
- **Kannada:** ಅದನ್ನು ದಾಖಲಿಸಲು ಆಗಲಿಲ್ಲ. ಮಾಲೀಕರು ನೋಡ್ತಾರೆ.

### read_weight
_He asks how many grams were given._

- **English:** Gold given for this job: {weight} grams.
- **Hindi:** इस काम के लिए दिया गया सोना: {weight} ग्राम।
- **Telugu:** ఈ పనికి ఇచ్చిన బంగారం: {weight} గ్రాములు.
- **Kannada:** ಈ ಕೆಲಸಕ್ಕೆ ಕೊಟ್ಟ ಚಿನ್ನ: {weight} ಗ್ರಾಂ.

### read_fine_gold
_He asks about fine (pure) gold: gross x purity from the record._

- **English:** Fine gold in it: {fine} grams.
- **Hindi:** इसमें शुद्ध सोना: {fine} ग्राम।
- **Telugu:** అందులో మేలిమి బంగారం: {fine} గ్రాములు.
- **Kannada:** ಅದರಲ್ಲಿ ಶುದ್ಧ ಚಿನ್ನ: {fine} ಗ್ರಾಂ.

### read_due
_He asks the due date._

- **English:** The due date is {due}.
- **Hindi:** काम देने की तारीख {due} है।
- **Telugu:** ఇవ్వాల్సిన తేదీ {due}.
- **Kannada:** ಕೊಡಬೇಕಾದ ದಿನಾಂಕ {due}.

### read_labour
_He asks the labour charge._

- **English:** Your labour charge for this job is {amount}.
- **Hindi:** इस काम की आपकी मज़दूरी {amount} है।
- **Telugu:** ఈ పనికి మీ కూలి {amount}.
- **Kannada:** ಈ ಕೆಲಸಕ್ಕೆ ನಿಮ್ಮ ಕೂಲಿ {amount}.

### read_gold_held
_He asks how much gold he holds now._

- **English:** Gold with you now for this job: {weight} grams.
- **Hindi:** इस काम का {weight} ग्राम सोना अभी आपके पास है।
- **Telugu:** ఈ పనికి సంబంధించి ఇప్పుడు మీ దగ్గర {weight} గ్రాముల బంగారం ఉంది.
- **Kannada:** ಈ ಕೆಲಸದ {weight} ಗ್ರಾಂ ಚಿನ್ನ ಈಗ ನಿಮ್ಮ ಹತ್ತಿರ ಇದೆ.

### read_owed
_He asks how much money is due._

- **English:** The record shows {amount} outstanding for this job.
- **Hindi:** रिकॉर्ड में इस काम का {amount} बाकी है।
- **Telugu:** రికార్డు ప్రకారం ఈ పనికి {amount} బాకీ ఉంది.
- **Kannada:** ದಾಖಲೆ ಪ್ರಕಾರ ಈ ಕೆಲಸಕ್ಕೆ {amount} ಬಾಕಿ ಇದೆ.

### read_unsettled
_Money asked before settlement._

- **English:** The amount is fixed only at settlement.
- **Hindi:** रकम हिसाब होने पर ही तय होगी।
- **Telugu:** లెక్క తేలాకే మొత్తం ఖరారవుతుంది.
- **Kannada:** ಲೆಕ್ಕ ಮುಗಿದ ಮೇಲೆಯೇ ಮೊತ್ತ ಗೊತ್ತಾಗುತ್ತೆ.

### grams_noted
_He says the grams are wrong: recorded as a problem on the job._

- **English:** I've noted that you say the grams are wrong. The owner will check.
- **Hindi:** आपने कहा ग्राम गलत हैं, यह दर्ज कर लिया। मालिक देख लेंगे।
- **Telugu:** గ్రాములు తప్పు అని మీరు చెప్పింది నమోదు చేశాను. యజమాని చూస్తారు.
- **Kannada:** ಗ್ರಾಂ ತಪ್ಪು ಅಂತ ನೀವು ಹೇಳಿದ್ದನ್ನು ಬರೆದುಕೊಂಡಿದ್ದೇನೆ. ಮಾಲೀಕರು ನೋಡ್ತಾರೆ.

### labour_noted
_He says the labour charge is wrong: recorded as a problem._

- **English:** I've noted that you say the labour charge is wrong. The owner will check.
- **Hindi:** आपने कहा मज़दूरी गलत है, यह दर्ज कर लिया। मालिक देख लेंगे।
- **Telugu:** కూలి తప్పు అని మీరు చెప్పింది నమోదు చేశాను. యజమాని చూస్తారు.
- **Kannada:** ಕೂಲಿ ತಪ್ಪು ಅಂತ ನೀವು ಹೇಳಿದ್ದನ್ನು ಬರೆದುಕೊಂಡಿದ್ದೇನೆ. ಮಾಲೀಕರು ನೋಡ್ತಾರೆ.

### sorry
_Not understood; the open question follows._

- **English:** Sorry, I didn't catch that. Please say it again.
- **Hindi:** माफ़ कीजिए, मैं सुन नहीं पाया। फिर से बोलिए।
- **Telugu:** క్షమించండి, నాకు అర్థం కాలేదు. మళ్ళీ చెప్పండి.
- **Kannada:** ಕ್ಷಮಿಸಿ, ನನಗೆ ಅರ್ಥ ಆಗಲಿಲ್ಲ. ಮತ್ತೊಮ್ಮೆ ಹೇಳಿ.

### keypad
_Second unclear answer in a row (said once per call)._

- **English:** Or press 1 for yes, 2 for no.
- **Hindi:** या हाँ के लिए 1, नहीं के लिए 2 दबाइए।
- **Telugu:** లేదా అవునంటే 1, కాదంటే 2 నొక్కండి.
- **Kannada:** ಅಥವಾ ಹೌದು ಅಂದ್ರೆ 1, ಇಲ್ಲ ಅಂದ್ರೆ 2 ಒತ್ತಿ.

### lang_changed
_He asked for another language (said in the new language)._

- **English:** Okay, I'll speak English from now on.
- **Hindi:** ठीक है, अब से हिंदी में बात करूँगा।
- **Telugu:** సరే, ఇకపై తెలుగులో మాట్లాడతాను.
- **Kannada:** ಸರಿ, ಇನ್ನು ಮುಂದೆ ಕನ್ನಡದಲ್ಲಿ ಮಾತಾಡ್ತೀನಿ.

### closing
_Last line of the call. No promises about times._

- **English:** Thank you. I've noted it; the owner will confirm.
- **Hindi:** धन्यवाद। मैंने दर्ज कर लिया है; मालिक पक्का करेंगे।
- **Telugu:** ధన్యవాదాలు. నమోదు చేశాను; యజమాని ఖరారు చేస్తారు.
- **Kannada:** ಧನ್ಯವಾದಗಳು. ಬರೆದುಕೊಂಡಿದ್ದೇನೆ; ಮಾಲೀಕರು ಖಚಿತಪಡಿಸ್ತಾರೆ.

### no_jobs
_The worker has no open job (the call ends)._

- **English:** You have no open jobs right now. Thank you.
- **Hindi:** अभी आपके पास कोई चालू काम नहीं है। धन्यवाद।
- **Telugu:** ఇప్పుడు మీ దగ్గర నడుస్తున్న పని ఏదీ లేదు. ధన్యవాదాలు.
- **Kannada:** ಈಗ ನಿಮ್ಮ ಹತ್ರ ನಡೀತಿರೋ ಕೆಲಸ ಯಾವುದೂ ಇಲ್ಲ. ಧನ್ಯವಾದಗಳು.
