"use client";

import { ChevronRight, PhoneCall, Share2, ShieldOff } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import useSWR, { useSWRConfig } from "swr";
import { CallScreen } from "@/components/karigar/call-screen";
import { ActiveJobs, DeadlineStrip, PastWork, RateCard, type PortalJob, type PortalRate } from "@/components/karigar/karigar-dashboard";
import { PublicHeader } from "@/components/karigar/public-header";
import { RoleSwitch } from "@/components/role-switch";
import { Button } from "@/components/ui/button";
import { Card, CopyButton, DemoRibbon, Money, Skeleton, Weight } from "@/components/ui/primitives";
import { QR } from "@/components/ui/qr";
import { StatusPill } from "@/components/ui/status";
import { api, errorText, fetcher, directStream } from "@/lib/api";
import { fmtDate, fmtDateTime, itemName, type Lang } from "@/lib/format";
import { usePreferLang, useT } from "@/lib/i18n";
import { useLive } from "@/lib/live";
import type { CallTurns, Dues, JobCard } from "@/lib/types";

const phoneLine = process.env.NEXT_PUBLIC_LYZR_HELPLINE_NUMBER ?? "";

type Home = {
  karigar: { id: string; name: string; name_local: string | null; language: Lang; calls_consent: boolean };
  shop: { name: string; name_local: string | null };
  jobs: PortalJob[];
  dues: Dues;
  rate?: PortalRate;
  /** His work with other jewellers, linked by his verified number. Each shop still sees only its own jobs. */
  other_shops?: { shop: { name: string; name_local: string | null }; jobs: (JobCard & { parchi_token: string })[]; dues: Dues }[];
  shares: { id: string; created_at: string; expires_at: string; active: boolean }[];
  keypad_number?: string | null;
  demo: boolean;
};

const W = {
  hi: { hello: "नमस्ते", owed: "आपका बाकी पैसा", holds: "आपके पास सोना", jobs: "आपके काम", record: "आपका काम का रिकॉर्ड",
    recordHint: "किसी नए जौहरी या लोन देने वाले को दिखाइए। सिर्फ़ कुल आँकड़े दिखते हैं — दुकान का नाम या रकम नहीं। लिंक 7 दिन चलता है।",
    share: "रिकॉर्ड का लिंक बनाएँ", off: "सारे लिंक बंद करें", active: "चालू लिंक", call: "हिसाब लाइन पर फ़ोन करें", guide: "फ़ोन पर इस्तेमाल करना सीखें",
    callHint: "पूछिए: मेरा कितना पैसा बाकी है?", credit: "कर्ज़ के लिए आवेदन करते समय यह रिकॉर्ड दिखाएँ।",
    other: "दूसरे जौहरियों के साथ आपका काम", owedThere: "बाकी" },
  en: { hello: "Namaste", owed: "Owed to you", holds: "Gold with you", jobs: "Your jobs", record: "Your work record",
    recordHint: "Show it to a new jeweller or a lender. It shows totals only — no shop names or amounts. Links last 7 days.",
    share: "Create a record link", off: "Switch all links off", active: "active links", call: "Call the ledger line", guide: "Call for help using the ledger",
    callHint: "Ask: how much is owed to me?", credit: "Use this record when you apply for credit.",
    other: "Your work with other jewellers", owedThere: "Owed" },
  kn: { hello: "ನಮಸ್ಕಾರ", owed: "ನಿಮಗೆ ಬರಬೇಕಾದ ಬಾಕಿ", holds: "ನಿಮ್ಮ ಬಳಿ ಇರುವ ಚಿನ್ನ", jobs: "ನಿಮ್ಮ ಕೆಲಸಗಳು", record: "ನಿಮ್ಮ ಕೆಲಸದ ದಾಖಲೆ",
    recordHint: "ಹೊಸ ಜ್ಯುವೆಲರ್ ಅಥವಾ ಸಾಲ ನೀಡುವವರಿಗೆ ತೋರಿಸಿ. ಒಟ್ಟು ಅಂಕಿಗಳು ಮಾತ್ರ ಕಾಣುತ್ತವೆ — ಅಂಗಡಿಯ ಹೆಸರು ಅಥವಾ ಮೊತ್ತ ಇಲ್ಲ. ಲಿಂಕ್ 7 ದಿನ ಇರುತ್ತದೆ.",
    share: "ದಾಖಲೆಯ ಲಿಂಕ್ ಮಾಡಿ", off: "ಎಲ್ಲಾ ಲಿಂಕ್‌ಗಳನ್ನು ಆಫ್ ಮಾಡಿ", active: "ಚಾಲ್ತಿಯಲ್ಲಿರುವ ಲಿಂಕ್‌ಗಳು", call: "ಲೆಕ್ಕದ ಲೈನ್‌ಗೆ ಕರೆ ಮಾಡಿ", guide: "ಲೆಕ್ಕ ಬಳಸಲು ಸಹಾಯಕ್ಕಾಗಿ ಕರೆ ಮಾಡಿ",
    callHint: "ಕೇಳಿ: ನನಗೆ ಎಷ್ಟು ಬಾಕಿ ಇದೆ?", credit: "ಸಾಲಕ್ಕೆ ಅರ್ಜಿ ಹಾಕುವಾಗ ಈ ದಾಖಲೆಯನ್ನು ಬಳಸಿ.",
    other: "ಬೇರೆ ಆಭರಣ ವ್ಯಾಪಾರಿಗಳೊಂದಿಗೆ ನಿಮ್ಮ ಕೆಲಸ", owedThere: "ಬಾಕಿ" },
  te: { hello: "నమస్కారం", owed: "మీకు రావలసిన బాకీ", holds: "మీ దగ్గర ఉన్న బంగారం", jobs: "మీ పనులు", record: "మీ పని రికార్డు",
    recordHint: "కొత్త జ్యువెలర్‌కు లేదా అప్పు ఇచ్చేవారికి చూపించండి. మొత్తం అంకెలు మాత్రమే కనిపిస్తాయి — దుకాణం పేరు, మొత్తం ఉండవు. లింక్ 7 రోజులు ఉంటుంది.",
    share: "రికార్డు లింక్ చేయండి", off: "అన్ని లింక్‌లు ఆపండి", active: "పనిచేస్తున్న లింక్‌లు", call: "లెక్కల లైన్‌కు ఫోన్ చేయండి", guide: "లెక్కలు వాడటంలో సహాయం కోసం ఫోన్ చేయండి",
    callHint: "అడగండి: నాకు ఎంత బాకీ ఉంది?", credit: "అప్పుకు దరఖాస్తు చేసేటప్పుడు ఈ రికార్డు వాడండి.",
    other: "ఇతర నగల వ్యాపారులతో మీ పని", owedThere: "బాకీ" },
};

export function KarigarHome() {
  const { token } = useParams<{ token: string }>();
  return <Portal key={token} token={token} />;
}

function Portal({ token }: { token: string }) {
  const { lang, t } = useT();
  const w = W[lang];
  const { data, error, mutate } = useSWR<Home>(`/api/k/${token}`, fetcher);
  const [portals, setPortals] = useState<string[]>([]);
  const [entered, setEntered] = useState("");
  const { mutate: cache } = useSWRConfig();
  const shopsPath = `/api/k/${token}/shops`;
  const combined = useSWR(portals.length ? [shopsPath, portals] as const : null,
    ([path, selected]) => api<Home>(path, { body: { portals: selected } }));
  usePreferLang(data?.karigar.language);
  useLive(directStream(`/api/stream/k/${token}`), () => { void mutate(); if (portals.length) void combined.mutate(); });
  const [link, setLink] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [call, setCall] = useState<{ id: string; token: string; opening: CallTurns } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  if (error) return <div className="min-h-dvh"><PublicHeader title="Har Gram Hisab" /><p className="p-8 text-center text-muted">{errorText(error)}</p></div>;
  if (!data) return <div className="mx-auto max-w-2xl space-y-4 p-4"><Skeleton className="h-12" /><Skeleton className="h-60" /></div>;

  const shop = lang === "hi" && data.shop.name_local ? data.shop.name_local : data.shop.name;
  const name = lang === "hi" && data.karigar.name_local ? data.karigar.name_local.split(" ")[0] : data.karigar.name;
  const keypadNumber = data.keypad_number?.replace(/[\s()-]/g, "") ?? "";
  const active = data.shares.filter((s) => s.active).length;
  // His totals cover every jeweller he works for, not only the shop whose link this is.
  const others = (portals.length ? combined.data : data)?.other_shops ?? [];
  const addLabel = { en: "Add another shop", hi: "दूसरी दुकान जोड़ें", kn: "ಇನ್ನೊಂದು ಅಂಗಡಿ ಸೇರಿಸಿ", te: "మరో దుకాణాన్ని జోడించండి" }[lang];
  const linkLabel = { en: "Your worker link from the other shop", hi: "दूसरी दुकान से मिला आपका निजी लिंक", kn: "ಇನ್ನೊಂದು ಅಂಗಡಿಯಿಂದ ಬಂದ ನಿಮ್ಮ ಖಾಸಗಿ ಲಿಂಕ್", te: "మరో దుకాణం నుంచి మీకు వచ్చిన వ్యక్తిగత లింక్" }[lang];
  const owedAll = data.dues.total_paise + others.reduce((n, o) => n + o.dues.total_paise, 0);
  const goldAll = data.dues.gold_held_mg + others.reduce((n, o) => n + o.dues.gold_held_mg, 0);

  async function addShop() {
    setBusy("add");
    setProblem(null);
    try {
      const url = new URL(entered.trim(), window.location.origin);
      const part = /^\/k\/([A-Za-z0-9_-]{32})\/?$/.exec(url.pathname)?.[1];
      if (!part || url.origin !== window.location.origin || part === token) {
        setProblem(linkLabel);
        return;
      }
      const selected = [...new Set([...portals, part])];
      const view = await api<Home>(shopsPath, { body: { portals: selected } });
      await cache([shopsPath, selected], view, { revalidate: false });
      setPortals(selected);
      setLink(null);
      setEntered("");
    } catch (e) { setProblem(errorText(e)); } finally { setBusy(null); }
  }

  async function share() {
    setBusy("share");
    try {
      const r = await api<{ url: string }>(`/api/k/${token}/record-share`, { body: { portals } });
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
      {data.demo && <RoleSwitch current="karigar" karigarId={data.karigar.id} />}
      <main className="mx-auto max-w-2xl space-y-5 px-4 pt-6">
        {data.demo && <DemoRibbon label={{ en: "Demo · simulated data", hi: "डेमो · नकली डेटा", kn: "ಡೆಮೊ · ನಕಲಿ ಡೇಟಾ", te: "డెమో · నకిలీ డేటా" }[lang]} />}
        <h1 className="font-display text-3xl font-semibold">{w.hello}, {name} {lang === "hi" ? "जी" : ""} 🙏</h1>
        {problem && <p role="alert" className="rounded-xl bg-bad-soft px-3 py-2 text-sm text-bad">{problem}</p>}

        <div className="grid grid-cols-2 gap-3">
          <Card className="p-4"><p className="text-sm text-muted">{w.owed}</p><Money paise={owedAll} className={`text-3xl ${owedAll > 0 ? "text-bahi" : "text-muted"}`} /></Card>
          <Card className="p-4"><p className="text-sm text-muted">{w.holds}</p><Weight mg={goldAll} size="lg" /></Card>
        </div>

        {data.karigar.calls_consent && /^\+[1-9]\d{6,14}$/.test(phoneLine) && (
          <a href={`tel:${phoneLine}`} className="flex items-center gap-3 rounded-xl border p-4 font-semibold">
            <PhoneCall aria-hidden /> {w.guide} · {phoneLine}
          </a>
        )}
        {data.karigar.calls_consent && /^\+[1-9]\d{6,14}$/.test(keypadNumber) && (
          <a href={`tel:${keypadNumber}`} className="flex items-center gap-3 rounded-xl bg-ok p-4 font-semibold text-white">
            <PhoneCall aria-hidden /> {t("phone.keypad")} · {keypadNumber}
          </a>
        )}
        {data.karigar.calls_consent && !keypadNumber && (
          <button onClick={dial} disabled={busy === "call"} className="flex w-full items-center gap-4 rounded-[var(--radius-card)] bg-ok p-4 text-left text-white shadow-lift disabled:opacity-70">
            <span className="flex size-12 items-center justify-center rounded-xl bg-white/15"><PhoneCall className="size-6" aria-hidden /></span>
            <span><span className="block text-lg font-semibold">{w.call}</span><span className="block text-sm text-white/80">{w.callHint}</span></span>
          </button>
        )}

        {others.length > 0 && <h2 className="font-display text-xl font-semibold">{w.jobs} · {shop}</h2>}
        <ActiveJobs jobs={data.jobs} lang={lang} onChange={() => { void mutate(); }} />
        <DeadlineStrip jobs={data.jobs} lang={lang} />
        <RateCard rate={data.rate ?? null} lang={lang} />
        <PastWork jobs={data.jobs} lang={lang} />

        {!data.demo && (
          <form className="space-y-2" onSubmit={(event) => { event.preventDefault(); void addShop(); }}>
            <label htmlFor="other-shop-link" className="block font-medium">{linkLabel}</label>
            <input id="other-shop-link" type="url" autoComplete="off" required value={entered}
              onChange={(event) => setEntered(event.target.value)} className="w-full rounded-xl border bg-card p-3" />
            <Button type="submit" disabled={busy !== null}>{addLabel}</Button>
          </form>
        )}
        {combined.error && <p role="alert">{errorText(combined.error)}</p>}
        {others.length > 0 && (
          <section className="space-y-3" data-tour="other-shops">
            <h2 className="font-display text-xl font-semibold">{w.other}</h2>
            {others.map((o) => {
              const name = lang === "hi" && o.shop.name_local ? o.shop.name_local : o.shop.name;
              return (
                <Card key={o.shop.name} className="space-y-3 p-4">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <h3 className="font-semibold">{name}</h3>
                    <p className="text-sm"><span className="text-muted">{w.owedThere} </span>
                      <Money paise={o.dues.total_paise} className={o.dues.total_paise > 0 ? "text-bahi" : "text-muted"} /></p>
                  </div>
                  <JobLinks jobs={o.jobs} lang={lang} />
                </Card>
              );
            })}
          </section>
        )}

        <Card className="space-y-3 p-5">
          <h2 className="font-display text-xl font-semibold">{w.record}</h2>
          <p className="text-sm text-muted">{w.recordHint}</p>
          <p className="text-sm font-semibold text-ink-soft">{w.credit}</p>
          {link && (
            <div className="flex flex-col items-center gap-3 rounded-2xl bg-paper-deep/50 p-4">
              <QR value={link} size={170} label={w.record} />
              <CopyButton text={link} label={{ en: "Copy link", hi: "लिंक कॉपी करें", kn: "ಲಿಂಕ್ ಕಾಪಿ ಮಾಡಿ", te: "లింక్ కాపీ చేయండి" }[lang]} done={{ en: "Copied", hi: "कॉपी हो गया", kn: "ಕಾಪಿ ಆಯಿತು", te: "కాపీ అయింది" }[lang]} />
            </div>
          )}
          <div className="flex flex-wrap gap-2">
            <Button icon={<Share2 className="size-4" />} loading={busy === "share"} disabled={busy !== null || Boolean(combined.error)} onClick={share}>{w.share}</Button>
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

function JobLinks({ jobs, lang }: { jobs: (JobCard & { parchi_token: string })[]; lang: Lang }) {
  return (
    <div className="space-y-2">
      {jobs.map((j) => (
        <Link key={j.id} href={`/p/${j.parchi_token}`} className="flex items-center gap-3 rounded-2xl border border-line bg-card px-4 py-3 hover:border-line-strong">
          <div className="min-w-0 flex-1">
            <p className="font-semibold">#{j.job_no} · {itemName(j.item, lang)}</p>
            <p className="text-sm text-muted">{fmtDate(j.due_date, lang)} · <Weight mg={j.issued_mg} size="sm" /></p>
          </div>
          <StatusPill status={j.status} size="sm" />
          <ChevronRight className="size-4 text-muted" aria-hidden />
        </Link>
      ))}
    </div>
  );
}
