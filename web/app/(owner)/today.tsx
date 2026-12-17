"use client";

import { ArrowRight, Mic, Sparkles } from "lucide-react";
import Link from "next/link";
import { usePracticeTour } from "@/lib/practice-tour";
import { AgentDeskCard } from "@/components/owner/agent-desk";
import { AskCard } from "@/components/owner/ask-card";
import { DateChangeCard } from "@/components/owner/date-change";
import { JuryEntry } from "@/components/owner/jury-entry";
import { JobRow } from "@/components/owner/job-row";
import { KarigarsOut, NeedsYou } from "@/components/owner/needs-you";
import { PhoneLine } from "@/components/owner/phone-line";
import { Button } from "@/components/ui/button";
import { Card, Empty, Money, SectionTitle, Skeleton, Weight } from "@/components/ui/primitives";
import { fmtDate, formatRate } from "@/lib/format";
import { useJob, useMe, useToday } from "@/lib/hooks";
import { useT } from "@/lib/i18n";
import type { JobCard, TodayView } from "@/lib/types";

function greeting(hour: number) {
  if (hour < 12) return "today.greeting_morning" as const;
  if (hour < 17) return "today.greeting_afternoon" as const;
  return "today.greeting_evening" as const;
}

export function TodayScreen() {
  const { t, lang } = useT();
  const { data: me } = useMe();
  const tour = usePracticeTour();
  const { data, error, mutate } = useToday();

  if (error) {
    return (
      <Empty title={t("today.load_error")}>
        <Button size="sm" variant="secondary" onClick={() => mutate()}>{t("common.retry")}</Button>
      </Empty>
    );
  }
  if (!data) return <TodaySkeleton />;

  const hour = data.local_hour;
  const rate22 = data.rates.find((r) => r.karat === 22);
  const dueSoon = [...data.due_today, ...data.due_tomorrow];
  const attention = data.red_flags.filter((j) => !data.date_changes.some((d) => d.id === j.id));

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-end justify-between gap-5">
        <div>
          <p className="text-sm font-semibold uppercase tracking-[0.14em] text-gold">{fmtDate(data.today, lang, true)}</p>
          <h1 className="mt-1 font-display text-[2rem] font-semibold leading-tight tracking-tight sm:text-[2.4rem]">
            {t(greeting(hour))}{me?.owner_name ? `, ${me.owner_name.split(" ")[0]}` : ""}
          </h1>
        </div>
        <Link data-tour="create-parchi" href="/jobs/new"
          className="group flex w-full items-center gap-4 rounded-2xl bg-bahi p-4 pr-5 text-white shadow-lift transition hover:bg-bahi-deep sm:w-80">
          <span className="flex size-12 items-center justify-center rounded-xl bg-white/12 ring-1 ring-white/20">
            <Mic className="size-6" aria-hidden />
          </span>
          <span className="flex-1">
            <span className="block text-lg font-semibold">{t("nav.new")}</span>
            <span className="block text-sm text-white/75">{t("today.new_hint")}</span>
          </span>
          <ArrowRight className="size-5 transition group-hover:translate-x-1" aria-hidden />
        </Link>
      </div>

      {me?.demo && !(tour?.mode === "active" && tour.practice.shop_id === me.shop_id) && <JuryEntry compact />}

      <div data-tour="gold-book" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label={t("today.with_karigars")} value={<Weight mg={data.totals.with_karigars_mg} size="lg" />}
          sub={data.totals.with_karigars_value_paise ? <Money paise={data.totals.with_karigars_value_paise} /> : null} accent />
        <Stat label={t("today.issued_month")} value={<Weight mg={data.totals.issued_this_month_mg} size="lg" />} />
        <Stat label={t("today.owed")} value={<Money paise={data.totals.owed_to_karigars_paise} className="text-2xl" />}
          sub={payDays(data.pay_days, t)} />
        <Link href="/settings" className="block">
          <Stat label={t("today.rate")} value={rate22 ? <span className="num text-2xl font-semibold">{formatRate(rate22.paise_per_g)}</span> : t("today.no_rate")}
            sub={rate22 ? `22K · ${rate22.source} · ${fmtDate(rate22.date, lang)}` : null} />
        </Link>
      </div>

      <NeedsYou data={data} lang={lang} />

      {data.date_changes.length > 0 && (
        <section>
          <SectionTitle count={data.date_changes.length}>{t("today.date_changes")}</SectionTitle>
          <div className="grid gap-3 lg:grid-cols-2">
            {data.date_changes.map((j) => <PendingDate key={j.id} job={j} />)}
          </div>
        </section>
      )}

      {me?.shop_id.startsWith("shop_jury_") && <PhoneLine key={me.shop_id} shopId={me.shop_id} live={!!me.live_phone} />}
      <AgentDeskCard />
      <AskCard />

      <div className="grid gap-8 lg:grid-cols-2">
        <Group title={t("today.attention")} jobs={attention} today={data.today} empty={t("today.nothing")} />
        <Group title={t("today.awaiting_confirmation")} jobs={data.awaiting_confirmation} today={data.today} empty={t("today.nothing")} />
        <Group title={t("today.due_soon")} jobs={dueSoon} today={data.today} empty={t("today.nothing")} />
        <Group title={t("today.awaiting_settlement")} jobs={data.awaiting_settlement} today={data.today} empty={t("today.nothing")} />
      </div>

      <KarigarsOut lang={lang} />

      <section>
        <SectionTitle count={data.open_jobs.length}
          action={<Link href="/jobs" className="text-sm font-semibold text-bahi hover:underline">{t("nav.jobs")} →</Link>}>
          {t("today.open_jobs")}
        </SectionTitle>
        {data.open_jobs.length ? (
          <div className="grid gap-2.5 lg:grid-cols-2">
            {data.open_jobs.map((j) => <JobRow key={j.id} job={j} today={data.today} showFlags={false} />)}
          </div>
        ) : (
          <Empty icon={<Sparkles className="size-6" />} title={t("today.nothing")} />
        )}
      </section>
    </div>
  );
}

/** How long karigars wait for their labour: the shop's average, and the longest wait right now. */
function payDays(p: TodayView["pay_days"], t: ReturnType<typeof useT>["t"]) {
  if (!p || (p.avg_days === null && p.longest_unpaid_days === null)) return null;
  return (
    <span className="block space-y-0.5">
      {p.avg_days !== null && <span className="block">{t("today.pay_avg", { n: p.avg_days })}</span>}
      {p.longest_unpaid_days !== null && p.longest_unpaid_days > 0 && (
        <span className={`block font-semibold ${p.longest_unpaid_days >= 3 ? "text-bad" : "text-warn"}`}>{t("today.pay_late", { n: p.longest_unpaid_days })}</span>
      )}
    </span>
  );
}

function PendingDate({ job }: { job: JobCard }) {
  const { data } = useJob(job.id);
  const prop = data?.state.due_proposals.findLast((p) => p.status === "pending");
  if (!data || !prop) return <Skeleton className="h-36" />;
  return <DateChangeCard jobId={job.id} jobNo={job.job_no} karigar={job.karigar.name} proposal={prop} />;
}

function Stat({ label, value, sub, accent }: { label: string; value: React.ReactNode; sub?: React.ReactNode; accent?: boolean }) {
  return (
    <Card className={`h-full p-4 ${accent ? "border-gold/40 bg-gold-soft/30" : ""}`}>
      <p className="text-[13px] font-semibold text-muted">{label}</p>
      <div className="mt-2 text-ink">{value}</div>
      {sub && <div className="mt-1 text-sm text-muted">{sub}</div>}
    </Card>
  );
}

function Group({ title, jobs, today, empty }: { title: string; jobs: JobCard[]; today: string; empty: string }) {
  return (
    <section>
      <SectionTitle count={jobs.length}>{title}</SectionTitle>
      {jobs.length ? (
        <div className="space-y-2.5">{jobs.map((j) => <JobRow key={j.id} job={j} today={today} />)}</div>
      ) : (
        <p className="rounded-2xl border border-dashed border-line px-4 py-5 text-sm text-faint">{empty}</p>
      )}
    </section>
  );
}

function TodaySkeleton() {
  return (
    <div className="space-y-6" aria-busy>
      <Skeleton className="h-16 w-72" />
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-28" />)}</div>
      <div className="grid gap-6 lg:grid-cols-2">{[0, 1].map((i) => <Skeleton key={i} className="h-48" />)}</div>
    </div>
  );
}
