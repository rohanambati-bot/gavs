import type { Lang } from "./format";

type Scene = {
  label: string;
  title: string;
  body: string;
  frames: readonly (readonly [label: string, caption: string])[];
};

type StoryCopy = {
  title: string;
  intro: string;
  jeweller: string;
  jewellerView: string;
  karigar: string;
  karigarView: string;
  explore: string;
  chapters: string;
  back: string;
  next: string;
  captured: string;
  openCapture: string;
  tryNote: string;
  sample: string;
  scenes: readonly Scene[];
};

export const WHY_STORY = {
  en: {
    title: "One job. Two sides. One shared record.",
    intro: "A jeweller hands Ramesh 62.400 g of gold for a necklace. Follow the simulated job from the first parchi to an objection, a revised agreement and a receipt either person can check.",
    jeweller: "The jeweller",
    jewellerView: "Accounts for what went out, what came back and what the shop owes.",
    karigar: "Ramesh, the karigar",
    karigarView: "Checks the terms, asks for more time and can challenge a deduction.",
    explore: "Explore the seven chapters",
    chapters: "Story chapters",
    back: "Previous chapter",
    next: "Next chapter",
    captured: "Captured in the guided demo",
    openCapture: "Open full image",
    tryNote: "Try it yourself. Start a fresh practice shop and work through the job as both people.",
    sample: "Check a seeded demo receipt",
    scenes: [
      { label: "WhatsApp simulator", title: "The parchi reaches Ramesh", body: "After the jeweller issues the job, Ramesh sees the weight, purity, labour and due date in a browser WhatsApp simulator. He can confirm the terms or point out an error.",
        frames: [["The message", "The simulated thread has the parchi details and buttons to confirm or flag a problem. The private link is covered in this capture."]] },
      { label: "PIN keypad", title: "A familiar keypad protects job details", body: "Ramesh dials the browser helpline, picks a language and confirms his identity. The helpline checks his PIN before it reads out the job.",
        frames: [["First call", "The initial call offers English, Hindi, Telugu and Kannada before asking for identity and a PIN."]] },
      { label: "Telugu recall", title: "The next call starts in Telugu", body: "When Ramesh calls again, the helpline remembers his Telugu selection and still asks for his PIN. He can change the language from the keypad.",
        frames: [["Return call", "The returning call opens with a Telugu greeting and identity prompt."]] },
      { label: "Blocked deduction", title: "Ramesh’s objection stops the settlement", body: "The jeweller proposes deducting the excess from labour. Ramesh objects and the app blocks payment against that proposal. The jeweller then offers to absorb the difference. Ramesh must confirm those new terms, and his objection stays on record.",
        frames: [["Objection blocks", "The disputed proposal is blocked and the original payment terms stay in force."], ["Replacement offered", "The replacement puts the loss on the shop and shows Ramesh the full labour amount for approval."], ["Both approved", "Both sides agreed to the new terms. The earlier disputed proposal remains in history."]] },
      { label: "Human decisions around AI", title: "The assistant asks. The jeweller decides.", body: "Ramesh asks for two more days. The assistant reads the date back, then sends it for the jeweller’s decision. A spoken job draft also goes through the jeweller’s review before it is issued.",
        frames: [["Date read-back", "The browser assistant repeats the proposed date so Ramesh can confirm it."], ["Owner decision", "The requested date is pending until the jeweller makes a decision."]] },
      { label: "Gold reconciliation", title: "The scale gives both sides the same numbers", body: "Ramesh returns a 52.310 g piece, 2.940 g of scrap and 0.538 g of dust. The demo calculates 1.620 g beyond the agreed allowance. The jeweller and Ramesh can discuss that amount before agreeing how to settle.",
        frames: [["Loss calculation", "The loss check itemizes the return and agreed wastage, then shows the excess for discussion."]] },
      { label: "Receipt verification", title: "Each side can check the record", body: "Ramesh can look up a receipt code. The jeweller can verify the shop’s event history. The checks can reveal a changed record, and the earlier objection remains in that history.",
        frames: [["Receipt code", "The public receipt checker shows that the captured settlement entry matches the log and is intact."], ["Shop verification", "The shop verifies the integrity of its event history."]] },
    ],
  },
  hi: {
    title: "एक काम। दो पक्ष। एक साझा हिसाब।",
    intro: "जौहरी एक हार बनाने के लिए रमेश को 62.400 g सोना देता है। इस डेमो में पहली पर्ची से लेकर आपत्ति, नए समझौते और दोनों के लिए जाँचने योग्य रसीद तक का सफ़र देखें।",
    jeweller: "जौहरी",
    jewellerView: "दिए गए सोने, वापस आए सोने और दुकान की देनदारी का हिसाब रखता है।",
    karigar: "रमेश, कारीगर",
    karigarView: "शर्तें जाँचता है, ज़्यादा समय माँगता है और कटौती पर आपत्ति उठा सकता है।",
    explore: "सात अध्याय देखें",
    chapters: "कहानी के अध्याय",
    back: "पिछला अध्याय",
    next: "अगला अध्याय",
    captured: "निर्देशित डेमो से लिया गया दृश्य",
    openCapture: "पूरी तस्वीर खोलें",
    tryNote: "खुद आज़माएँ। नई अभ्यास दुकान खोलें और दोनों भूमिकाओं में काम पूरा करें।",
    sample: "डेमो की नमूना रसीद जाँचें",
    scenes: [
      { label: "WhatsApp सिम्युलेटर", title: "पर्ची रमेश तक पहुँचती है", body: "जौहरी काम जारी करता है। ब्राउज़र के WhatsApp सिम्युलेटर में रमेश वज़न, शुद्धता, मज़दूरी और तारीख़ देखता है। वह शर्तों की पुष्टि कर सकता है या गलती बता सकता है।",
        frames: [["संदेश", "डेमो संदेश में पर्ची का ब्योरा और पुष्टि या आपत्ति के बटन हैं। इस दृश्य में निजी लिंक ढका है।"]] },
      { label: "PIN वाला कीपैड", title: "परिचित कीपैड काम की जानकारी सुरक्षित रखता है", body: "रमेश ब्राउज़र की हेल्पलाइन पर कॉल करता है, भाषा चुनता है और पहचान की पुष्टि करता है। काम की जानकारी सुनाने से पहले हेल्पलाइन उसका PIN जाँचती है।",
        frames: [["पहली कॉल", "पहली कॉल अंग्रेज़ी, हिंदी, तेलुगु और कन्नड़ का विकल्प देती है। फिर पहचान और PIN माँगती है।"]] },
      { label: "तेलुगु याद रहती है", title: "अगली कॉल तेलुगु में शुरू होती है", body: "दोबारा कॉल करने पर हेल्पलाइन रमेश की चुनी तेलुगु याद रखती है और फिर भी PIN माँगती है। वह कीपैड से भाषा बदल सकता है।",
        frames: [["दोबारा कॉल", "अगली कॉल तेलुगु में अभिवादन और पहचान के सवाल से शुरू होती है।"]] },
      { label: "कटौती पर रोक", title: "रमेश की आपत्ति से निपटारा रुकता है", body: "जौहरी अतिरिक्त कमी को मज़दूरी से काटने का प्रस्ताव देता है। रमेश आपत्ति करता है और ऐप उस प्रस्ताव पर भुगतान रोक देता है। फिर जौहरी अंतर खुद उठाने की पेशकश करता है। रमेश को नई शर्तें मंज़ूर करनी पड़ती हैं और उसकी आपत्ति रिकॉर्ड में रहती है।",
        frames: [["आपत्ति से रोक", "विवादित प्रस्ताव रुक गया है और भुगतान की मूल शर्तें लागू हैं।"], ["नया प्रस्ताव", "नए प्रस्ताव में कमी दुकान उठाती है। रमेश को मंज़ूरी के लिए पूरी मज़दूरी दिखती है।"], ["दोनों की मंज़ूरी", "नई शर्तें दोनों ने मंज़ूर कीं। पिछला विवादित प्रस्ताव इतिहास में रहता है।"]] },
      { label: "AI के साथ इंसानी फ़ैसले", title: "सहायक पूछता है। जौहरी तय करता है।", body: "रमेश दो दिन और माँगता है। सहायक तारीख़ दोहराता है, फिर जौहरी के फ़ैसले के लिए भेजता है। बोलकर बनाया गया काम का मसौदा भी जारी करने से पहले जौहरी जाँचता है।",
        frames: [["तारीख़ दोहराई", "सहायक नई तारीख़ दोहराता है ताकि रमेश उसकी पुष्टि कर सके।"], ["मालिक का फ़ैसला", "माँगी गई तारीख़ जौहरी के फ़ैसले तक लंबित रहती है।"]] },
      { label: "सोने का मिलान", title: "तराज़ू का एक ही हिसाब दोनों के पास", body: "रमेश 52.310 g का हार, 2.940 g कतरन और 0.538 g बुरादा लौटाता है। डेमो तय छूट से 1.620 g ज़्यादा की कमी दिखाता है। निपटारा तय करने से पहले जौहरी और रमेश उस कमी पर बात कर सकते हैं।",
        frames: [["कमी की गणना", "कमी की जाँच में वापसी और तय छूट का ब्योरा है। अतिरिक्त कमी बातचीत के लिए दिखती है।"]] },
      { label: "रसीद की जाँच", title: "दोनों रिकॉर्ड जाँच सकते हैं", body: "रमेश रसीद कोड जाँच सकता है। जौहरी दुकान के इतिहास की जाँच कर सकता है। ये जाँच रिकॉर्ड में बदलाव दिखा सकती हैं और पिछली आपत्ति इतिहास में रहती है।",
        frames: [["रसीद कोड", "डेमो की निपटारे वाली रसीद बही की सही एंट्री से मिलती है।"], ["दुकान की जाँच", "दुकान अपने दर्ज इतिहास की अखंडता जाँचती है।"]] },
    ],
  },
  kn: {
    title: "ಒಂದು ಕೆಲಸ. ಎರಡು ಪಕ್ಷಗಳು. ಒಂದೇ ದಾಖಲೆ.",
    intro: "ಒಂದು ಹಾರ ಮಾಡಲು ಆಭರಣ ವ್ಯಾಪಾರಿ ರಮೇಶ್‌ಗೆ 62.400 g ಚಿನ್ನ ಕೊಡುತ್ತಾರೆ. ಡೆಮೊದಲ್ಲಿ ಮೊದಲ ಪರ್ಚಿಯಿಂದ ಆಕ್ಷೇಪಣೆ, ಹೊಸ ಒಪ್ಪಂದ ಮತ್ತು ಇಬ್ಬರೂ ಪರಿಶೀಲಿಸಬಹುದಾದ ರಸೀದಿಯವರೆಗೆ ನೋಡಿ.",
    jeweller: "ಆಭರಣ ವ್ಯಾಪಾರಿ",
    jewellerView: "ಕೊಟ್ಟ ಚಿನ್ನ, ವಾಪಸ್ ಬಂದ ಚಿನ್ನ ಮತ್ತು ಅಂಗಡಿ ಕೊಡಬೇಕಾದ ಹಣದ ಲೆಕ್ಕ ಇಡುತ್ತಾರೆ.",
    karigar: "ರಮೇಶ್, ಕಾರಿಗರ್",
    karigarView: "ಷರತ್ತುಗಳನ್ನು ನೋಡುತ್ತಾರೆ, ಹೆಚ್ಚು ಸಮಯ ಕೇಳುತ್ತಾರೆ ಮತ್ತು ಕಡಿತಕ್ಕೆ ಆಕ್ಷೇಪಿಸಬಹುದು.",
    explore: "ಏಳು ಅಧ್ಯಾಯಗಳನ್ನು ನೋಡಿ",
    chapters: "ಕಥೆಯ ಅಧ್ಯಾಯಗಳು",
    back: "ಹಿಂದಿನ ಅಧ್ಯಾಯ",
    next: "ಮುಂದಿನ ಅಧ್ಯಾಯ",
    captured: "ಮಾರ್ಗದರ್ಶಿತ ಡೆಮೊದ ದೃಶ್ಯ",
    openCapture: "ಪೂರ್ಣ ಚಿತ್ರ ತೆರೆಯಿರಿ",
    tryNote: "ನೀವೇ ಪ್ರಯತ್ನಿಸಿ. ಹೊಸ ಅಭ್ಯಾಸದ ಅಂಗಡಿ ತೆರೆದು ಇಬ್ಬರ ಪಾತ್ರಗಳಲ್ಲೂ ಕೆಲಸ ಮಾಡಿ.",
    sample: "ಡೆಮೊದ ಮಾದರಿ ರಸೀದಿ ಪರಿಶೀಲಿಸಿ",
    scenes: [
      { label: "WhatsApp ಸಿಮ್ಯುಲೇಟರ್", title: "ಪರ್ಚಿ ರಮೇಶ್‌ಗೆ ತಲುಪುತ್ತದೆ", body: "ವ್ಯಾಪಾರಿ ಕೆಲಸ ಕೊಟ್ಟಾಗ, ರಮೇಶ್ ಬ್ರೌಸರ್‌ನ WhatsApp ಸಿಮ್ಯುಲೇಟರ್‌ನಲ್ಲಿ ತೂಕ, ಶುದ್ಧತೆ, ಕೂಲಿ ಮತ್ತು ಕೊನೆಯ ದಿನ ನೋಡುತ್ತಾರೆ. ಷರತ್ತುಗಳನ್ನು ಒಪ್ಪಬಹುದು ಅಥವಾ ತಪ್ಪನ್ನು ತಿಳಿಸಬಹುದು.",
        frames: [["ಸಂದೇಶ", "ಸಂದೇಶದಲ್ಲಿ ಪರ್ಚಿಯ ವಿವರಗಳೂ ಒಪ್ಪಲು ಅಥವಾ ತಪ್ಪನ್ನು ತಿಳಿಸಲು ಬಟನ್‌ಗಳೂ ಇವೆ. ಈ ದೃಶ್ಯದಲ್ಲಿ ಖಾಸಗಿ ಕೊಂಡಿಯನ್ನು ಮುಚ್ಚಲಾಗಿದೆ."]] },
      { label: "PIN ಕೀಪ್ಯಾಡ್", title: "ಪರಿಚಿತ ಕೀಪ್ಯಾಡ್ ಕೆಲಸದ ವಿವರಗಳನ್ನು ಕಾಪಾಡುತ್ತದೆ", body: "ರಮೇಶ್ ಬ್ರೌಸರ್‌ನ ಸಹಾಯವಾಣಿಗೆ ಕರೆ ಮಾಡಿ ಭಾಷೆಯನ್ನು ಆಯ್ಕೆ ಮಾಡಿ ಗುರುತನ್ನು ಖಚಿತಪಡಿಸುತ್ತಾರೆ. ಕೆಲಸದ ವಿವರ ಹೇಳುವ ಮುನ್ನ ಸಹಾಯವಾಣಿ PIN ಪರಿಶೀಲಿಸುತ್ತದೆ.",
        frames: [["ಮೊದಲ ಕರೆ", "ಮೊದಲ ಕರೆ ಇಂಗ್ಲಿಷ್, ಹಿಂದಿ, ತೆಲುಗು ಮತ್ತು ಕನ್ನಡ ಆಯ್ಕೆಗಳನ್ನು ನೀಡುತ್ತದೆ. ನಂತರ ಗುರುತು ಮತ್ತು PIN ಕೇಳುತ್ತದೆ."]] },
      { label: "ತೆಲುಗು ಆಯ್ಕೆ ಉಳಿಯುತ್ತದೆ", title: "ಮುಂದಿನ ಕರೆ ತೆಲುಗಿನಲ್ಲಿ ಶುರುವಾಗುತ್ತದೆ", body: "ರಮೇಶ್ ಮತ್ತೊಮ್ಮೆ ಕರೆ ಮಾಡಿದಾಗ ಸಹಾಯವಾಣಿ ಅವರ ತೆಲುಗು ಆಯ್ಕೆಯನ್ನು ನೆನಪಿಟ್ಟುಕೊಂಡಿರುತ್ತದೆ ಮತ್ತು PIN ಕೇಳುತ್ತದೆ. ಕೀಪ್ಯಾಡ್ ಮೂಲಕ ಅವರು ಭಾಷೆ ಬದಲಾಯಿಸಬಹುದು.",
        frames: [["ಮತ್ತೊಂದು ಕರೆ", "ಮುಂದಿನ ಕರೆ ತೆಲುಗಿನ ಸ್ವಾಗತ ಮತ್ತು ಗುರುತಿನ ಪ್ರಶ್ನೆಯೊಂದಿಗೆ ಶುರುವಾಗುತ್ತದೆ."]] },
      { label: "ಕಡಿತಕ್ಕೆ ತಡೆ", title: "ರಮೇಶ್‌ರ ಆಕ್ಷೇಪಣೆ ಇತ್ಯರ್ಥವನ್ನು ತಡೆಯುತ್ತದೆ", body: "ಹೆಚ್ಚುವರಿ ಕೊರತೆಯನ್ನು ಕೂಲಿಯಿಂದ ಕಡಿತ ಮಾಡಲು ವ್ಯಾಪಾರಿ ಪ್ರಸ್ತಾಪಿಸುತ್ತಾರೆ. ರಮೇಶ್ ಆಕ್ಷೇಪಿಸಿದಾಗ ಆ ಪ್ರಸ್ತಾಪದ ಮೇಲೆ ಪಾವತಿಗೆ ತಡೆಯಾಗುತ್ತದೆ. ಅಂಗಡಿಯೇ ವ್ಯತ್ಯಾಸ ಭರಿಸುವ ಹೊಸ ಪ್ರಸ್ತಾಪಕ್ಕೆ ರಮೇಶ್‌ರ ಒಪ್ಪಿಗೆ ಬೇಕು. ಮೊದಲ ಆಕ್ಷೇಪಣೆ ದಾಖಲೆಯಲ್ಲೇ ಉಳಿಯುತ್ತದೆ.",
        frames: [["ಆಕ್ಷೇಪಣೆಯಿಂದ ತಡೆ", "ವಿವಾದಿತ ಪ್ರಸ್ತಾಪಕ್ಕೆ ತಡೆ ಬಿದ್ದಿದೆ. ಮೊದಲ ಪಾವತಿ ಷರತ್ತುಗಳು ಜಾರಿಯಲ್ಲಿವೆ."], ["ಹೊಸ ಪ್ರಸ್ತಾಪ", "ಹೊಸ ಷರತ್ತಿನಲ್ಲಿ ಅಂಗಡಿಯೇ ವ್ಯತ್ಯಾಸ ಭರಿಸುತ್ತದೆ. ರಮೇಶ್ ಒಪ್ಪಿಗೆಗಾಗಿ ಪೂರ್ಣ ಕೂಲಿಯನ್ನು ನೋಡುತ್ತಾರೆ."], ["ಇಬ್ಬರ ಒಪ್ಪಿಗೆ", "ಇಬ್ಬರೂ ಹೊಸ ಷರತ್ತುಗಳನ್ನು ಒಪ್ಪಿದ್ದಾರೆ. ಹಳೆಯ ವಿವಾದಿತ ಪ್ರಸ್ತಾಪ ದಾಖಲೆಯಲ್ಲೇ ಇದೆ."]] },
      { label: "AI ಸೇವೆ, ಜನರ ನಿರ್ಧಾರ", title: "ಸಹಾಯಕ ಕೇಳುತ್ತದೆ. ವ್ಯಾಪಾರಿ ನಿರ್ಧರಿಸುತ್ತಾರೆ.", body: "ರಮೇಶ್ ಇನ್ನೆರಡು ದಿನ ಕೇಳುತ್ತಾರೆ. ಸಹಾಯಕ ಹೊಸ ದಿನಾಂಕವನ್ನು ಮತ್ತೆ ಹೇಳಿ, ವ್ಯಾಪಾರಿಯ ನಿರ್ಧಾರಕ್ಕೆ ಕಳಿಸುತ್ತದೆ. ಮಾತಿನಿಂದ ತಯಾರಾದ ಕೆಲಸದ ಕರಡನ್ನೂ ವ್ಯಾಪಾರಿ ಪರಿಶೀಲಿಸಿ ನೀಡುತ್ತಾರೆ.",
        frames: [["ದಿನಾಂಕವನ್ನು ಮತ್ತೆ ಹೇಳುವುದು", "ಸಹಾಯಕ ಹೊಸ ದಿನಾಂಕವನ್ನು ಮತ್ತೆ ಹೇಳುತ್ತದೆ. ರಮೇಶ್ ಅದನ್ನು ಖಚಿತಪಡಿಸಬಹುದು."], ["ಮಾಲೀಕರ ನಿರ್ಧಾರ", "ಮಾಲೀಕರು ನಿರ್ಧರಿಸುವವರೆಗೆ ಕೇಳಿದ ದಿನಾಂಕ ಬಾಕಿ ಇರುತ್ತದೆ."]] },
      { label: "ಚಿನ್ನದ ಲೆಕ್ಕ", title: "ತೂಕದ ಲೆಕ್ಕ ಇಬ್ಬರಿಗೂ ಒಂದೇ", body: "ರಮೇಶ್ 52.310 g ಹಾರ, 2.940 g ಚೂರುಗಳು ಮತ್ತು 0.538 g ಧೂಳನ್ನು ಮರಳಿಸುತ್ತಾರೆ. ಒಪ್ಪಿದ ಮಿತಿಗಿಂತ 1.620 g ಹೆಚ್ಚು ಕೊರತೆ ಇದೆ ಎಂದು ಡೆಮೊ ತೋರಿಸುತ್ತದೆ. ಇತ್ಯರ್ಥ ನಿಗದಿಪಡಿಸುವ ಮುನ್ನ ವ್ಯಾಪಾರಿ ಮತ್ತು ರಮೇಶ್ ಈ ಬಗ್ಗೆ ಮಾತನಾಡಬಹುದು.",
        frames: [["ಕೊರತೆಯ ಲೆಕ್ಕ", "ವಾಪಸಾದ ಚಿನ್ನ ಮತ್ತು ಒಪ್ಪಿದ ಸವೆತದ ಲೆಕ್ಕದ ಜೊತೆಗೆ ಹೆಚ್ಚುವರಿ ಕೊರತೆ ಕಾಣುತ್ತದೆ."]] },
      { label: "ರಸೀದಿ ಪರಿಶೀಲನೆ", title: "ಇಬ್ಬರೂ ದಾಖಲೆ ಪರಿಶೀಲಿಸಬಹುದು", body: "ರಮೇಶ್ ರಸೀದಿ ಕೋಡ್ ಪರಿಶೀಲಿಸಬಹುದು. ವ್ಯಾಪಾರಿ ಅಂಗಡಿಯ ದಾಖಲೆಗಳ ಇತಿಹಾಸ ಪರಿಶೀಲಿಸಬಹುದು. ದಾಖಲೆ ಬದಲಾದರೆ ಈ ಪರಿಶೀಲನೆ ತೋರಿಸಬಹುದು. ಮೊದಲ ಆಕ್ಷೇಪಣೆ ಇತಿಹಾಸದಲ್ಲಿ ಉಳಿಯುತ್ತದೆ.",
        frames: [["ರಸೀದಿ ಕೋಡ್", "ಡೆಮೊದಲ್ಲಿ ಇತ್ಯರ್ಥದ ರಸೀದಿ ಅಂಗಡಿಯ ಬದಲಾಗದ ದಾಖಲೆಗೆ ಹೊಂದುತ್ತದೆ."], ["ಅಂಗಡಿಯ ಪರಿಶೀಲನೆ", "ಅಂಗಡಿಯ ದಾಖಲೆಗಳ ಇತಿಹಾಸದ ಸಮಗ್ರತೆಯನ್ನು ಪರಿಶೀಲಿಸಲಾಗುತ್ತದೆ."]] },
    ],
  },
  te: {
    title: "ఒక పని. రెండు పక్షాలు. ఒకే రికార్డు.",
    intro: "హారం చేయడానికి నగల వ్యాపారి రమేశ్‌కు 62.400 g బంగారం ఇస్తారు. అనుకరణలో మొదటి పర్చీ నుంచి అభ్యంతరం, సవరించిన ఒప్పందం, ఇద్దరూ తనిఖీ చేయగల రసీదు వరకు చూడండి.",
    jeweller: "నగల వ్యాపారి",
    jewellerView: "ఇచ్చిన బంగారం, తిరిగొచ్చిన బంగారం, దుకాణం ఇవ్వాల్సిన కూలీ లెక్క చూస్తారు.",
    karigar: "రమేశ్, కారీగర్",
    karigarView: "షరతులు చూసి, మరింత సమయం అడిగి, కూలీ కోతపై అభ్యంతరం చెప్పగలరు.",
    explore: "ఏడు అధ్యాయాలను చూడండి",
    chapters: "కథ అధ్యాయాలు",
    back: "మునుపటి అధ్యాయం",
    next: "తదుపరి అధ్యాయం",
    captured: "గైడెడ్ డెమోలో తీసిన దృశ్యం",
    openCapture: "పూర్తి చిత్రాన్ని తెరవండి",
    tryNote: "మీరే ప్రయత్నించండి. కొత్త అభ్యాస దుకాణం ప్రారంభించి రెండు పాత్రల్లో పనిని చూడండి.",
    sample: "డెమో నమూనా రసీదును తనిఖీ చేయండి",
    scenes: [
      { label: "WhatsApp సిమ్యులేటర్", title: "పర్చీ రమేశ్‌కు చేరుతుంది", body: "వ్యాపారి పని ఇచ్చాక, రమేశ్ బ్రౌజర్ WhatsApp సిమ్యులేటర్‌లో బరువు, స్వచ్ఛత, కూలీ, గడువు చూస్తారు. షరతులను అంగీకరించవచ్చు లేదా తప్పును తెలియజేయవచ్చు.",
        frames: [["సందేశం", "పర్చీ వివరాలు, అంగీకరించడానికి లేదా తప్పును తెలియజేయడానికి బటన్లు కనిపిస్తాయి. ఈ దృశ్యంలో ప్రైవేట్ లింక్ కప్పబడింది."]] },
      { label: "PIN కీప్యాడ్", title: "తెలిసిన కీప్యాడ్ పని వివరాలను కాపాడుతుంది", body: "రమేశ్ బ్రౌజర్ హెల్ప్‌లైన్‌కు కాల్ చేసి భాష ఎంచుకుని, తన గుర్తింపును నిర్ధారిస్తారు. హెల్ప్‌లైన్ PIN తనిఖీ చేసిన తర్వాత పని వివరాలు చెబుతుంది.",
        frames: [["మొదటి కాల్", "మొదటి కాల్ ఇంగ్లీష్, హిందీ, తెలుగు, కన్నడ ఎంపికలు ఇస్తుంది. తర్వాత గుర్తింపు, PIN అడుగుతుంది."]] },
      { label: "తెలుగు గుర్తుంటుంది", title: "తదుపరి కాల్ తెలుగులో మొదలవుతుంది", body: "రమేశ్ మళ్లీ కాల్ చేస్తే హెల్ప్‌లైన్ ఎంచుకున్న తెలుగును గుర్తుంచుకుని, PIN మళ్లీ అడుగుతుంది. కీప్యాడ్‌తో భాషను మార్చుకోవచ్చు.",
        frames: [["తదుపరి కాల్", "మళ్లీ కాల్ చేయగానే తెలుగులో పలకరించి, గుర్తింపును నిర్ధారించమంటుంది."]] },
      { label: "కూలీ కోతకు అడ్డుకట్ట", title: "రమేశ్ అభ్యంతరంతో సెటిల్‌మెంట్ ఆగుతుంది", body: "అదనపు తరుగును కూలీ నుంచి తీసేయాలని వ్యాపారి ప్రతిపాదిస్తారు. రమేశ్ అభ్యంతరం చెబితే ఆ ప్రతిపాదనపై చెల్లింపు ఆగుతుంది. తర్వాత తరుగును దుకాణమే భరించాలని వ్యాపారి సూచిస్తారు. రమేశ్ కొత్త షరతులను అంగీకరించాలి. తొలి అభ్యంతరం రికార్డులో ఉంటుంది.",
        frames: [["అభ్యంతరంతో ఆగింది", "వివాదాస్పద ప్రతిపాదన నిలిచింది. అసలు చెల్లింపు షరతులు అమలులో ఉన్నాయి."], ["కొత్త ప్రతిపాదన", "కొత్త షరతుల్లో లోటును దుకాణం భరిస్తుంది. ఆమోదం కోసం రమేశ్‌కు పూర్తి కూలీ కనిపిస్తుంది."], ["ఇద్దరి ఆమోదం", "కొత్త షరతులకు ఇద్దరూ అంగీకరించారు. తొలి అభ్యంతరం చరిత్రలో ఉంది."]] },
      { label: "AI సహాయం, మనుషుల నిర్ణయం", title: "సహాయకుడు అడుగుతాడు. వ్యాపారి నిర్ణయిస్తారు.", body: "రమేశ్ మరో రెండు రోజులు అడుగుతారు. సహాయకుడు తేదీని తిరిగి చెప్పి, వ్యాపారి నిర్ణయానికి పంపుతాడు. మాట్లాడి తయారు చేసిన పని ముసాయిదాను కూడా జారీ చేయకముందే వ్యాపారి సమీక్షిస్తారు.",
        frames: [["తేదీని తిరిగి చెప్పడం", "కొత్త తేదీని నిర్ధారించడానికి సహాయకుడు రమేశ్‌కు తిరిగి చెబుతాడు."], ["యజమాని నిర్ణయం", "వ్యాపారి నిర్ణయం తీసుకునే వరకు కొత్త తేదీ అభ్యర్థన పెండింగ్‌లో ఉంటుంది."]] },
      { label: "బంగారం లెక్క", title: "తూకం లెక్క ఇద్దరికీ ఒకటే", body: "రమేశ్ 52.310 g హారం, 2.940 g ముక్కలు, 0.538 g పొడిని తిరిగి ఇస్తారు. అంగీకరించిన తరుగుకంటే 1.620 g ఎక్కువని డెమో లెక్కిస్తుంది. సెటిల్‌మెంట్ నిర్ణయించే ముందు ఇద్దరూ ఆ పై తరుగుపై మాట్లాడుకోవచ్చు.",
        frames: [["తరుగు లెక్క", "తిరిగొచ్చిన బంగారం, ఒప్పుకున్న తరుగు వివరాలతో పాటు మాట్లాడుకోవాల్సిన అదనపు తరుగు కనిపిస్తుంది."]] },
      { label: "రసీదు తనిఖీ", title: "రికార్డును ఇద్దరూ తనిఖీ చేయవచ్చు", body: "రమేశ్ రసీదు కోడ్‌ను తనిఖీ చేయవచ్చు. నగల వ్యాపారి దుకాణం నమోదు చరిత్రను తనిఖీ చేయవచ్చు. రికార్డు మారితే ఈ తనిఖీలు చూపగలవు. తొలి అభ్యంతరం చరిత్రలో ఉంటుంది.",
        frames: [["రసీదు కోడ్", "డెమోలోని సెటిల్‌మెంట్ రసీదు మార్పులేని దుకాణపు నమోదుతో సరిపోతుంది."], ["దుకాణం తనిఖీ", "దుకాణపు నమోదు చరిత్ర సమగ్రతను తనిఖీ చేస్తారు."]] },
    ],
  },
} as const satisfies Record<Lang, StoryCopy>;
