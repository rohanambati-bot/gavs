import type { Lang } from "@/lib/format";

type Step = readonly [headline: string, benefit: string, action: string];
type Copy = {
  steps: readonly Step[];
  label: string; next: string; back: string; skip: string; pause: string; resume: string; exit: string; restart: string;
  loading: string; locate: string; resumeHere: string; practiceDraft: string; practiceReturn: string;
  complete: string; partial: string; impact: string; continue: string; evidence: string; simulated: string; recall: Step;
  blocked: string; blockedBody: string; slowHandoff: string;
};

export const TOUR_COPY: Record<Lang, Copy> = {
  en: {
    steps: [
      ["Your gold book, at a glance", "See gold with karigars, open jobs and labour dues in one place.", "Look over your totals, then choose Next."],
      ["One parchi, shared by both", "Gold weight, wastage and labour start on the same record.", "Open the new job, load practice terms, review them and issue the parchi."],
      ["No new app to learn", "A familiar WhatsApp conversation can confirm a shared record.", "Confirm the latest parchi in the simulated chat."],
      ["Even a keypad phone works", "Basic keypad phones can reach the job record through a call.", "Open Calls and Keypad. Dial, press 3 for Telugu, confirm with 1, enter 2468# and press 1 for jobs."],
      ["Can one person decide everything?", "A karigar can block a deduction they disagree with.", "Record the return. Propose a labour deduction, then reject it as the karigar and send a reason."],
      ["Check the objection’s receipt", "The shared record shows when the karigar challenged the deduction.", "Check the prefilled receipt code and read the verification result."],
      ["A fairer way to work", "Both people can see and check what happened.", "Review the actions you completed in this practice."],
    ],
    label: "Guided practice", next: "Next", back: "Back", skip: "Skip", pause: "Pause", resume: "Resume guide", exit: "Exit", restart: "Restart",
    loading: "Waiting for this screen…", locate: "Find the highlighted control", resumeHere: "Return to this step", practiceDraft: "Load practice job", practiceReturn: "Load practice weights",
    complete: "You’ve experienced a new way to manage gold", partial: "Your practice recap", impact: "From handwritten slips to a record both people can use and verify.",
    continue: "Continue exploring", evidence: "View technical evidence", simulated: "Browser simulation · no live message or carrier call",
    recall: ["Same language, fresh PIN", "The phone remembers Telugu after the first call.", "Hang up, dial again, confirm your identity with 1 and enter 2468#."], blocked: "One rejection. Settlement blocked.", blockedBody: "The objection is saved and disputed terms cannot be finalized by one party.",
    slowHandoff: "Taking longer than usual, continue",
  },
  hi: {
    steps: [
      ["आपकी सोने की बही", "कारीगरों के पास सोना, खुले काम और बकाया मज़दूरी एक जगह देखें।", "कुल हिसाब देखकर आगे बढ़ें।"],
      ["एक पर्ची, दोनों के पास", "वज़न, घिसाई और मज़दूरी दोनों के लिए एक ही रिकॉर्ड में हैं।", "नया काम खोलें, अभ्यास की जानकारी भरें, जाँचें और पर्ची जारी करें।"],
      ["नया ऐप सीखने की ज़रूरत नहीं", "पहचानी हुई WhatsApp चैट से साझा पर्ची की पुष्टि करें।", "अभ्यास चैट में सबसे नई पर्ची की पुष्टि करें।"],
      ["कीपैड फ़ोन भी काफ़ी है", "साधारण फ़ोन से कॉल करके काम का हिसाब सुन सकते हैं।", "कॉल और कीपैड खोलें। नंबर मिलाएँ। तेलुगु के लिए 3, पहचान के लिए 1, फिर 2468# और काम के लिए 1 दबाएँ।"],
      ["क्या एक पक्ष तय कर सकता है?", "कारीगर अनुचित कटौती को रोक सकता है।", "वापसी दर्ज करें और मज़दूरी कटौती का प्रस्ताव दें। कारीगर की ओर से असहमति चुनें और कारण भेजें।"],
      ["आपत्ति की रसीद जाँचें", "साझा बही में कारीगर की आपत्ति दर्ज है।", "भरा हुआ कोड जाँचें और नतीजा देखें।"],
      ["काम का ज़्यादा न्यायपूर्ण तरीका", "दोनों पक्ष रिकॉर्ड देख और जाँच सकते हैं।", "अभ्यास में किए काम देखें।"],
    ],
    label: "निर्देशित अभ्यास", next: "आगे", back: "पीछे", skip: "छोड़ें", pause: "रोकें", resume: "अभ्यास जारी रखें", exit: "बाहर जाएँ", restart: "फिर शुरू करें",
    loading: "स्क्रीन खुल रही है…", locate: "दिखाया गया विकल्प खोजें", resumeHere: "इस कदम पर लौटें", practiceDraft: "अभ्यास का काम भरें", practiceReturn: "अभ्यास का वज़न भरें",
    complete: "आपने सोने का नया हिसाब आज़माया", partial: "आपके अभ्यास का सार", impact: "हाथ की पर्ची से ऐसा साझा हिसाब, जिसे दोनों इस्तेमाल और जाँच सकें।",
    continue: "ख़ुद आगे देखें", evidence: "तकनीकी प्रमाण देखें", simulated: "ब्राउज़र अभ्यास · असली संदेश या फ़ोन कॉल नहीं",
    recall: ["वही भाषा, नई पिन जाँच", "फ़ोन पिछली कॉल से तेलुगु याद रखता है।", "कॉल काटकर फिर मिलाएँ। पहचान के लिए 1 दबाएँ और 2468# डालें।"], blocked: "आपत्ति दर्ज। निपटारा रुका।",
    blockedBody: "आपत्ति सुरक्षित है। कोई एक पक्ष विवादित शर्तें लागू नहीं कर सकता।",
    slowHandoff: "सामान्य से ज़्यादा समय लग रहा है, आगे बढ़ें",
  },
  kn: {
    steps: [
      ["ನಿಮ್ಮ ಚಿನ್ನದ ಲೆಕ್ಕ ಒಂದೇ ಕಡೆ", "ಕಾರಿಗರ್ ಬಳಿ ಇರುವ ಚಿನ್ನ, ಕೆಲಸ ಮತ್ತು ಕೂಲಿ ಬಾಕಿಯನ್ನು ಒಟ್ಟಿಗೆ ನೋಡಿ.", "ಒಟ್ಟು ಲೆಕ್ಕ ನೋಡಿ ಮುಂದುವರಿಯಿರಿ."],
      ["ಒಂದೇ ಪರ್ಚಿ, ಇಬ್ಬರಿಗೂ", "ತೂಕ, ನಷ್ಟ ಮತ್ತು ಕೂಲಿ ಎರಡೂ ಕಡೆಯವರಿಗೆ ಒಂದೇ ದಾಖಲೆಯಲ್ಲಿರುತ್ತದೆ.", "ಹೊಸ ಕೆಲಸ ತೆರೆದು ಅಭ್ಯಾಸದ ವಿವರ ತುಂಬಿ. ಪರಿಶೀಲಿಸಿ ಪರ್ಚಿ ನೀಡಿ."],
      ["ಹೊಸ ಆ್ಯಪ್ ಕಲಿಯಬೇಕಿಲ್ಲ", "ಪರಿಚಿತ WhatsApp ಮಾತುಕತೆಯಲ್ಲೇ ಪರ್ಚಿಯನ್ನು ಒಪ್ಪಬಹುದು.", "ಅಭ್ಯಾಸದ ಚಾಟ್‌ನಲ್ಲಿ ಇತ್ತೀಚಿನ ಪರ್ಚಿಯನ್ನು ದೃಢಪಡಿಸಿ."],
      ["ಕೀಪ್ಯಾಡ್ ಫೋನ್ ಸಾಕು", "ಸಾಮಾನ್ಯ ಫೋನ್‌ನಿಂದ ಕರೆ ಮಾಡಿ ಕೆಲಸದ ವಿವರ ಕೇಳಬಹುದು.", "ಕರೆಗಳು ಮತ್ತು ಕೀಪ್ಯಾಡ್ ತೆರೆಯಿರಿ. ಕರೆ ಮಾಡಿ. ತೆಲುಗಿಗೆ 3, ಗುರುತಿಗೆ 1, ನಂತರ 2468# ಮತ್ತು ಕೆಲಸಕ್ಕೆ 1 ಒತ್ತಿ."],
      ["ಒಬ್ಬರೇ ನಿರ್ಧರಿಸಬಹುದೇ?", "ಒಪ್ಪದ ಕೂಲಿ ಕಡಿತವನ್ನು ಕಾರಿಗರ್ ತಡೆಯಬಹುದು.", "ವಾಪಸಾತಿ ದಾಖಲಿಸಿ. ಕೂಲಿ ಕಡಿತ ಸೂಚಿಸಿ. ಕಾರಿಗರ್ ಆಗಿ ಆಕ್ಷೇಪಿಸಿ ಕಾರಣ ಕಳುಹಿಸಿ."],
      ["ಆಕ್ಷೇಪದ ರಸೀದಿ ಪರಿಶೀಲಿಸಿ", "ಕಾರಿಗರ್ ಆಕ್ಷೇಪ ಹಂಚಿದ ಲೆಕ್ಕದಲ್ಲಿ ದಾಖಲಾಗಿದೆ.", "ತುಂಬಿದ ಕೋಡ್ ಪರಿಶೀಲಿಸಿ ಫಲಿತಾಂಶ ನೋಡಿ."],
      ["ನ್ಯಾಯವಾದ ಕೆಲಸದ ಕ್ರಮ", "ಇಬ್ಬರೂ ಲೆಕ್ಕವನ್ನು ನೋಡಿ ಪರಿಶೀಲಿಸಬಹುದು.", "ಅಭ್ಯಾಸದಲ್ಲಿ ಮಾಡಿದ ಕೆಲಸ ನೋಡಿ."],
    ],
    label: "ಮಾರ್ಗದರ್ಶಿತ ಅಭ್ಯಾಸ", next: "ಮುಂದೆ", back: "ಹಿಂದೆ", skip: "ಬಿಡಿ", pause: "ವಿರಾಮ", resume: "ಅಭ್ಯಾಸ ಮುಂದುವರಿಸಿ", exit: "ನಿರ್ಗಮಿಸಿ", restart: "ಮತ್ತೆ ಆರಂಭಿಸಿ",
    loading: "ತೆರೆ ತೆರೆಯುತ್ತಿದೆ…", locate: "ತೋರಿಸಿದ ನಿಯಂತ್ರಣ ಹುಡುಕಿ", resumeHere: "ಈ ಹಂತಕ್ಕೆ ಮರಳಿ", practiceDraft: "ಅಭ್ಯಾಸದ ಕೆಲಸ ತುಂಬಿ", practiceReturn: "ಅಭ್ಯಾಸದ ತೂಕ ತುಂಬಿ",
    complete: "ಚಿನ್ನದ ಲೆಕ್ಕದ ಹೊಸ ಕ್ರಮವನ್ನು ಅನುಭವಿಸಿದ್ದೀರಿ", partial: "ನಿಮ್ಮ ಅಭ್ಯಾಸದ ಸಾರಾಂಶ", impact: "ಕೈಬರಹದ ಪರ್ಚಿಯಿಂದ ಇಬ್ಬರೂ ಬಳಸಿ ಪರಿಶೀಲಿಸಬಹುದಾದ ಲೆಕ್ಕಕ್ಕೆ.",
    continue: "ಇನ್ನಷ್ಟು ನೋಡಿ", evidence: "ತಾಂತ್ರಿಕ ಪುರಾವೆ ನೋಡಿ", simulated: "ಬ್ರೌಸರ್ ಅಭ್ಯಾಸ · ನಿಜವಾದ ಸಂದೇಶ ಅಥವಾ ಕರೆ ಇಲ್ಲ",
    recall: ["ಅದೇ ಭಾಷೆಗೆ ಮತ್ತೊಮ್ಮೆ ಪಿನ್", "ಹಿಂದಿನ ಕರೆಯ ತೆಲುಗು ಫೋನ್‌ಗೆ ನೆನಪಿದೆ.", "ಕರೆ ಮುಗಿಸಿ ಮತ್ತೆ ಮಾಡಿ. ಗುರುತಿಗೆ 1 ಒತ್ತಿ 2468# ನಮೂದಿಸಿ."], blocked: "ಆಕ್ಷೇಪ ದಾಖಲು. ಇತ್ಯರ್ಥ ತಡೆ.",
    blockedBody: "ಆಕ್ಷೇಪ ಉಳಿಯುತ್ತದೆ. ಒಬ್ಬರೇ ವಿವಾದಿತ ಷರತ್ತು ಅಂತಿಮಗೊಳಿಸಲಾಗದು.",
    slowHandoff: "ಸಾಮಾನ್ಯಕ್ಕಿಂತ ಹೆಚ್ಚು ಸಮಯ ತೆಗೆದುಕೊಳ್ಳುತ್ತಿದೆ, ಮುಂದುವರಿಯಿರಿ",
  },
  te: {
    steps: [
      ["మీ బంగారం లెక్క ఒకేచోట", "కారీగర్ల వద్ద బంగారం, పనులు, కూలి బాకీ ఒకేచోట చూడండి.", "మొత్తాలను చూసి ముందుకు వెళ్లండి."],
      ["ఒకే పర్చీ, ఇద్దరికీ", "బరువు, తరుగు, కూలి ఒకే రికార్డులో ఉంటాయి.", "కొత్త పని తెరిచి అభ్యాస వివరాలు నింపండి. చూసి పర్చీ జారీ చేయండి."],
      ["కొత్త యాప్ నేర్చుకోనక్కర్లేదు", "పరిచయమైన WhatsApp సంభాషణలోనే పర్చీని నిర్ధారించవచ్చు.", "అభ్యాస చాట్‌లో తాజా పర్చీని నిర్ధారించండి."],
      ["కీప్యాడ్ ఫోన్ చాలు", "సాధారణ ఫోన్‌తో కాల్ చేసి పని వివరాలు వినవచ్చు.", "కాల్స్, కీప్యాడ్ తెరిచి కాల్ చేయండి. తెలుగుకు 3, గుర్తింపుకు 1, తర్వాత 2468# మరియు పనుల కోసం 1 నొక్కండి."],
      ["ఒకరే నిర్ణయించగలరా?", "కారీగర్ ఒప్పుకోని కూలి కోతను ఆపవచ్చు.", "తిరిగి ఇచ్చిన బరువు నమోదు చేసి కూలి కోత ప్రతిపాదించండి. కారీగర్‌గా తిరస్కరించి కారణం పంపండి."],
      ["అభ్యంతరం రసీదు తనిఖీ", "కారీగర్ అభ్యంతరం ఉమ్మడి లెక్కలో కనిపిస్తుంది.", "నింపిన రసీదు కోడ్ తనిఖీ చేసి ఫలితం చూడండి."],
      ["పనికి న్యాయమైన పద్ధతి", "ఇద్దరూ రికార్డును చూసి తనిఖీ చేయవచ్చు.", "అభ్యాసంలో పూర్తి చేసినవి చూడండి."],
    ],
    label: "మార్గదర్శక అభ్యాసం", next: "తదుపరి", back: "వెనక్కి", skip: "దాటవేయి", pause: "విరామం", resume: "అభ్యాసం కొనసాగించండి", exit: "నిష్క్రమించండి", restart: "మళ్లీ ప్రారంభించండి",
    loading: "తెర తెరుచుకుంటోంది…", locate: "చూపిన నియంత్రణను కనుగొనండి", resumeHere: "ఈ దశకు తిరిగి వెళ్లండి", practiceDraft: "అభ్యాస పనిని నింపండి", practiceReturn: "అభ్యాస బరువులు నింపండి",
    complete: "బంగారం లెక్కకు కొత్త పద్ధతిని చూశారు", partial: "మీ అభ్యాస సారాంశం", impact: "చేతిరాత పర్చీ నుంచి ఇద్దరూ వాడి తనిఖీ చేయగల ఉమ్మడి లెక్కకు.",
    continue: "ఇంకా చూడండి", evidence: "సాంకేతిక ఆధారం చూడండి", simulated: "బ్రౌజర్ అభ్యాసం · నిజమైన సందేశం లేదా ఫోన్ కాల్ లేదు",
    recall: ["అదే భాష, మళ్లీ పిన్", "గత కాల్‌లో ఎంచుకున్న తెలుగు గుర్తుంది.", "కాల్ ముగించి మళ్లీ చేయండి. గుర్తింపుకు 1 నొక్కి 2468# ఇవ్వండి."], blocked: "అభ్యంతరం నమోదైంది. పరిష్కారం ఆగింది.",
    blockedBody: "అభ్యంతరం రికార్డులో ఉంటుంది. వివాదాస్పద నిబంధనలను ఒకరు ఒంటరిగా అమలు చేయలేరు.",
    slowHandoff: "సాధారణం కంటే ఎక్కువ సమయం పడుతోంది, కొనసాగించండి",
  },
};
