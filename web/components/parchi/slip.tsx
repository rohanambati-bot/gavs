"use client";

import { Check, Hourglass, ShieldAlert, Square, Volume2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ReceiptCode, Weight } from "@/components/ui/primitives";
import { fmtDate, fmtDateTime, formatPaise, itemName, pct } from "@/lib/format";
import type { Lang } from "@/lib/format";

export type SlipData = {
  shopName: string;
  karigarName: string;
  jobNo: number;
  receiptId: string;
  item: string;
  karat: number;
  fineness: number;
  issuedMg: number;
  fineMg: number;
  topUps?: number[];
  wastageBp: number;
  labourPaise: number;
  dueDate: string;
  issuedAt: string | null;
  issueCode: string | null;
  confirmed: boolean;
  confirmedAt: string | null;
  confirmCode: string | null;
  disputed: boolean;
};

const L: Record<Lang, Record<string, string>> = {
  kn: { listen: "ಪರ್ಚಿ ಕೇಳಿ", stop: "ನಿಲ್ಲಿಸಿ", unavailable: "ಈ ಸಾಧನದಲ್ಲಿ ಧ್ವನಿ ಲಭ್ಯವಿಲ್ಲ.", grams: "ಗ್ರಾಂ", karat: "ಕ್ಯಾರೆಟ್", parchi: "ಡಿಜಿಟಲ್ ಪರ್ಚಿ", job: "ಕೆಲಸ", gold: "ಕೊಟ್ಟ ಚಿನ್ನ", purity: "ಶುದ್ಧತೆ", fine: "ಶುದ್ಧ ಚಿನ್ನ", wastage: "ಒಪ್ಪಿದ ವೇಸ್ಟೇಜ್",
    upto: "ಗರಿಷ್ಠ", labour: "ಕೂಲಿ", due: "ವಾಪಸ್ ಬರುವುದು", owner: "ಅಂಗಡಿ", karigar: "ಕಾರಿಗರ", issued: "ಕೊಟ್ಟಿದೆ", confirmed: "ದೃಢಪಡಿಸಿದ್ದಾರೆ",
    waiting: "ಕಾಯುತ್ತಿದೆ", disputed: "ಆಕ್ಷೇಪ", code: "ರಸೀದಿ ಕೋಡ್", topup: "ಹೆಚ್ಚುವರಿ ಚಿನ್ನ ಸೇರಿ" },
  te: { listen: "పర్చీ వినండి", stop: "ఆపండి", unavailable: "ఈ పరికరంలో వాయిస్ అందుబాటులో లేదు.", grams: "గ్రాములు", karat: "క్యారెట్లు", parchi: "డిజిటల్ పర్చీ", job: "పని", gold: "ఇచ్చిన బంగారం", purity: "స్వచ్ఛత", fine: "స్వచ్ఛమైన బంగారం", wastage: "ఒప్పుకున్న వేస్టేజ్",
    upto: "గరిష్టంగా", labour: "కూలీ", due: "తిరిగి రావడం", owner: "దుకాణం", karigar: "కారీగర్", issued: "ఇచ్చారు", confirmed: "ధృవీకరించారు",
    waiting: "ఎదురు చూస్తోంది", disputed: "అభ్యంతరం", code: "రసీదు కోడ్", topup: "అదనపు బంగారం కలిపి" },
  en: { listen: "Listen to this parchi", stop: "Stop reading", unavailable: "This device could not play the receipt audio.", grams: "grams", karat: "karat", parchi: "Digital parchi", job: "Job", gold: "Gold given", purity: "Purity", fine: "Fine gold", wastage: "Agreed wastage",
    upto: "up to", labour: "Labour", due: "Due back", owner: "Shop", karigar: "Karigar", issued: "Issued", confirmed: "Confirmed",
    waiting: "Waiting for him", disputed: "Disputed", code: "Receipt code", topup: "incl. top-up" },
  hi: { listen: "पर्ची सुनें", stop: "रोकें", unavailable: "इस उपकरण पर आवाज़ उपलब्ध नहीं है।", grams: "ग्राम", karat: "कैरेट", parchi: "डिजिटल पर्ची", job: "जॉब", gold: "दिया गया सोना", purity: "शुद्धता", fine: "शुद्ध सोना", wastage: "तय वेस्टेज",
    upto: "ज़्यादा से ज़्यादा", labour: "मज़दूरी", due: "वापसी", owner: "दुकान", karigar: "कारीगर", issued: "दिया", confirmed: "पक्का किया",
    waiting: "इंतज़ार", disputed: "आपत्ति", code: "रसीद कोड", topup: "और सोना मिलाकर" },
};

/** The paper slip they already use, now with two signatures. */
export function ParchiSlip({ d, lang, compact }: { d: SlipData; lang: Lang; compact?: boolean }) {
  const s = L[lang];
  const allowance = Math.round((d.issuedMg * d.wastageBp) / 10000);
  return (
    <article aria-label={s.parchi} className="perforated @container relative rounded-[1.25rem] border border-line bg-card shadow-card print-plain">
      <div className="ruled rounded-[1.25rem] px-5 pb-5 pt-6 sm:px-6">
        <header className="flex items-start justify-between gap-3 border-b border-dashed border-line-strong pb-4">
          <div className="min-w-0">
            <p className="text-[11px] font-bold uppercase tracking-[0.18em] text-gold">{s.parchi}</p>
            <h2 className="mt-1 truncate font-display text-[22px] font-semibold leading-tight">{d.shopName}</h2>
            <p className="mt-0.5 text-sm text-muted">{s.karigar}: <span className="font-semibold text-ink-soft">{d.karigarName}</span></p>
          </div>
          <div className="text-right">
            <p className="text-xs font-semibold text-muted">{s.job}</p>
            <p className="font-display text-2xl font-semibold num">#{d.jobNo}</p>
            <p className="font-mono text-[11px] text-faint">{d.receiptId}</p>
          </div>
        </header>

        {!compact && <ReadSlip d={d} lang={lang} key={`${d.issueCode}-${lang}`} />}
        <div className="grid gap-x-6 py-4 @lg:grid-cols-[auto_1fr]">
          <Row label={itemName(d.item, lang)} value={<Weight mg={d.issuedMg} size={compact ? "lg" : "xl"} />} big
            sub={d.topUps && d.topUps.length > 1 ? s.topup : undefined} />
          <div className="mt-3 space-y-1 @lg:mt-0">
            <Row label={s.purity} value={`${d.karat}K · ${d.fineness}`} />
            <Row label={s.fine} value={<Weight mg={d.fineMg} size="sm" />} />
            <Row label={s.wastage} value={<span className="num">{pct(d.wastageBp)} <span className="text-xs text-muted">({s.upto} {(allowance / 1000).toFixed(3)} g)</span></span>} />
            <Row label={s.labour} value={<span className="num">{formatPaise(d.labourPaise)}</span>} />
            <Row label={s.due} value={<strong className="font-semibold">{fmtDate(d.dueDate, lang, true)}</strong>} />
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 border-t border-dashed border-line-strong pt-4 @sm:grid-cols-2">
          <Seal who={s.owner} state="done" label={s.issued} at={d.issuedAt} code={d.issueCode} lang={lang} />
          <Seal who={s.karigar} state={d.disputed ? "disputed" : d.confirmed ? "done" : "waiting"}
            label={d.disputed ? s.disputed : d.confirmed ? s.confirmed : s.waiting} at={d.confirmedAt} code={d.confirmCode} lang={lang} />
        </div>
      </div>
    </article>
  );
}

function ReadSlip({ d, lang }: { d: SlipData; lang: Lang }) {
  const s = L[lang];
  const [speaking, setSpeaking] = useState(false);
  const [failed, setFailed] = useState(false);
  const active = useRef<SpeechSynthesisUtterance | null>(null);

  function stop() {
    active.current = null;
    window.speechSynthesis?.cancel();
    setSpeaking(false);
  }

  useEffect(() => () => {
    if (active.current) {
      active.current = null;
      window.speechSynthesis?.cancel();
    }
  }, []);

  function play() {
    setFailed(false);
    if (!window.speechSynthesis || !window.SpeechSynthesisUtterance) {
      setFailed(true);
      return;
    }
    const sentences = [
      `${d.shopName}. ${s.job} ${d.jobNo}. ${d.karigarName}. ${itemName(d.item, lang)}.`,
      `${s.gold} ${d.issuedMg / 1000} ${s.grams}. ${s.purity} ${d.karat} ${s.karat}.`,
      `${s.wastage} ${pct(d.wastageBp)}. ${s.labour} ${formatPaise(d.labourPaise, { exact: true })}.`,
      `${s.due} ${fmtDate(d.dueDate, lang, true)}. ${d.disputed ? s.disputed : d.confirmed ? s.confirmed : s.waiting}.`,
    ];
    function speakPart(index: number) {
      const utterance = new SpeechSynthesisUtterance(sentences[index]);
      active.current = utterance;
      utterance.lang = `${lang}-IN`;
      utterance.rate = 0.9;
      utterance.onend = () => {
        if (active.current !== utterance) return;
        if (index + 1 < sentences.length) speakPart(index + 1);
        else { active.current = null; setSpeaking(false); }
      };
      utterance.onerror = () => {
        if (active.current !== utterance) return;
        active.current = null;
        setSpeaking(false);
        setFailed(true);
      };
      window.speechSynthesis.speak(utterance);
    }
    window.speechSynthesis.cancel();
    setSpeaking(true);
    speakPart(0);
  }

  return (
    <div className="no-print mt-3">
      <button type="button" onClick={speaking ? stop : play} aria-pressed={speaking}
        className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-paper-deep px-3 font-semibold">
        {speaking ? <Square size={18} aria-hidden /> : <Volume2 size={20} aria-hidden />}
        {speaking ? s.stop : s.listen}
      </button>
      {failed && <p role="status" className="text-sm text-muted">{s.unavailable}</p>}
    </div>
  );
}

function Row({ label, value, big, sub }: { label: string; value: React.ReactNode; big?: boolean; sub?: string }) {
  if (big) {
    return (
      <div>
        <p className="text-sm font-semibold text-muted">{label}</p>
        <div className="mt-1 text-ink">{value}</div>
        {sub && <p className="text-xs text-muted">{sub}</p>}
      </div>
    );
  }
  return (
    <div className="flex items-baseline justify-between gap-3 text-[15px]">
      <span className="text-muted">{label}</span>
      <span className="text-right whitespace-nowrap text-ink">{value}</span>
    </div>
  );
}

function Seal({ who, state, label, at, code, lang }: {
  who: string; state: "done" | "waiting" | "disputed"; label: string; at: string | null; code: string | null; lang: Lang;
}) {
  const ring = state === "done" ? "border-ok text-ok" : state === "disputed" ? "border-bad text-bad" : "border-dashed border-line-strong text-faint";
  const Icon = state === "done" ? Check : state === "disputed" ? ShieldAlert : Hourglass;
  return (
    <div className="flex items-center gap-3" data-state={state}>
      <div key={state} className={`flex size-14 shrink-0 -rotate-6 items-center justify-center rounded-full border-[2.5px] ${ring} ${state !== "waiting" ? "animate-stamp" : ""}`}
        aria-hidden>
        <Icon className="size-6" strokeWidth={2.6} />
      </div>
      <div className="min-w-0">
        <p className="text-xs font-semibold uppercase tracking-wide text-muted">{who}</p>
        <p className={`font-semibold ${state === "done" ? "text-ok" : state === "disputed" ? "text-bad" : "text-faint"}`}>{label}</p>
        {at && <p className="text-xs text-muted">{fmtDateTime(at, lang)}</p>}
        {code && <div className="mt-1"><ReceiptCode code={code} size="sm" /></div>}
      </div>
    </div>
  );
}
