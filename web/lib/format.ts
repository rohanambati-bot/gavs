/**
 * Formatting that matches the backend exactly: weights are integer milligrams shown to three
 * decimals (as the scale shows), money is integer paise shown in Indian grouping (₹19,947).
 */

export type Lang = "en" | "hi" | "kn" | "te";
export const LANGS: Lang[] = ["en", "kn", "hi", "te"];
/** Each language written in its own script, for the switcher. */
export const LANG_NAMES: Record<Lang, string> = { en: "English", kn: "ಕನ್ನಡ", hi: "हिंदी", te: "తెలుగు" };

const TZ = "Asia/Kolkata";

export function formatMg(mg: number | null | undefined, opts: { unit?: boolean; signed?: boolean } = {}): string {
  if (mg === null || mg === undefined || Number.isNaN(mg)) return "—";
  const { unit = true, signed = false } = opts;
  const sign = mg < 0 ? "−" : signed && mg > 0 ? "+" : "";
  const abs = Math.abs(Math.trunc(mg));
  const whole = Math.floor(abs / 1000);
  const frac = String(abs % 1000).padStart(3, "0");
  return `${sign}${whole}.${frac}${unit ? " g" : ""}`;
}

export function indianGroup(n: number): string {
  const s = String(Math.trunc(Math.abs(n)));
  if (s.length <= 3) return s;
  const tail = s.slice(-3);
  let head = s.slice(0, -3);
  const groups: string[] = [];
  while (head.length > 2) {
    groups.unshift(head.slice(-2));
    head = head.slice(0, -2);
  }
  if (head) groups.unshift(head);
  return `${groups.join(",")},${tail}`;
}

/** Round half away from zero, like the backend's div_round_half_up. */
function roundHalfUp(n: number, d: number): number {
  const q = Math.floor(Math.abs(n) / d);
  const r = Math.abs(n) % d;
  const v = r * 2 >= d ? q + 1 : q;
  return n < 0 ? -v : v;
}

export function formatPaise(paise: number | null | undefined, opts: { exact?: boolean } = {}): string {
  if (paise === null || paise === undefined || Number.isNaN(paise)) return "—";
  const sign = paise < 0 ? "−" : "";
  const p = Math.abs(Math.trunc(paise));
  if (opts.exact) {
    return `${sign}₹${indianGroup(Math.floor(p / 100))}.${String(p % 100).padStart(2, "0")}`;
  }
  return `${sign}₹${indianGroup(roundHalfUp(p, 100))}`;
}

export function formatRate(paisePerG: number): string {
  const exact = paisePerG % 100 !== 0;
  return `${formatPaise(paisePerG, { exact })}/g`;
}

export function pct(bp: number): string {
  const whole = Math.floor(bp / 100);
  const frac = bp % 100;
  return frac === 0 ? `${whole}%` : `${whole}.${String(frac).padStart(2, "0").replace(/0$/, "")}%`;
}

/** "62.4" -> 62400, null when it is not a weight a scale could show. */
export function gramsToMg(text: string): number | null {
  const t = text.trim().replace(/,/g, "").replace(/[०-९]/g, (d) => String("०१२३४५६७८९".indexOf(d)));
  if (!/^\d{1,5}(\.\d{0,3})?$/.test(t)) return null;
  const [w, f = ""] = t.split(".");
  return Number(w) * 1000 + Number(f.padEnd(3, "0"));
}

export function isGrams(text: string, { allowZero = true } = {}): boolean {
  const mg = gramsToMg(text);
  return mg !== null && (allowZero || mg > 0);
}

const MONTHS: Record<Lang, string[]> = {
  en: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
  hi: ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"],
  kn: ["ಜನವರಿ", "ಫೆಬ್ರವರಿ", "ಮಾರ್ಚ್", "ಏಪ್ರಿಲ್", "ಮೇ", "ಜೂನ್", "ಜುಲೈ", "ಆಗಸ್ಟ್", "ಸೆಪ್ಟೆಂಬರ್", "ಅಕ್ಟೋಬರ್", "ನವೆಂಬರ್", "ಡಿಸೆಂಬರ್"],
  te: ["జనవరి", "ఫిబ్రవరి", "మార్చి", "ఏప్రిల్", "మే", "జూన్", "జులై", "ఆగస్టు", "సెప్టెంబర్", "అక్టోబర్", "నవంబర్", "డిసెంబర్"],
};
const DAYS: Record<Lang, string[]> = {
  en: ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
  hi: ["रवि", "सोम", "मंगल", "बुध", "गुरु", "शुक्र", "शनि"],
  kn: ["ಭಾನು", "ಸೋಮ", "ಮಂಗಳ", "ಬುಧ", "ಗುರು", "ಶುಕ್ರ", "ಶನಿ"],
  te: ["ఆది", "సోమ", "మంగళ", "బుధ", "గురు", "శుక్ర", "శని"],
};

/** A calendar date ("2026-12-05") in words: "5 Dec" or "5 दिसंबर". */
export function fmtDate(iso: string | null | undefined, lang: Lang = "en", withDay = false): string {
  if (!iso) return "—";
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  const date = new Date(Date.UTC(y, m - 1, d));
  const base = `${d} ${MONTHS[lang][m - 1]}`;
  return withDay ? `${DAYS[lang][date.getUTCDay()]}, ${base}` : base;
}

export function fmtDateYear(iso: string | null | undefined, lang: Lang = "en"): string {
  if (!iso) return "—";
  return `${fmtDate(iso, lang)} ${iso.slice(0, 4)}`;
}

function istParts(isoUtc: string) {
  const d = new Date(isoUtc);
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: TZ, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
    hour12: false,
  }).formatToParts(d);
  const get = (t: string) => parts.find((p) => p.type === t)?.value ?? "";
  return { date: `${get("year")}-${get("month")}-${get("day")}`, hour: Number(get("hour")), minute: get("minute") };
}

/** A UTC timestamp as Indian time: "10:42 am". */
export function fmtTime(isoUtc: string | null | undefined): string {
  if (!isoUtc) return "—";
  const { hour, minute } = istParts(isoUtc);
  const h12 = hour % 12 === 0 ? 12 : hour % 12;
  return `${h12}:${minute} ${hour < 12 ? "am" : "pm"}`;
}

export function fmtDateTime(isoUtc: string | null | undefined, lang: Lang = "en"): string {
  if (!isoUtc) return "—";
  return `${fmtDate(istParts(isoUtc).date, lang)}, ${fmtTime(isoUtc)}`;
}

export function istDate(isoUtc: string): string {
  return istParts(isoUtc).date;
}

export function daysBetween(fromIso: string, toIso: string): number {
  const a = Date.UTC(+fromIso.slice(0, 4), +fromIso.slice(5, 7) - 1, +fromIso.slice(8, 10));
  const b = Date.UTC(+toIso.slice(0, 4), +toIso.slice(5, 7) - 1, +toIso.slice(8, 10));
  return Math.round((b - a) / 86_400_000);
}

export function dueLabel(dueIso: string, todayIso: string, lang: Lang = "en"): string {
  const n = daysBetween(todayIso, dueIso);
  if (lang === "hi") {
    if (n === 0) return "आज";
    if (n === 1) return "कल";
    if (n < 0) return `${-n} दिन देर`;
    return `${n} दिन में`;
  }
  if (lang === "kn") {
    if (n === 0) return "ಇಂದು";
    if (n === 1) return "ನಾಳೆ";
    if (n < 0) return `${-n} ದಿನ ತಡ`;
    return `${n} ದಿನದಲ್ಲಿ`;
  }
  if (lang === "te") {
    if (n === 0) return "ఈ రోజు";
    if (n === 1) return "రేపు";
    if (n < 0) return `${-n} రోజులు ఆలస్యం`;
    return `${n} రోజుల్లో`;
  }
  if (n === 0) return "today";
  if (n === 1) return "tomorrow";
  if (n < 0) return `${-n} day${n === -1 ? "" : "s"} late`;
  return `in ${n} days`;
}

export const ITEMS: Record<string, Record<Lang, string>> = {
  haar: { en: "Necklace", hi: "हार", kn: "ಹಾರ", te: "హారం" },
  kangan: { en: "Bangle", hi: "कंगन", kn: "ಬಳೆ", te: "గాజు" },
  jhumka: { en: "Earrings", hi: "झुमका", kn: "ಜುಮುಕಿ", te: "జుంకా" },
  anguthi: { en: "Ring", hi: "अंगूठी", kn: "ಉಂಗುರ", te: "ఉంగరం" },
  chain: { en: "Chain", hi: "चेन", kn: "ಸರ", te: "గొలుసు" },
  mangalsutra: { en: "Mangalsutra", hi: "मंगलसूत्र", kn: "ಮಂಗಳಸೂತ್ರ", te: "మంగళసూత్రం" },
  payal: { en: "Anklet", hi: "पायल", kn: "ಕಾಲ್ಗೆಜ್ಜೆ", te: "పట్టీలు" },
  pendant: { en: "Pendant", hi: "पेंडेंट", kn: "ಪೆಂಡೆಂಟ್", te: "పెండెంట్" },
  bracelet: { en: "Bracelet", hi: "ब्रेसलेट", kn: "ಬ್ರೇಸ್ಲೆಟ್", te: "బ్రాస్‌లెట్" },
  nath: { en: "Nose ring", hi: "नथ", kn: "ಮೂಗುತಿ", te: "ముక్కుపుడక" },
  tops: { en: "Tops", hi: "टॉप्स", kn: "ಟಾಪ್ಸ್", te: "టాప్స్" },
};

export function itemName(item: string | null | undefined, lang: Lang = "en"): string {
  if (!item) return "—";
  return ITEMS[item]?.[lang] ?? item;
}

export const KARATS = [24, 23, 22, 21, 20, 18, 14, 10] as const;
export const FINENESS: Record<number, number> = { 24: 999, 23: 958, 22: 916, 21: 875, 20: 833, 18: 750, 14: 585, 10: 417 };

export function initials(name: string | null | undefined): string {
  if (!name) return "?";
  const parts = name.trim().split(/\s+/);
  return (parts[0][0] + (parts[1]?.[0] ?? "")).toUpperCase();
}

/** The demo seed uses undialable +999 numbers on purpose: show them as a demo number, not as a phone number. */
export function displayPhone(phone: string | null | undefined, demoLabel = "Demo number"): string {
  if (!phone) return "—";
  return phone.replace(/[\s-]/g, "").startsWith("+999") ? demoLabel : phone;
}

/** A local "2026-12-05T18:00" from the agent desk: the time alone when it is today, else the date and time. */
export function fmtLocal(at: string | null | undefined, todayIso: string, lang: Lang = "en"): string {
  if (!at) return "";
  const time = at.slice(11, 16);
  return at.slice(0, 10) === todayIso ? time : `${fmtDate(at.slice(0, 10), lang)} ${time}`;
}
