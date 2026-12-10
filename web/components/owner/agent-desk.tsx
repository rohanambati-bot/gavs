"use client";

import { BellRing, CalendarClock, CheckCheck, LifeBuoy, PauseCircle } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { Card, Skeleton } from "@/components/ui/primitives";
import { fmtDate, fmtLocal, formatMg, formatPaise } from "@/lib/format";
import { useDesk } from "@/lib/hooks";
import { type Key, useT } from "@/lib/i18n";
import type { DeskItem } from "@/lib/types";

const VIA: Record<string, string> = { lyzr: "Lyzr", gemini: "Gemini" };

/**
 * The agent's work on one screen: what it will do next, what is waiting for the owner, what it did, and where it
 * recovered from a failure. On a job page it shows that job only.
 */
export function AgentDeskCard({ jobId }: { jobId?: string }) {
  const { t, lang } = useT();
  const { data } = useDesk(jobId);
  if (!data) return jobId ? null : <Skeleton className="h-56" />;
  const today = data.now.slice(0, 10);
  const plan = jobId ? data.plan.filter((p) => p.kind !== "nightly") : data.plan;
  if (jobId && !plan.length && !data.waiting.length && !data.done.length && !data.recovered.length) return null;

  function line(d: DeskItem, group: "plan" | "waiting" | "done" | "recovered"): string {
    const vars = {
      name: d.karigar || t("settle.karigar"), no: d.job_no ?? "", days: d.days ?? 0, date: fmtDate(d.date, lang),
      amount: formatPaise(d.amount_paise ?? 0), fine: formatMg(d.fine_mg ?? 0),
    };
    if (group === "plan") return t(`plan.${d.kind}` as Key, vars);
    if (group === "waiting") return t(`wait.${d.kind}` as Key, vars);
    if (group === "done") {
      if (d.kind === "message") return t(d.what === "owner_nudge_unpaid" ? "done.nudge" : "done.reminder", vars);
      const outcome = d.outcome ? t(`outcome.${d.outcome}` as Key) : "";
      return t(d.direction === "inbound" ? "done.inbound" : "done.call", { ...vars, outcome: outcome.startsWith("outcome.") ? d.outcome! : outcome });
    }
    const via = (v?: string) => (v ? VIA[v] ?? (v === "script" ? t("via.script") : v === "fallback_model" ? t("via.fallback_model") : v) : "");
    if (d.kind === "model") return t("rec.model", { ...vars, failed: via(d.failed), next: via(d.next) });
    return t(d.kind === "owner" ? "rec.owner" : "rec.whatsapp", vars);
  }

  const groups: { key: "waiting" | "plan" | "done" | "recovered"; title: string; icon: ReactNode; items: DeskItem[]; count: number; tone: string }[] = [
    { key: "waiting", title: t("desk.waiting"), icon: <BellRing className="size-4" aria-hidden />, items: data.waiting, count: data.counts.waiting, tone: "text-bahi" },
    { key: "plan", title: t("desk.plan"), icon: <CalendarClock className="size-4" aria-hidden />, items: plan, count: jobId ? plan.length : data.counts.plan, tone: "text-info" },
    { key: "done", title: t("desk.done"), icon: <CheckCheck className="size-4" aria-hidden />, items: data.done, count: data.counts.done, tone: "text-ok" },
    { key: "recovered", title: t("desk.recovered"), icon: <LifeBuoy className="size-4" aria-hidden />, items: data.recovered, count: data.counts.recovered, tone: "text-gold" },
  ];

  return (
    <Card className="p-5" aria-labelledby={jobId ? "desk-job" : "desk-title"} data-tour="agent-desk">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 id={jobId ? "desk-job" : "desk-title"} className="font-display text-xl font-semibold">{jobId ? t("job.detail.agent") : t("desk.title")}</h2>
          {!jobId && <p className="mt-0.5 text-sm text-muted">{t("desk.sub")}</p>}
        </div>
        {data.paused && (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-warn-soft px-2.5 py-1 text-xs font-semibold text-warn" title={t("desk.paused")}>
            <PauseCircle className="size-3.5" aria-hidden /> {t("desk.paused_short")}
          </span>
        )}
      </div>
      <div className={`mt-4 grid gap-4 ${jobId ? "sm:grid-cols-2" : "md:grid-cols-2"}`}>
        {groups.filter((g) => !jobId || g.items.length).map((g) => (
          <section key={g.key} aria-label={g.title} className="min-w-0 rounded-xl border border-line bg-paper/60 p-3.5">
            <h3 className={`flex items-center gap-1.5 text-xs font-bold uppercase tracking-[0.14em] ${g.tone}`}>
              {g.icon}{g.title}<span className="ml-auto rounded-full bg-card px-2 py-0.5 text-[11px] text-muted num">{g.count}</span>
            </h3>
            {g.key === "plan" && data.paused && <p className="mt-2 text-xs text-muted">{t("desk.paused")}</p>}
            {g.items.length === 0 ? (
              <p className="mt-2 text-sm text-muted">{t("desk.nothing")}</p>
            ) : (
              <ul className="mt-2 space-y-1.5">
                {g.items.slice(0, jobId ? 6 : 4).map((d, i) => {
                  const text = line(d, g.key);
                  const when = fmtLocal(d.at, today, lang);
                  const href = d.job_id ? `/jobs/${d.job_id}` : d.karigar_id ? `/karigars/${d.karigar_id}` : null;
                  const body = (
                    <>
                      <span className="min-w-0 flex-1">{text}</span>
                      {when && <span className="shrink-0 text-xs text-muted num">{when}</span>}
                    </>
                  );
                  return (
                    <li key={`${d.kind}-${d.job_id}-${d.at}-${i}`}>
                      {href && !jobId ? (
                        <Link href={href} className="flex items-baseline gap-2 rounded-lg px-1.5 py-1 text-sm hover:bg-card">{body}</Link>
                      ) : (
                        <p className="flex items-baseline gap-2 px-1.5 py-1 text-sm">{body}</p>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        ))}
      </div>
    </Card>
  );
}
