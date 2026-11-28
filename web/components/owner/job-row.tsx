"use client";

import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { Avatar, Weight } from "@/components/ui/primitives";
import { Flags, StatusPill, VerdictBadge } from "@/components/ui/status";
import { dueLabel, fmtDate, itemName } from "@/lib/format";
import { useT } from "@/lib/i18n";
import type { JobCard } from "@/lib/types";

export function JobRow({ job, today, showFlags = true }: { job: JobCard; today: string; showFlags?: boolean }) {
  const { lang } = useT();
  const open = ["issued", "confirmed", "disputed"].includes(job.status);
  const late = open && job.due_date < today;
  return (
    <Link href={`/jobs/${job.id}`}
      className="group flex items-center gap-3 rounded-2xl border border-line bg-card px-3.5 py-3 transition hover:border-line-strong hover:shadow-card">
      <Avatar name={job.karigar.name} size={42} tone={job.status === "issued" ? "gold" : "bahi"} />
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline gap-2">
          <span className="truncate font-semibold text-ink">{job.karigar.name}</span>
          <span className="shrink-0 text-xs font-semibold text-faint num">#{job.job_no}</span>
        </div>
        <div className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-muted">
          <span>{itemName(job.item, lang)} · {job.karat}K</span>
          {open && (
            <span className={late ? "font-semibold text-bad" : ""}>
              · {fmtDate(job.due_date, lang)} ({dueLabel(job.due_date, today, lang)})
            </span>
          )}
        </div>
        {showFlags && job.flags.length > 0 && <div className="mt-1.5"><Flags flags={job.flags} /></div>}
      </div>
      <div className="flex shrink-0 flex-col items-end gap-1.5">
        <Weight mg={job.issued_mg} />
        {job.verdict && job.status === "loss_checked" ? <VerdictBadge verdict={job.verdict} /> : <StatusPill status={job.status} size="sm" />}
      </div>
      <ChevronRight className="size-4 shrink-0 text-faint transition group-hover:translate-x-0.5" aria-hidden />
    </Link>
  );
}
