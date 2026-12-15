"use client";

import { SearchCheck, ShieldAlert, ShieldCheck } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { PublicHeader } from "@/components/karigar/public-header";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { Card } from "@/components/ui/primitives";
import { api, errorText } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { updatePracticeTour } from "@/lib/practice-tour";
import { useT } from "@/lib/i18n";

type Result = { valid_format: boolean; code?: string; matches: { shop: string; seq: number; type: string; date: string; intact: boolean }[]; sent_but_missing?: number };

const W = {
  en: { title: "Check a receipt code", sub: "Every WhatsApp message to a karigar ends with a code like 7F3A-91C2. Type one to see whether it still matches the shop's log.",
    check: "Check", bad: "That doesn't look like a receipt code. It has 8 letters and numbers, like 7F3A-91C2.",
    none: "No entry in any log matches this code.", missing: "This code was sent to a karigar, but no entry matches it any more: the record was rewritten.",
    intact: "Matches, and the entry is intact", changed: "Matches, but the entry was changed after it was recorded", entry: "Entry" },
  hi: { title: "रसीद कोड जाँचें", sub: "कारीगर को हर WhatsApp संदेश के आख़िर में 7F3A-91C2 जैसा कोड होता है। लिखिए और देखिए कि बही से अभी भी मिलता है या नहीं।",
    check: "जाँचें", bad: "यह रसीद कोड नहीं लगता। इसमें 8 अक्षर-अंक होते हैं, जैसे 7F3A-91C2।",
    none: "किसी बही में इस कोड की एंट्री नहीं है।", missing: "यह कोड कारीगर को भेजा गया था, पर अब कोई एंट्री इससे नहीं मिलती: रिकॉर्ड बदला गया है।",
    intact: "मिलता है, और एंट्री सही है", changed: "मिलता है, पर एंट्री बाद में बदली गई", entry: "एंट्री" },
  kn: { title: "ರಸೀದಿ ಕೋಡ್ ಪರಿಶೀಲಿಸಿ", sub: "ಕಾರಿಗರ್‌ಗೆ ಹೋಗುವ ಪ್ರತಿ WhatsApp ಸಂದೇಶದ ಕೊನೆಯಲ್ಲಿ 7F3A-91C2 ಮಾದರಿಯ ಕೋಡ್ ಇರುತ್ತದೆ. ಅದನ್ನು ಬರೆದರೆ ಅದು ಅಂಗಡಿಯ ದಾಖಲೆಯೊಂದಿಗೆ ಈಗಲೂ ಹೊಂದುತ್ತದೆಯೇ ಎಂದು ತಿಳಿಯುತ್ತದೆ.",
    check: "ಪರಿಶೀಲಿಸಿ", bad: "ಇದು ರಸೀದಿ ಕೋಡ್‌ನಂತೆ ಕಾಣುತ್ತಿಲ್ಲ. ಇದರಲ್ಲಿ 7F3A-91C2 ತರಹ 8 ಅಕ್ಷರ-ಅಂಕೆಗಳಿರುತ್ತವೆ.",
    none: "ಯಾವ ದಾಖಲೆಯಲ್ಲೂ ಈ ಕೋಡ್‌ಗೆ ಹೊಂದುವ ನಮೂದು ಇಲ್ಲ.", missing: "ಈ ಕೋಡ್ ಕಾರಿಗರ್‌ಗೆ ಕಳುಹಿಸಲಾಗಿತ್ತು, ಆದರೆ ಈಗ ಯಾವ ನಮೂದೂ ಹೊಂದುತ್ತಿಲ್ಲ: ದಾಖಲೆಯನ್ನು ಬದಲಾಯಿಸಲಾಗಿದೆ.",
    intact: "ಹೊಂದುತ್ತದೆ, ಮತ್ತು ನಮೂದು ಬದಲಾಗದೆ ಇದೆ", changed: "ಹೊಂದುತ್ತದೆ, ಆದರೆ ದಾಖಲಾದ ನಂತರ ನಮೂದನ್ನು ಬದಲಾಯಿಸಲಾಗಿದೆ", entry: "ನಮೂದು" },
  te: { title: "రసీదు కోడ్ తనిఖీ", sub: "కారీగర్‌కు వెళ్లే ప్రతి WhatsApp సందేశం చివర 7F3A-91C2 లాంటి కోడ్ ఉంటుంది. అది రాస్తే, అది ఇప్పటికీ దుకాణం లాగ్‌తో సరిపోతుందో లేదో తెలుస్తుంది.",
    check: "తనిఖీ చేయండి", bad: "ఇది రసీదు కోడ్‌లా లేదు. ఇందులో 7F3A-91C2 లాగా 8 అక్షరాలు, అంకెలు ఉంటాయి.",
    none: "ఏ లాగ్‌లోనూ ఈ కోడ్‌కు సరిపోయే నమోదు లేదు.", missing: "ఈ కోడ్ కారీగర్‌కు పంపబడింది, కానీ ఇప్పుడు ఏ నమోదూ సరిపోవడం లేదు: రికార్డు మార్చబడింది.",
    intact: "సరిపోతుంది, నమోదు మారలేదు", changed: "సరిపోతుంది, కానీ నమోదు చేసిన తర్వాత మార్చబడింది", entry: "నమోదు" },
};

export function CheckScreen() {
  const { lang } = useT();
  const w = W[lang];
  const params = useSearchParams();
  const initial = params.get("code") ?? "";
  const [code, setCode] = useState(initial || params.get("prefill") || "");
  const [res, setRes] = useState<Result | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function check(c = code, explicit = false) {
    if (!c.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const result = await api<Result>(`/api/check/${encodeURIComponent(c.trim())}`);
      setRes(result);
      if (explicit && result.code && result.matches.some(m => m.intact)) {
        updatePracticeTour(tour => tour.mode === "active" && tour.stage === 5 ? { ...tour, receipt: result.code } : tour);
      }
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  // eslint-disable-next-line react-hooks/exhaustive-deps, react-hooks/set-state-in-effect
  useEffect(() => { if (initial) check(initial); }, [initial]);

  return (
    <div className="min-h-dvh pb-16" lang={lang}>
      <PublicHeader title={w.title} sub="Har Gram Hisab" />
      <main className="mx-auto max-w-xl space-y-5 px-4 pt-6">
        <h1 className="sr-only">{w.title}</h1>
        <p className="text-muted">{w.sub}</p>
        <form data-tour="receipt-check" className="flex gap-2" onSubmit={(e) => { e.preventDefault(); check(code, true); }}>
          <Input value={code} onChange={(e) => setCode(e.target.value.toUpperCase().slice(0, 9))} placeholder="7F3A-91C2"
            aria-label={w.title} className="font-mono text-lg tracking-[0.15em]" autoCapitalize="characters" spellCheck={false} />
          <Button type="submit" size="lg" loading={busy} icon={<SearchCheck className="size-5" />}>{w.check}</Button>
        </form>
        {error && <p role="alert" className="rounded-xl bg-bad-soft px-3 py-2 text-sm text-bad">{error}</p>}
        {res && (
          <div data-tour="receipt-result" aria-live="polite" className="space-y-3 animate-rise">
            {!res.valid_format ? <Card className="p-4 text-ink-soft">{w.bad}</Card> : (
              <>
                {res.matches.map((m) => (
                  <Card key={`${m.shop}-${m.seq}`} className={`flex items-start gap-3 p-4 ${m.intact ? "border-ok/30" : "border-bad/40"}`}>
                    {m.intact ? <ShieldCheck className="size-7 shrink-0 text-ok" aria-hidden /> : <ShieldAlert className="size-7 shrink-0 text-bad" aria-hidden />}
                    <div>
                      <p className={`font-semibold ${m.intact ? "text-ok" : "text-bad"}`}>{m.intact ? w.intact : w.changed}</p>
                      <p className="text-sm text-muted">{m.shop} · {w.entry} {m.seq} · {m.type.replaceAll("_", " ")} · {fmtDate(m.date, lang)}</p>
                    </div>
                  </Card>
                ))}
                {(res.matches.length === 0 || (res.sent_but_missing ?? 0) > 0) && (
                  <Card className={`flex items-start gap-3 p-4 ${res.sent_but_missing ? "border-bad/40" : ""}`}>
                    <ShieldAlert className={`size-7 shrink-0 ${res.sent_but_missing ? "text-bad" : "text-faint"}`} aria-hidden />
                    <p className="font-medium text-ink-soft">{res.sent_but_missing ? w.missing : w.none}</p>
                  </Card>
                )}
              </>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
