"use client";

import { Plus, Search } from "lucide-react";
import { useMemo, useState } from "react";
import { JobRow } from "@/components/owner/job-row";
import { ButtonLink } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { Empty, Skeleton } from "@/components/ui/primitives";
import { itemName } from "@/lib/format";
import { useJobs, useToday } from "@/lib/hooks";
import type { Key } from "@/lib/i18n";
import { useT } from "@/lib/i18n";

const FILTERS = [
  { id: "open", statuses: ["issued", "confirmed", "disputed"] },
  { id: "back", statuses: ["returned", "loss_checked"] },
  { id: "settled", statuses: ["settled"] },
  { id: "paid", statuses: ["paid"] },
  { id: "all", statuses: [] as string[] },
];
const LABELS: Record<string, { en: string; hi: string }> = {
  open: { en: "With karigars", hi: "कारीगरों के पास" },
  back: { en: "Back, to settle", hi: "वापस, हिसाब बाकी" },
  settled: { en: "Settled", hi: "हिसाब पक्का" },
  paid: { en: "Paid", hi: "भुगतान हुआ" },
  all: { en: "All", hi: "सब" },
};

export function JobsScreen() {
  const { t, lang } = useT();
  const { data: jobs } = useJobs();
  const { data: today } = useToday();
  const [filter, setFilter] = useState("open");
  const [q, setQ] = useState("");

  const counts = useMemo(() => Object.fromEntries(FILTERS.map((f) => [f.id,
    (jobs ?? []).filter((j) => !f.statuses.length || f.statuses.includes(j.status)).length])), [jobs]);
  const shown = (jobs ?? []).filter((j) => {
    const f = FILTERS.find((x) => x.id === filter)!;
    if (f.statuses.length && !f.statuses.includes(j.status)) return false;
    if (!q.trim()) return true;
    const hay = `${j.karigar.name} ${itemName(j.item, "en")} ${itemName(j.item, "hi")} #${j.job_no}`.toLowerCase();
    return hay.includes(q.trim().toLowerCase());
  });

  return (
    <div className="space-y-5">
      <div className="flex items-end justify-between gap-3">
        <h1 className="font-display text-[2rem] font-semibold tracking-tight">{t("nav.jobs")}</h1>
        <ButtonLink href="/jobs/new" icon={<Plus className="size-4" />} className="hidden sm:inline-flex">{t("nav.new")}</ButtonLink>
      </div>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="-mx-4 flex gap-1.5 overflow-x-auto px-4 pb-1 sm:mx-0 sm:px-0" role="tablist">
          {FILTERS.map((f) => (
            <button key={f.id} role="tab" aria-selected={filter === f.id} onClick={() => setFilter(f.id)}
              className={`flex h-10 shrink-0 items-center gap-1.5 rounded-full border px-3.5 text-sm font-semibold ${filter === f.id ? "border-ink bg-ink text-white" : "border-line-strong bg-card text-ink-soft hover:border-ink/30"}`}>
              {LABELS[f.id][lang]}
              <span className={`num text-xs ${filter === f.id ? "text-white/70" : "text-faint"}`}>{counts[f.id] ?? 0}</span>
            </button>
          ))}
        </div>
        <div className="relative sm:w-64">
          <Search className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-faint" aria-hidden />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={lang === "hi" ? "नाम या जॉब नंबर" : "Name, item or job #"}
            aria-label="Search jobs" className="h-10 pl-10" />
        </div>
      </div>
      {!jobs ? (
        <div className="space-y-2.5">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-20" />)}</div>
      ) : shown.length ? (
        <div className="grid gap-2.5 lg:grid-cols-2">{shown.map((j) => <JobRow key={j.id} job={j} today={today?.today ?? ""} />)}</div>
      ) : (
        <Empty title={t("today.nothing" as Key)} />
      )}
    </div>
  );
}
