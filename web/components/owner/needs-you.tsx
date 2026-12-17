"use client";

import { AlertTriangle, CalendarDays, ClipboardCheck, Users } from "lucide-react";
import Link from "next/link";
import { Card, Money, SectionTitle, Weight } from "@/components/ui/primitives";
import { fmtDate, itemName, type Lang } from "@/lib/format";
import { useKarigars } from "@/lib/hooks";
import type { JobCard, TodayView } from "@/lib/types";

const C = {
  en: { jobs: "All jobs", people: "Karigars", check: "Check a receipt", needs: "Needs you", overdue: "Overdue", week: "Due this week", approvals: "Waiting for approval", clear: "Nothing here",
    karigars: "Karigars with gold out", open: (n: number) => `${n} open`, owed: "owed", noneOut: "No gold is out with karigars.", all: "All karigars" },
  hi: { jobs: "सारे काम", people: "कारीगर", check: "रसीद जाँचें", needs: "आपका ध्यान चाहिए", overdue: "देर हो गई", week: "इस हफ़्ते देना है", approvals: "मंज़ूरी बाकी", clear: "कुछ नहीं",
    karigars: "जिन कारीगरों के पास सोना है", open: (n: number) => `${n} चालू`, owed: "बाकी", noneOut: "किसी कारीगर के पास सोना नहीं है।", all: "सब कारीगर" },
  kn: { jobs: "ಎಲ್ಲಾ ಕೆಲಸಗಳು", people: "ಕಾರಿಗರ್‌ಗಳು", check: "ರಸೀದಿ ಪರಿಶೀಲಿಸಿ", needs: "ನಿಮ್ಮ ಗಮನ ಬೇಕು", overdue: "ತಡವಾಗಿದೆ", week: "ಈ ವಾರ ಕೊಡಬೇಕಾದವು", approvals: "ಒಪ್ಪಿಗೆ ಬಾಕಿ", clear: "ಏನೂ ಇಲ್ಲ",
    karigars: "ಚಿನ್ನ ಇರುವ ಕಾರಿಗರ್‌ಗಳು", open: (n: number) => `${n} ನಡೆಯುತ್ತಿದೆ`, owed: "ಬಾಕಿ", noneOut: "ಯಾವ ಕಾರಿಗರ್ ಬಳಿಯೂ ಚಿನ್ನ ಇಲ್ಲ.", all: "ಎಲ್ಲಾ ಕಾರಿಗರ್‌ಗಳು" },
  te: { jobs: "అన్ని పనులు", people: "కారిగర్లు", check: "రసీదు తనిఖీ", needs: "మీ దృష్టి కావాలి", overdue: "ఆలస్యం", week: "ఈ వారం ఇవ్వాల్సినవి", approvals: "ఆమోదం కోసం", clear: "ఏమీ లేదు",
    karigars: "బంగారం ఉన్న కారిగర్లు", open: (n: number) => `${n} జరుగుతున్నవి`, owed: "బాకీ", noneOut: "ఏ కారిగర్ దగ్గరా బంగారం లేదు.", all: "అందరు కారిగర్లు" },
} as const;

function addDays(iso: string, n: number) {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

/** The owner's to-do: overdue work, what is due in the next 7 days, and everything waiting on an approval. */
export function NeedsYou({ data, lang }: { data: TodayView; lang: Lang }) {
  const c = C[lang];
  const weekEnd = addDays(data.today, 7);
  const overdue = data.open_jobs.filter((j) => j.flags.includes("overdue"));
  const week = data.open_jobs.filter((j) => j.due_date >= data.today && j.due_date <= weekEnd);
  const seen = new Set<string>();
  const approvals = [...data.date_changes, ...data.awaiting_confirmation, ...data.awaiting_settlement,
    ...data.red_flags.filter((j) => j.flags.some((f) => f.endsWith("disputed")))].filter((j) => !seen.has(j.id) && !!seen.add(j.id));
  const tiles = [
    { key: "overdue", title: c.overdue, jobs: overdue, icon: <AlertTriangle className="size-4 text-bad" aria-hidden />, tone: "text-bad" },
    { key: "week", title: c.week, jobs: week, icon: <CalendarDays className="size-4 text-warn" aria-hidden />, tone: "text-ink" },
    { key: "approvals", title: c.approvals, jobs: approvals, icon: <ClipboardCheck className="size-4 text-bahi" aria-hidden />, tone: "text-ink" },
  ];
  return (
    <section data-testid="needs-you" aria-labelledby="needs-you-title">
      <SectionTitle><span id="needs-you-title">{c.needs}</span></SectionTitle>
      <nav aria-label={c.needs} className="-mt-1 mb-3 flex flex-wrap gap-2">
        {([["/jobs", c.jobs], ["/karigars", c.people], ["/check", c.check]] as const).map(([href, label]) => (
          <Link key={href} href={href} className="inline-flex min-h-11 items-center rounded-full border border-line bg-card px-3 text-sm font-semibold hover:border-line-strong">{label}</Link>
        ))}
      </nav>
      <div className="grid gap-3 md:grid-cols-3">
        {tiles.map((t) => (
          <Card key={t.key} className="p-4" data-testid={`needs-${t.key}`}>
            <p className="flex items-center gap-2 text-sm font-semibold text-muted">{t.icon}{t.title}
              <span data-testid="needs-count" className={`num ml-auto text-2xl ${t.jobs.length ? t.tone : "text-faint"}`}>{t.jobs.length}</span></p>
            {t.jobs.length ? (
              <ul className="mt-2 space-y-1">
                {t.jobs.slice(0, 3).map((j) => <JobLine key={j.id} job={j} lang={lang} />)}
              </ul>
            ) : <p className="mt-2 text-sm text-faint">{c.clear}</p>}
          </Card>
        ))}
      </div>
    </section>
  );
}

function JobLine({ job, lang }: { job: JobCard; lang: Lang }) {
  return (
    <li>
      <Link href={`/jobs/${job.id}`} className="flex min-h-11 items-center justify-between gap-2 rounded-lg px-2 text-sm hover:bg-paper">
        <span className="min-w-0 truncate">#{job.job_no} {itemName(job.item, lang)} · {(job.karigar.name ?? "").split(" · ")[0]}</span>
        <span className="num shrink-0 text-muted">{fmtDate(job.due_date, lang)}</span>
      </Link>
    </li>
  );
}

export function KarigarsOut({ lang }: { lang: Lang }) {
  const c = C[lang];
  const { data } = useKarigars();
  if (!data) return null;
  const out = data.filter((k) => !k.erased && (k.gold_held_mg > 0 || k.open_jobs > 0))
    .sort((a, b) => b.gold_held_mg - a.gold_held_mg);
  return (
    <section data-testid="karigars-out" aria-labelledby="karigars-out-title">
      <SectionTitle count={out.length}
        action={<Link href="/karigars" className="text-sm font-semibold text-bahi hover:underline">{c.all} →</Link>}>
        <span id="karigars-out-title">{c.karigars}</span>
      </SectionTitle>
      {out.length ? (
        <div className="grid gap-2.5 sm:grid-cols-2">
          {out.map((k) => (
            <Link key={k.id} href={`/karigars/${k.id}`} className="flex items-center gap-3 rounded-2xl border border-line bg-card px-4 py-3 hover:border-line-strong">
              <Users className="size-5 shrink-0 text-muted" aria-hidden />
              <div className="min-w-0 flex-1">
                <p className="truncate font-semibold">{(k.name ?? "").split(" · ")[0]}</p>
                <p className="text-sm text-muted">{c.open(k.open_jobs)}{k.owed_paise > 0 && <> · <Money paise={k.owed_paise} /> {c.owed}</>}</p>
              </div>
              <Weight mg={k.gold_held_mg} size="sm" />
            </Link>
          ))}
        </div>
      ) : <p className="rounded-2xl border border-dashed border-line px-4 py-5 text-sm text-faint">{c.noneOut}</p>}
    </section>
  );
}
