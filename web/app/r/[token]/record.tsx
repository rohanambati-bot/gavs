"use client";

import { BadgeCheck, Fingerprint } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import useSWR from "swr";
import { PublicHeader } from "@/components/karigar/public-header";
import { Card, DemoRibbon, ReceiptCode, Skeleton } from "@/components/ui/primitives";
import { errorText, fetcher } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { useT } from "@/lib/i18n";

type Rec = {
  name: string; jobs_completed: number; on_time_pct: number | null; wastage_vs_agreed_pct: number | null;
  months_active: number; first_month: string | null; receipt_codes: { code: string; month: string }[];
  fingerprint: string | null; fingerprint_seq: number | null; as_of: string; demo: boolean;
};

const W = {
  en: { title: "Verified work record", sub: "Only jobs both sides confirmed. Totals only — no shop names, gold values or amounts.",
    jobs: "Jobs completed", ontime: "On time", wastage: "Wastage vs agreed", months: "Months active", since: "since",
    codes: "Check any of these receipt codes against the log", fp: "Log fingerprint", asof: "As of",
    wastageNote: "100% means he used exactly the wastage both sides agreed." },
  hi: { title: "पक्का काम का रिकॉर्ड", sub: "सिर्फ़ वे काम जिन्हें दोनों ने पक्का किया। सिर्फ़ कुल आँकड़े — दुकान का नाम या रकम नहीं।",
    jobs: "पूरे किए काम", ontime: "समय पर", wastage: "तय वेस्टेज के मुकाबले", months: "महीनों से काम", since: "से",
    codes: "इनमें से कोई भी रसीद कोड बही से मिलाइए", fp: "बही फ़िंगरप्रिंट", asof: "तारीख",
    wastageNote: "100% का मतलब ठीक उतनी ही वेस्टेज जितनी दोनों ने तय की।" },
  kn: { title: "ಪರಿಶೀಲಿತ ಕೆಲಸದ ದಾಖಲೆ", sub: "ಇಬ್ಬರೂ ದೃಢಪಡಿಸಿದ ಕೆಲಸಗಳು ಮಾತ್ರ. ಒಟ್ಟು ಅಂಕಿಗಳು ಮಾತ್ರ — ಅಂಗಡಿಯ ಹೆಸರು, ಚಿನ್ನದ ಬೆಲೆ ಅಥವಾ ಮೊತ್ತ ಇಲ್ಲ.",
    jobs: "ಪೂರ್ಣಗೊಂಡ ಕೆಲಸಗಳು", ontime: "ಸಮಯಕ್ಕೆ", wastage: "ಒಪ್ಪಿದ ವೇಸ್ಟೇಜ್‌ಗೆ ಹೋಲಿಸಿದರೆ", months: "ಕೆಲಸ ಮಾಡಿದ ತಿಂಗಳುಗಳು", since: "ರಿಂದ",
    codes: "ಈ ಯಾವುದೇ ರಸೀದಿ ಕೋಡ್ ಅನ್ನು ದಾಖಲೆಯೊಂದಿಗೆ ಹೋಲಿಸಿ ನೋಡಿ", fp: "ದಾಖಲೆಯ ಫಿಂಗರ್‌ಪ್ರಿಂಟ್", asof: "ದಿನಾಂಕ",
    wastageNote: "100% ಎಂದರೆ ಇಬ್ಬರೂ ಒಪ್ಪಿದಷ್ಟೇ ವೇಸ್ಟೇಜ್." },
  te: { title: "ధృవీకరించిన పని రికార్డు", sub: "ఇద్దరూ ధృవీకరించిన పనులు మాత్రమే. మొత్తం అంకెలు మాత్రమే — దుకాణం పేరు, బంగారం విలువ, మొత్తాలు ఉండవు.",
    jobs: "పూర్తయిన పనులు", ontime: "సమయానికి", wastage: "అంగీకరించిన వేస్టేజ్‌తో పోలిస్తే", months: "పని చేసిన నెలలు", since: "నుండి",
    codes: "ఈ రసీదు కోడ్‌లలో ఏదైనా లాగ్‌తో సరిపోల్చి చూడండి", fp: "లాగ్ ఫింగర్‌ప్రింట్", asof: "తేదీ",
    wastageNote: "100% అంటే ఇద్దరూ అంగీకరించినంత వేస్టేజ్ మాత్రమే." },
};

export function RecordScreen() {
  const { token } = useParams<{ token: string }>();
  const { lang } = useT();
  const w = W[lang];
  const { data, error } = useSWR<Rec>(`/api/r/${token}`, fetcher);

  return (
    <div className="min-h-dvh pb-16" lang={lang}>
      <PublicHeader title={w.title} sub="Har Gram Hisab" />
      <main className="mx-auto max-w-2xl space-y-5 px-4 pt-6">
        {error ? <Card className="p-8 text-center text-muted">{errorText(error)}</Card> : !data ? <Skeleton className="h-80" /> : (
          <>
            {data.demo && <DemoRibbon label={{ en: "Demo · simulated data", hi: "डेमो · नकली डेटा", kn: "ಡೆಮೊ · ನಕಲಿ ಡೇಟಾ", te: "డెమో · నకిలీ డేటా" }[lang]} />}
            <div className="flex items-center gap-3">
              <BadgeCheck className="size-10 text-ok" aria-hidden />
              <div>
                <h1 className="font-display text-3xl font-semibold">{data.name}</h1>
                <p className="text-sm text-muted">{w.sub}</p>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <Big label={w.jobs} value={String(data.jobs_completed)} />
              <Big label={w.ontime} value={data.on_time_pct === null ? "—" : `${data.on_time_pct}%`} tone="ok" />
              <Big label={w.wastage} value={data.wastage_vs_agreed_pct === null ? "—" : `${data.wastage_vs_agreed_pct}%`} note={w.wastageNote} />
              <Big label={w.months} value={String(data.months_active)} note={data.first_month ? `${w.since} ${data.first_month}` : undefined} />
            </div>
            <Card className="space-y-3 p-5">
              <p className="font-semibold">{w.codes}</p>
              <div className="flex flex-wrap gap-2">
                {data.receipt_codes.map((c) => (
                  <Link key={c.code} href={`/check?code=${c.code}`} title={c.month}><ReceiptCode code={c.code} /></Link>
                ))}
              </div>
              {data.fingerprint && (
                <p className="flex flex-wrap items-center gap-2 border-t border-line pt-3 text-sm text-muted">
                  <Fingerprint className="size-4" aria-hidden /> {w.fp}: <ReceiptCode code={data.fingerprint} size="sm" /> · entry {data.fingerprint_seq} · {w.asof} {fmtDate(data.as_of, lang)}
                </p>
              )}
            </Card>
          </>
        )}
      </main>
    </div>
  );
}

function Big({ label, value, note, tone }: { label: string; value: string; note?: string; tone?: "ok" }) {
  return (
    <Card className="ruled p-4">
      <p className="text-sm font-semibold text-muted">{label}</p>
      <p className={`mt-1 num font-display text-4xl font-semibold ${tone === "ok" ? "text-ok" : "text-ink"}`}>{value}</p>
      {note && <p className="mt-1 text-xs text-muted">{note}</p>}
    </Card>
  );
}
