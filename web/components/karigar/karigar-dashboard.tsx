"use client";

import { CalendarClock, Check, ChevronRight, MessageSquareWarning } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/field";
import { Card, Weight } from "@/components/ui/primitives";
import { StatusPill } from "@/components/ui/status";
import { api, errorText } from "@/lib/api";
import { fmtDate, formatRate, itemName, type Lang } from "@/lib/format";
import type { JobCard } from "@/lib/types";

export type PortalJob = JobCard & { parchi_token: string; version_seq: number };
export type PortalRate = { karat: number; paise_per_g: number; date: string; source: string } | null;

const C = {
  en: { active: "Active jobs", past: "Past work", none: "No active jobs right now.", noPast: "No finished jobs yet.",
    due: "Due", confirm: "It's correct", wrong: "Something's wrong", more: "More days", send: "Send", cancel: "Cancel",
    what: "What is wrong?", asked: "Request sent to the shop", confirmed: "Confirmed", reported: "Sent to the shop",
    days: (n: number) => `+${n} days`, calendar: "Deadlines, next 14 days", overdue: (n: number) => `${n} overdue`,
    rate: "Reference gold rate (22K)", rateNote: "Entered by the shop. Not a live market price.", open: "Open parchi",
    paid: "Paid", owedJob: "Labour" },
  hi: { active: "चालू काम", past: "पुराना काम", none: "अभी कोई चालू काम नहीं।", noPast: "अभी कोई पूरा काम नहीं।",
    due: "देना है", confirm: "सही है", wrong: "कुछ गलत है", more: "और दिन", send: "भेजें", cancel: "रहने दें",
    what: "क्या गलत है?", asked: "दुकान को अर्ज़ी भेज दी", confirmed: "पक्का हो गया", reported: "दुकान को भेज दिया",
    days: (n: number) => `+${n} दिन`, calendar: "अगले 14 दिन की तारीख़ें", overdue: (n: number) => `${n} देर से`,
    rate: "सोने का संदर्भ भाव (22K)", rateNote: "दुकान ने डाला है। यह बाज़ार का लाइव भाव नहीं है।", open: "पर्ची खोलें",
    paid: "भुगतान हो गया", owedJob: "मज़दूरी" },
  kn: { active: "ನಡೆಯುತ್ತಿರುವ ಕೆಲಸಗಳು", past: "ಹಿಂದಿನ ಕೆಲಸ", none: "ಈಗ ಯಾವ ಕೆಲಸವೂ ನಡೆಯುತ್ತಿಲ್ಲ.", noPast: "ಇನ್ನೂ ಮುಗಿದ ಕೆಲಸ ಇಲ್ಲ.",
    due: "ಕೊಡಬೇಕಾದ ದಿನ", confirm: "ಸರಿಯಾಗಿದೆ", wrong: "ಏನೋ ತಪ್ಪಾಗಿದೆ", more: "ಇನ್ನಷ್ಟು ದಿನ", send: "ಕಳುಹಿಸಿ", cancel: "ಬೇಡ",
    what: "ಏನು ತಪ್ಪಾಗಿದೆ?", asked: "ಅಂಗಡಿಗೆ ಕೇಳಿಕೆ ಕಳುಹಿಸಲಾಗಿದೆ", confirmed: "ದೃಢಪಡಿಸಲಾಗಿದೆ", reported: "ಅಂಗಡಿಗೆ ಕಳುಹಿಸಲಾಗಿದೆ",
    days: (n: number) => `+${n} ದಿನ`, calendar: "ಮುಂದಿನ 14 ದಿನಗಳ ಗಡುವು", overdue: (n: number) => `${n} ತಡವಾಗಿದೆ`,
    rate: "ಚಿನ್ನದ ಉಲ್ಲೇಖ ದರ (22K)", rateNote: "ಅಂಗಡಿಯವರು ಹಾಕಿದ್ದು. ಇದು ಮಾರುಕಟ್ಟೆಯ ಲೈವ್ ದರವಲ್ಲ.", open: "ಪರ್ಚಿ ತೆರೆಯಿರಿ",
    paid: "ಪಾವತಿಯಾಗಿದೆ", owedJob: "ಕೂಲಿ" },
  te: { active: "జరుగుతున్న పనులు", past: "పాత పని", none: "ఇప్పుడు జరుగుతున్న పని లేదు.", noPast: "ఇంకా పూర్తయిన పని లేదు.",
    due: "ఇవ్వాల్సిన రోజు", confirm: "సరిగ్గా ఉంది", wrong: "ఏదో తప్పుంది", more: "ఇంకా రోజులు", send: "పంపండి", cancel: "వద్దు",
    what: "ఏం తప్పుంది?", asked: "దుకాణానికి అడిగాం", confirmed: "ధృవీకరించారు", reported: "దుకాణానికి పంపాం",
    days: (n: number) => `+${n} రోజులు`, calendar: "తర్వాతి 14 రోజుల గడువులు", overdue: (n: number) => `${n} ఆలస్యం`,
    rate: "బంగారం సూచన ధర (22K)", rateNote: "దుకాణం నమోదు చేసింది. ఇది మార్కెట్ లైవ్ ధర కాదు.", open: "పర్చీ తెరవండి",
    paid: "చెల్లించారు", owedJob: "కూలీ" },
} as const;

const PAST = new Set(["settled", "paid"]);
export const isActive = (j: JobCard) => !PAST.has(j.status);

/** Today in India, as yyyy-mm-dd (the shop's dates are Indian dates). */
export function indiaToday(): string {
  return new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
}

function addDays(iso: string, n: number): string {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

export function RateCard({ rate, lang }: { rate: PortalRate; lang: Lang }) {
  if (!rate) return null;
  const c = C[lang];
  return (
    <Card className="p-4" data-testid="karigar-rate">
      <p className="text-sm text-muted">{c.rate}</p>
      <p className="num mt-1 text-2xl font-semibold">{formatRate(rate.paise_per_g)}</p>
      <p className="mt-1 text-sm text-muted">{rate.source} · {fmtDate(rate.date, lang)}</p>
      <p className="mt-1 text-xs text-faint">{c.rateNote}</p>
    </Card>
  );
}

export function DeadlineStrip({ jobs, lang }: { jobs: JobCard[]; lang: Lang }) {
  const c = C[lang];
  const today = indiaToday();
  const open = jobs.filter((j) => ["issued", "confirmed", "disputed"].includes(j.status));
  const late = open.filter((j) => j.due_date < today).length;
  const days = Array.from({ length: 14 }, (_, i) => addDays(today, i));
  const locale = { en: "en-IN", hi: "hi-IN", kn: "kn-IN", te: "te-IN" }[lang];
  return (
    <section aria-labelledby="deadline-title" data-testid="deadline-calendar">
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <h2 id="deadline-title" className="font-display text-xl font-semibold">{c.calendar}</h2>
        {late > 0 && <span className="rounded-full bg-bad-soft px-2 py-0.5 text-sm font-semibold text-bad">{c.overdue(late)}</span>}
      </div>
      <ol className="grid grid-cols-7 gap-1">
        {days.map((d) => {
          const due = open.filter((j) => j.due_date === d);
          const date = new Date(`${d}T00:00:00Z`);
          const label = `${fmtDate(d, lang)}${due.length ? ` · ${due.map((j) => itemName(j.item, lang)).join(", ")}` : ""}`;
          return (
            <li key={d} aria-label={label} title={label}
              className={`flex min-h-12 flex-col items-center justify-center rounded-lg border text-center ${due.length ? "border-gold bg-gold-soft font-semibold" : "border-line bg-card"} ${d === today ? "ring-2 ring-bahi" : ""}`}>
              <span className="text-[11px] text-muted">{date.toLocaleDateString(locale, { weekday: "narrow", timeZone: "UTC" })}</span>
              <span className="num text-sm">{date.getUTCDate()}</span>
              {due.length > 0 && <span className="num text-[11px] text-bahi">●{due.length > 1 ? due.length : ""}</span>}
            </li>
          );
        })}
      </ol>
    </section>
  );
}

export function ActiveJobs({ jobs, lang, onChange }: { jobs: PortalJob[]; lang: Lang; onChange: () => void }) {
  const c = C[lang];
  const active = jobs.filter(isActive).sort((a, b) => a.due_date.localeCompare(b.due_date));
  return (
    <section aria-labelledby="active-title" data-testid="karigar-active-jobs">
      <h2 id="active-title" className="mb-2 font-display text-xl font-semibold">{c.active}</h2>
      {active.length ? <div className="space-y-3">{active.map((j) => <ActiveJob key={j.id} job={j} lang={lang} onChange={onChange} />)}</div>
        : <p className="rounded-2xl border border-dashed border-line px-4 py-5 text-sm text-faint">{c.none}</p>}
    </section>
  );
}

function ActiveJob({ job, lang, onChange }: { job: PortalJob; lang: Lang; onChange: () => void }) {
  const c = C[lang];
  const [mode, setMode] = useState<null | "wrong" | "more">(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const late = job.due_date < indiaToday() && ["issued", "confirmed", "disputed"].includes(job.status);
  const canAct = ["issued", "confirmed", "disputed"].includes(job.status);

  async function send(path: string, body: object, done: string) {
    setBusy(true);
    setNote(null);
    try {
      await api(`/api/p/${job.parchi_token}/${path}`, { body, retry: true });
      setNote({ ok: true, text: done });
      setMode(null);
      setText("");
      onChange();
    } catch (e) { setNote({ ok: false, text: errorText(e) }); } finally { setBusy(false); }
  }

  return (
    <Card className="p-4" data-testid="karigar-job">
      <Link href={`/p/${job.parchi_token}`} className="flex items-start gap-3" aria-label={`${c.open} #${job.job_no}`}>
        <div className="min-w-0 flex-1">
          <p className="font-semibold">#{job.job_no} · {itemName(job.item, lang)} · {job.karat}K</p>
          <p className="mt-0.5 text-sm text-muted">
            <Weight mg={job.issued_mg} size="sm" /> · <span className={late ? "font-semibold text-bad" : ""}>{c.due} {fmtDate(job.due_date, lang)}</span>
          </p>
        </div>
        <StatusPill status={job.status} size="sm" />
        <ChevronRight className="mt-1 size-4 shrink-0 text-muted" aria-hidden />
      </Link>
      {canAct && (
        <div className="mt-3 flex flex-wrap gap-2">
          {job.status === "issued" && (
            <Button size="md" variant="ok" icon={<Check className="size-4" />} loading={busy && mode === null} disabled={busy}
              onClick={() => send("confirm", { version_seq: job.version_seq }, c.confirmed)}>{c.confirm}</Button>
          )}
          {job.status === "issued" && (
            <Button size="md" variant="secondary" icon={<MessageSquareWarning className="size-4 text-warn" />} disabled={busy}
              aria-expanded={mode === "wrong"} onClick={() => setMode(mode === "wrong" ? null : "wrong")}>{c.wrong}</Button>
          )}
          <Button size="md" variant="secondary" icon={<CalendarClock className="size-4" />} disabled={busy}
            aria-expanded={mode === "more"} onClick={() => setMode(mode === "more" ? null : "more")}>{c.more}</Button>
        </div>
      )}
      {mode === "more" && (
        <div className="mt-3 flex flex-wrap gap-2" role="group" aria-label={c.more}>
          {[1, 2, 3, 5, 7].map((n) => (
            <Button key={n} size="md" variant="gold" disabled={busy} onClick={() => send("more-days", { days: n }, c.asked)}>{c.days(n)}</Button>
          ))}
        </div>
      )}
      {mode === "wrong" && (
        <form className="mt-3 space-y-2" onSubmit={(e) => { e.preventDefault(); void send("dispute", { version_seq: job.version_seq, text: text.trim() }, c.reported); }}>
          <label htmlFor={`wrong-${job.id}`} className="block text-sm font-medium">{c.what}</label>
          <Textarea id={`wrong-${job.id}`} rows={2} maxLength={500} required value={text} onChange={(e) => setText(e.target.value)} />
          <div className="flex gap-2">
            <Button type="submit" size="md" loading={busy} disabled={busy || !text.trim()}>{c.send}</Button>
            <Button type="button" size="md" variant="ghost" onClick={() => setMode(null)}>{c.cancel}</Button>
          </div>
        </form>
      )}
      <p aria-live="polite" className={`text-sm ${note ? "mt-2" : ""} ${note?.ok ? "text-ok" : "text-bad"}`}>{note?.text}</p>
    </Card>
  );
}

export function PastWork({ jobs, lang }: { jobs: PortalJob[]; lang: Lang }) {
  const c = C[lang];
  const past = jobs.filter((j) => !isActive(j));
  return (
    <section aria-labelledby="past-title" data-testid="karigar-past-work">
      <h2 id="past-title" className="mb-2 font-display text-xl font-semibold">{c.past}</h2>
      {past.length ? (
        <div className="space-y-2">
          {past.map((j) => (
            <Link key={j.id} href={`/p/${j.parchi_token}`} className="flex items-center gap-3 rounded-2xl border border-line bg-card px-4 py-3 hover:border-line-strong">
              <div className="min-w-0 flex-1">
                <p className="font-semibold">#{j.job_no} · {itemName(j.item, lang)} · {j.karat}K</p>
                <p className="text-sm text-muted"><Weight mg={j.issued_mg} size="sm" /> · {fmtDate(j.due_date, lang)}</p>
              </div>
              <StatusPill status={j.status} size="sm" />
              <ChevronRight className="size-4 text-muted" aria-hidden />
            </Link>
          ))}
        </div>
      ) : <p className="rounded-2xl border border-dashed border-line px-4 py-5 text-sm text-faint">{c.noPast}</p>}
    </section>
  );
}
