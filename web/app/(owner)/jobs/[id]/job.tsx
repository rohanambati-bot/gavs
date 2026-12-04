"use client";

import { ArrowLeft, Check, MessageCircle, PackageOpen, PencilLine, PhoneCall, Plus, Printer } from "lucide-react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { useState } from "react";
import { useSWRConfig } from "swr";
import { CallTranscript } from "@/components/owner/call-transcript";
import { DateChangeCard } from "@/components/owner/date-change";
import { CorrectionSheet, PaymentsPanel, SettlementPanel, TopUpSheet } from "@/components/owner/job-panels";
import { Timeline } from "@/components/owner/timeline";
import { LossCard } from "@/components/parchi/loss-card";
import { ParchiSlip } from "@/components/parchi/slip";
import { Button, ButtonLink } from "@/components/ui/button";
import { Card, CopyButton, Empty, SectionTitle, Skeleton } from "@/components/ui/primitives";
import { QR } from "@/components/ui/qr";
import { Flags, StatusPill } from "@/components/ui/status";
import { toast } from "@/components/ui/toast";
import { api, errorText } from "@/lib/api";
import { itemName } from "@/lib/format";
import { useJob, useMe, useToday } from "@/lib/hooks";
import { useT } from "@/lib/i18n";
import type { JobDetail } from "@/lib/types";

const STEPS = ["issued", "confirmed", "returned", "loss_checked", "settled", "paid"] as const;

function stepIndex(status: string) {
  if (status === "disputed") return 0;
  return STEPS.indexOf(status as (typeof STEPS)[number]);
}

export function JobScreen() {
  const { id } = useParams<{ id: string }>();
  const fresh = useSearchParams().get("new") === "1";
  const { t, lang } = useT();
  const { data: job, error, mutate } = useJob(id);
  const { data: today } = useToday();
  const { data: me } = useMe();
  const { mutate: globalMutate } = useSWRConfig();
  const [topUp, setTopUp] = useState(false);
  const [correct, setCorrect] = useState(false);
  const [calling, setCalling] = useState(false);

  if (error) return <Empty title={errorText(error)}><Link href="/jobs" className="font-semibold text-bahi">{t("nav.jobs")}</Link></Empty>;
  if (!job) return <div className="space-y-4"><Skeleton className="h-10 w-72" /><Skeleton className="h-80" /></div>;

  const s = job.state;
  const open = s.closed_seq === null;
  const pending = s.due_proposals.findLast((p) => p.status === "pending");
  const versionEvent = job.timeline.find((e) => e.seq === s.version_seq);
  const confirmEvent = s.confirmations.length ? job.timeline.find((e) => e.seq === s.confirmations.at(-1)!.seq) : undefined;
  const whatsapp = job.messages.filter((m) => m.kind.startsWith("parchi_")).at(-1);
  const todayIso = today?.today ?? "";

  async function callNow() {
    setCalling(true);
    try {
      await api(`/api/jobs/${job!.id}/calls`, { body: { purpose: "manual" } });
      toast(`Calling ${job!.karigar.name}…`, "info");
      mutate();
    } catch (e) {
      toast(errorText(e), "bad");
    } finally {
      setCalling(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="no-print">
        <Link href="/jobs" className="mb-3 inline-flex items-center gap-1.5 text-sm font-semibold text-muted hover:text-ink">
          <ArrowLeft className="size-4" aria-hidden /> {t("nav.jobs")}
        </Link>
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-sm font-semibold text-muted num">#{job.job_no} · {itemName(job.item, lang)} · {job.karat}K</p>
            <h1 className="font-display text-[2rem] font-semibold leading-tight tracking-tight">
              <Link href={`/karigars/${job.karigar.id}`} className="hover:underline">{job.karigar.name}</Link>
            </h1>
            <div className="mt-2 flex flex-wrap items-center gap-2"><StatusPill status={job.status} /><Flags flags={job.flags} max={5} /></div>
          </div>
          <div className="flex flex-wrap gap-2">
            {open && <ButtonLink href={`/jobs/${job.id}/return`} icon={<PackageOpen className="size-4" />}>{t("job.detail.log_return")}</ButtonLink>}
            {open && <Button variant="secondary" loading={calling} onClick={callNow} icon={<PhoneCall className="size-4" />}>{t("job.detail.call_now")}</Button>}
            {open && <Button variant="secondary" onClick={() => setTopUp(true)} icon={<Plus className="size-4" />}>{t("job.detail.top_up")}</Button>}
            {s.status !== "settled" && s.status !== "paid" && (
              <Button variant="ghost" onClick={() => setCorrect(true)} icon={<PencilLine className="size-4" />}>{t("job.detail.correct")}</Button>
            )}
            <Button variant="ghost" onClick={() => window.print()} icon={<Printer className="size-4" />}>{t("job.detail.print")}</Button>
          </div>
        </div>
        <Stepper status={job.status} />
      </div>

      {pending && <DateChangeCard jobId={job.id} jobNo={job.job_no} karigar={job.karigar.name} proposal={pending} />}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="space-y-6">
          <ParchiSlip lang={lang} d={{
            shopName: me?.name ?? "", karigarName: job.karigar.name, jobNo: job.job_no,
            receiptId: `HGH-${String(job.job_no).padStart(4, "0")}-${s.version_seq}`, item: job.item, karat: job.karat,
            fineness: job.fineness, issuedMg: job.issued_mg, fineMg: job.fine_mg, topUps: s.issues.map((i) => i.gross_mg),
            wastageBp: job.wastage_bp, labourPaise: job.labour_paise, dueDate: job.due_date,
            issuedAt: versionEvent?.created_at ?? s.issued_at, issueCode: versionEvent?.receipt_code ?? null,
            confirmed: s.confirmed_seq !== null && s.status !== "issued", confirmedAt: confirmEvent?.created_at ?? null,
            confirmCode: confirmEvent?.receipt_code ?? null, disputed: s.status === "disputed",
          }} />

          {s.status === "disputed" && s.disputes.filter((d) => !d.resolved_by_seq).map((d) => (
            <div key={d.seq} className="rounded-2xl border border-bad/30 bg-bad-soft/60 p-4">
              <p className="font-semibold text-bad">{job.karigar.name}: “{d.text || "voice note"}”</p>
              <p className="mt-1 text-sm text-ink-soft">Fix the entry with a correction. His words stay in the record either way.</p>
              <Button size="sm" className="mt-3" variant="secondary" onClick={() => setCorrect(true)} icon={<PencilLine className="size-4" />}>
                {t("job.detail.correct")}
              </Button>
            </div>
          ))}

          {open && (
            <Card data-tour="parchi-link" className="no-print flex flex-col items-center gap-5 p-5 sm:flex-row">
              <QR value={job.parchi_url} size={164} label={t("job.detail.scan")} />
              <div className="min-w-0 flex-1 space-y-3 text-center sm:text-left">
                <p className="font-display text-lg font-semibold">{t("job.detail.scan")}</p>
                <p className="text-sm text-muted">The same parchi he got on WhatsApp. Anyone holding it can confirm or raise a doubt — no app, no login.</p>
                <div className="flex flex-wrap justify-center gap-2 sm:justify-start">
                  <CopyButton text={job.parchi_url} label={t("common.copy")} done={t("common.copied")} />
                  <a href={job.parchi_url} target="_blank" rel="noreferrer" className="inline-flex h-9 items-center rounded-lg px-3 text-sm font-semibold text-bahi hover:bg-bahi-soft">
                    {t("common.open")} ↗
                  </a>
                </div>
                {whatsapp && <WhatsAppStatus status={whatsapp.status} error={whatsapp.error} fresh={fresh} />}
              </div>
            </Card>
          )}
        </div>

        <div className="space-y-6">
          {s.loss && <LossCard loss={s.loss} lang={lang} />}
          {s.loss && (s.status === "loss_checked" || s.status === "settled" || s.status === "paid") && <SettlementPanel job={job} />}
          {(s.status === "settled" || s.status === "paid" || s.status === "loss_checked") && <PaymentsPanel job={job} today={todayIso} />}
          {!s.loss && open && <OpenJobSummary job={job} />}

          {job.calls.length > 0 && (
            <section>
              <SectionTitle count={job.calls.length}>{t("job.detail.calls")}</SectionTitle>
              <div className="space-y-2.5">{[...job.calls].reverse().map((c) => <CallTranscript key={c.id} call={c} lang={lang} />)}</div>
            </section>
          )}
        </div>
      </div>

      <section className="max-w-3xl">
        <SectionTitle action={<Link href="/ledger" className="text-sm font-semibold text-bahi hover:underline">{t("ledger.verify")} →</Link>}>
          {t("job.detail.timeline")}
        </SectionTitle>
        <Card className="p-5"><Timeline events={job.timeline} karigar={job.karigar.name} lang={lang} /></Card>
      </section>

      <TopUpSheet job={job} open={topUp} onClose={() => setTopUp(false)} />
      <CorrectionSheet job={job} open={correct} onClose={() => { setCorrect(false); globalMutate("/api/today"); }} />
    </div>
  );
}

function Stepper({ status }: { status: string }) {
  const { t } = useT();
  const at = stepIndex(status);
  return (
    <ol className="mt-6 flex items-center gap-1 overflow-x-auto pb-1" aria-label="Progress">
      {STEPS.map((s, i) => {
        const done = i <= at;
        return (
          <li key={s} className="flex min-w-0 flex-1 items-center gap-1" aria-current={i === at ? "step" : undefined}>
            <span className={`flex size-6 shrink-0 items-center justify-center rounded-full text-[11px] font-bold ${done ? "bg-ok text-white" : "border border-line-strong bg-card text-faint"}`}>
              {done ? <Check className="size-3.5" strokeWidth={3} aria-hidden /> : i + 1}
            </span>
            <span className={`truncate text-xs font-semibold ${done ? "text-ink" : "text-faint"}`}>{t(`status.${s}` as const)}</span>
            {i < STEPS.length - 1 && <span className={`mx-1 h-px min-w-3 flex-1 ${i < at ? "bg-ok" : "bg-line-strong"}`} aria-hidden />}
          </li>
        );
      })}
    </ol>
  );
}

function WhatsAppStatus({ status, error, fresh }: { status: string; error: string | null; fresh: boolean }) {
  const ok = ["sent", "delivered", "read"].includes(status);
  return (
    <p className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ${ok ? "bg-ok-soft text-ok" : "bg-warn-soft text-warn"} ${fresh ? "animate-rise" : ""}`}>
      <MessageCircle className="size-3.5" aria-hidden />
      {ok ? `WhatsApp ${status}` : status === "window_closed" ? "WhatsApp window closed — share the link" : `WhatsApp ${status}${error ? `: ${error}` : ""}`}
    </p>
  );
}

function OpenJobSummary({ job }: { job: JobDetail }) {
  const { lang } = useT();
  const returns = job.state.returns;
  return (
    <Card className="p-5">
      <p className="text-xs font-bold uppercase tracking-[0.16em] text-muted">{{ en: "With him now", hi: "अभी उनके पास", kn: "ಈಗ ಅವರ ಬಳಿ", te: "ఇప్పుడు వారి దగ్గర" }[lang]}</p>
      <p className="mt-2 num font-display text-4xl font-semibold">{(job.gold_held_mg / 1000).toFixed(3)} <span className="text-lg text-muted">g</span></p>
      {returns.length > 0 && <p className="mt-2 text-sm text-muted">{returns.length} partial return{returns.length > 1 ? "s" : ""} logged</p>}
      {job.state.notes.length > 0 && (
        <ul className="mt-4 space-y-2">
          {job.state.notes.slice(-3).map((n) => (
            <li key={n.seq} className="rounded-xl bg-paper-deep/60 px-3 py-2 text-sm text-ink-soft" lang="hi">“{n.text}”</li>
          ))}
        </ul>
      )}
    </Card>
  );
}
