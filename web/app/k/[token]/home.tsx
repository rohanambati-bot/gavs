"use client";

import { ChevronRight, PhoneCall, Share2, ShieldOff } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import useSWR from "swr";
import { CallScreen } from "@/components/karigar/call-screen";
import { PublicHeader } from "@/components/karigar/public-header";
import { Button } from "@/components/ui/button";
import { Card, CopyButton, DemoRibbon, Money, Skeleton, Weight } from "@/components/ui/primitives";
import { QR } from "@/components/ui/qr";
import { StatusPill } from "@/components/ui/status";
import { api, errorText, fetcher } from "@/lib/api";
import { fmtDate, fmtDateTime, itemName } from "@/lib/format";
import { usePreferLang, useT } from "@/lib/i18n";
import { useLive } from "@/lib/live";
import type { CallTurns, Dues, JobCard } from "@/lib/types";

type Home = {
  karigar: { name: string; name_local: string | null; language: "hi" | "en"; calls_consent: boolean };
  shop: { name: string; name_local: string | null };
  jobs: (JobCard & { parchi_token: string })[];
  dues: Dues;
  shares: { id: string; created_at: string; expires_at: string; active: boolean }[];
  demo: boolean;
};

const W = {
  hi: { hello: "नमस्ते", owed: "आपका बाकी पैसा", holds: "आपके पास सोना", jobs: "आपके काम", record: "आपका काम का रिकॉर्ड",
    recordHint: "किसी नए जौहरी या लोन देने वाले को दिखाइए। सिर्फ़ कुल आँकड़े दिखते हैं — दुकान का नाम या रकम नहीं। लिंक 7 दिन चलता है।",
    share: "रिकॉर्ड का लिंक बनाएँ", off: "सारे लिंक बंद करें", active: "चालू लिंक", call: "हिसाब लाइन पर फ़ोन करें",
    callHint: "पूछिए: मेरा कितना पैसा बाकी है?" },
  en: { hello: "Namaste", owed: "Owed to you", holds: "Gold with you", jobs: "Your jobs", record: "Your work record",
    recordHint: "Show it to a new jeweller or a lender. It shows totals only — no shop names or amounts. Links last 7 days.",
    share: "Create a record link", off: "Switch all links off", active: "active links", call: "Call the ledger line",
    callHint: "Ask: how much is owed to me?" },
  kn: { hello: "ನಮಸ್ಕಾರ", owed: "ನಿಮಗೆ ಬರಬೇಕಾದ ಬಾಕಿ", holds: "ನಿಮ್ಮ ಬಳಿ ಇರುವ ಚಿನ್ನ", jobs: "ನಿಮ್ಮ ಕೆಲಸಗಳು", record: "ನಿಮ್ಮ ಕೆಲಸದ ದಾಖಲೆ",
    recordHint: "ಹೊಸ ಜ್ಯುವೆಲರ್ ಅಥವಾ ಸಾಲ ನೀಡುವವರಿಗೆ ತೋರಿಸಿ. ಒಟ್ಟು ಅಂಕಿಗಳು ಮಾತ್ರ ಕಾಣುತ್ತವೆ — ಅಂಗಡಿಯ ಹೆಸರು ಅಥವಾ ಮೊತ್ತ ಇಲ್ಲ. ಲಿಂಕ್ 7 ದಿನ ಇರುತ್ತದೆ.",
    share: "ದಾಖಲೆಯ ಲಿಂಕ್ ಮಾಡಿ", off: "ಎಲ್ಲಾ ಲಿಂಕ್‌ಗಳನ್ನು ಆಫ್ ಮಾಡಿ", active: "ಚಾಲ್ತಿಯಲ್ಲಿರುವ ಲಿಂಕ್‌ಗಳು", call: "ಲೆಕ್ಕದ ಲೈನ್‌ಗೆ ಕರೆ ಮಾಡಿ",
    callHint: "ಕೇಳಿ: ನನಗೆ ಎಷ್ಟು ಬಾಕಿ ಇದೆ?" },
  te: { hello: "నమస్కారం", owed: "మీకు రావలసిన బాకీ", holds: "మీ దగ్గర ఉన్న బంగారం", jobs: "మీ పనులు", record: "మీ పని రికార్డు",
    recordHint: "కొత్త జ్యువెలర్‌కు లేదా అప్పు ఇచ్చేవారికి చూపించండి. మొత్తం అంకెలు మాత్రమే కనిపిస్తాయి — దుకాణం పేరు, మొత్తం ఉండవు. లింక్ 7 రోజులు ఉంటుంది.",
    share: "రికార్డు లింక్ చేయండి", off: "అన్ని లింక్‌లు ఆపండి", active: "పనిచేస్తున్న లింక్‌లు", call: "లెక్కల లైన్‌కు ఫోన్ చేయండి",
    callHint: "అడగండి: నాకు ఎంత బాకీ ఉంది?" },
};

export function KarigarHome() {
  const { token } = useParams<{ token: string }>();
  const { lang } = useT();
  const w = W[lang];
  const { data, error, mutate } = useSWR<Home>(`/api/k/${token}`, fetcher);
  usePreferLang(data?.karigar.language);
  useLive(`/api/stream/k/${token}`, () => mutate());
  const [link, setLink] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [call, setCall] = useState<{ id: string; token: string; opening: CallTurns } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  if (error) return <div className="min-h-dvh"><PublicHeader title="Har Gram Hisab" /><p className="p-8 text-center text-muted">{errorText(error)}</p></div>;
  if (!data) return <div className="mx-auto max-w-2xl space-y-4 p-4"><Skeleton className="h-12" /><Skeleton className="h-60" /></div>;

  const shop = lang === "hi" && data.shop.name_local ? data.shop.name_local : data.shop.name;
  const name = lang === "hi" && data.karigar.name_local ? data.karigar.name_local.split(" ")[0] : data.karigar.name;
  const active = data.shares.filter((s) => s.active).length;

  async function share() {
    setBusy("share");
    try {
      const r = await api<{ url: string }>(`/api/k/${token}/record-share`, { body: {} });
      setLink(r.url);
      mutate();
    } catch (e) { setProblem(errorText(e)); } finally { setBusy(null); }
  }
  async function unshare() {
    setBusy("off");
    try { await api(`/api/k/${token}/record-share`, { method: "DELETE" }); setLink(null); mutate(); }
    catch (e) { setProblem(errorText(e)); } finally { setBusy(null); }
  }
  async function dial() {
    setBusy("call");
    try {
      const r = await api<{ call_id: string; token: string; lines: string[]; ended: boolean }>(`/api/k/${token}/call-line`, { body: {} });
      setCall({ id: r.call_id, token: r.token, opening: { lines: r.lines, ended: r.ended, outcome: null, status: "in_progress", speech: false, lang } });
    } catch (e) { setProblem(errorText(e)); } finally { setBusy(null); }
  }

  return (
    <div className="min-h-dvh pb-16" lang={lang}>
      <PublicHeader title={shop} sub="Har Gram Hisab" />
      <main className="mx-auto max-w-2xl space-y-5 px-4 pt-6">
        {data.demo && <DemoRibbon label={{ en: "Demo · simulated data", hi: "डेमो · नकली डेटा", kn: "ಡೆಮೊ · ನಕಲಿ ಡೇಟಾ", te: "డెమో · నకిలీ డేటా" }[lang]} />}
        <h1 className="font-display text-3xl font-semibold">{w.hello}, {name} {lang === "hi" ? "जी" : ""} 🙏</h1>
        {problem && <p role="alert" className="rounded-xl bg-bad-soft px-3 py-2 text-sm text-bad">{problem}</p>}

        <div className="grid grid-cols-2 gap-3">
          <Card className="p-4"><p className="text-sm text-muted">{w.owed}</p><Money paise={data.dues.total_paise} className="text-3xl text-bahi" /></Card>
          <Card className="p-4"><p className="text-sm text-muted">{w.holds}</p><Weight mg={data.dues.gold_held_mg} size="lg" /></Card>
        </div>

        {data.karigar.calls_consent && (
          <button onClick={dial} disabled={busy === "call"} className="flex w-full items-center gap-4 rounded-[var(--radius-card)] bg-ok p-4 text-left text-white shadow-lift disabled:opacity-70">
            <span className="flex size-12 items-center justify-center rounded-xl bg-white/15"><PhoneCall className="size-6" aria-hidden /></span>
            <span><span className="block text-lg font-semibold">{w.call}</span><span className="block text-sm text-white/80">{w.callHint}</span></span>
          </button>
        )}

        <section>
          <h2 className="mb-2 font-display text-xl font-semibold">{w.jobs}</h2>
          <div className="space-y-2">
            {data.jobs.map((j) => (
              <Link key={j.id} href={`/p/${j.parchi_token}`} className="flex items-center gap-3 rounded-2xl border border-line bg-card px-4 py-3 hover:border-line-strong">
                <div className="min-w-0 flex-1">
                  <p className="font-semibold">#{j.job_no} · {itemName(j.item, lang)}</p>
                  <p className="text-sm text-muted">{fmtDate(j.due_date, lang)} · <Weight mg={j.issued_mg} size="sm" /></p>
                </div>
                <StatusPill status={j.status} size="sm" />
                <ChevronRight className="size-4 text-faint" aria-hidden />
              </Link>
            ))}
          </div>
        </section>

        <Card className="space-y-3 p-5">
          <h2 className="font-display text-xl font-semibold">{w.record}</h2>
          <p className="text-sm text-muted">{w.recordHint}</p>
          {link && (
            <div className="flex flex-col items-center gap-3 rounded-2xl bg-paper-deep/50 p-4">
              <QR value={link} size={170} label={w.record} />
              <CopyButton text={link} label={{ en: "Copy link", hi: "लिंक कॉपी करें", kn: "ಲಿಂಕ್ ಕಾಪಿ ಮಾಡಿ", te: "లింక్ కాపీ చేయండి" }[lang]} done={{ en: "Copied", hi: "कॉपी हो गया", kn: "ಕಾಪಿ ಆಯಿತು", te: "కాపీ అయింది" }[lang]} />
            </div>
          )}
          <div className="flex flex-wrap gap-2">
            <Button icon={<Share2 className="size-4" />} loading={busy === "share"} onClick={share}>{w.share}</Button>
            {active > 0 && <Button variant="danger" icon={<ShieldOff className="size-4" />} loading={busy === "off"} onClick={unshare}>{w.off}</Button>}
          </div>
          {active > 0 && <p className="text-xs text-muted">{active} {w.active} · {data.shares.filter((s) => s.active).map((s) => fmtDateTime(s.expires_at, lang)).join(", ")}</p>}
        </Card>
      </main>
      {call && (
        <div className="fixed inset-0 z-50 flex justify-center bg-black/60">
          <div className="h-dvh w-full max-w-md">
            <CallScreen callId={call.id} token={call.token} purpose="inbound" opening={call.opening} caller={shop} onEnded={() => { setCall(null); mutate(); }} />
          </div>
        </div>
      )}
    </div>
  );
}
