"use client";

import { ArrowLeft, Check, MessageCircle, PackageOpen, PencilLine, PhoneCall, Plus, Printer } from "lucide-react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { useSWRConfig } from "swr";
import { AgentDeskCard } from "@/components/owner/agent-desk";
import { CallTranscript } from "@/components/owner/call-transcript";
import { JobCallBar, useLiveCall } from "@/components/owner/job-call-bar";
import { DateChangeCard } from "@/components/owner/date-change";
import { CorrectionSheet, PaymentsPanel, SettlementPanel, TopUpSheet } from "@/components/owner/job-panels";
import { RefinerPanel } from "@/components/owner/refiner-panel";
import { Timeline } from "@/components/owner/timeline";
import { LossCard } from "@/components/parchi/loss-card";
import { TermChanges } from "@/components/parchi/term-changes";
import { ParchiSlip } from "@/components/parchi/slip";
import { Button, ButtonLink } from "@/components/ui/button";
import { MoreMenu } from "@/components/ui/menu";
import { Card, CopyButton, Empty, SectionTitle, Skeleton } from "@/components/ui/primitives";
import { QR } from "@/components/ui/qr";
import { Flags, StatusPill } from "@/components/ui/status";
import { toast } from "@/components/ui/toast";
import { api, errorText } from "@/lib/api";
import { fmtDate, formatMg, formatPaise, itemName } from "@/lib/format";
import { useJob, useMe, useToday } from "@/lib/hooks";
import { type Key, useT } from "@/lib/i18n";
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
  const [demoPhoneUrl, setDemoPhoneUrl] = useState<string | null>(null);
  const { line, callId, call } = useLiveCall(id, Boolean(me?.live_phone));
  const heard = call?.transcript.length ?? 0;
  useEffect(() => { if (heard) void mutate(); }, [heard, call?.status, mutate]); // each turn may have changed the job

  if (error) return <Empty title={errorText(error)}><Link href="/jobs" className="font-semibold text-bahi">{t("nav.jobs")}</Link></Empty>;
  if (!job) return <div className="space-y-4"><Skeleton className="h-10 w-72" /><Skeleton className="h-80" /></div>;

  const s = job.state;
  const open = s.closed_seq === null;
  const pending = s.due_proposals.findLast((p) => p.status === "pending");
  const versionEvent = job.timeline.find((e) => e.seq === s.version_seq);
  const confirmEvent = s.confirmations.length ? job.timeline.find((e) => e.seq === s.confirmations.at(-1)!.seq) : undefined;
  const whatsapp = job.messages.filter((m) => m.kind.startsWith("parchi_")).at(-1);
  const latestNotice = job.messages.filter((m) => m.direction === "out" && m.to_role === "karigar").at(-1);
  const todayIso = today?.today ?? "";
  // What the live practice call changed, shown in place on this job: the events it wrote and its date proposal.
  const fromCall = new Set(callId ? job.timeline.filter((e) => e.payload.call_id === callId).map((e) => e.seq) : []);
  const callProposal = callId && pending?.call_id === callId ? pending : undefined;
  const extra: { label: string; icon: React.ReactNode; onSelect: () => void; ghost?: boolean }[] = [
    ...(open ? [{ label: t("job.detail.top_up"), icon: <Plus className="size-4" aria-hidden />, onSelect: () => setTopUp(true) }] : []),
    ...(s.status !== "settled" && s.status !== "paid"
      ? [{ label: t("job.detail.correct"), icon: <PencilLine className="size-4" aria-hidden />, onSelect: () => setCorrect(true), ghost: true }] : []),
    { label: t("job.detail.print"), icon: <Printer className="size-4" aria-hidden />, onSelect: () => window.print(), ghost: true },
  ];

  async function callNow() {
    setCalling(true);
    try {
      const r = await api<{ call_id: string; transport: string; phone_url?: string }>(`/api/jobs/${job!.id}/calls`, { body: { purpose: "manual" } });
      if (r.phone_url) setDemoPhoneUrl(r.phone_url.replace(/^https?:\/\/[^/]+/, ""));
      toast(t("job.detail.calling", { name: job!.karigar.name }), "info");
      mutate();
    } catch (e) {
      toast(errorText(e), "bad");
    } finally {
      setCalling(false);
    }
  }

  return (
    <div data-jury="owner-record" className="space-y-6">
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
          {(whatsapp || latestNotice) && (
            <div className="flex flex-wrap gap-2">
              {whatsapp && <WhatsAppStatus label={t("wa.receipt")} message={whatsapp} fresh={fresh} />}
              {latestNotice && latestNotice.id !== whatsapp?.id &&
                <WhatsAppStatus label={t("wa.latest")} message={latestNotice} fresh={false} />}
            </div>
          )}
          {/* The next step for this job comes first; on a phone the rest sit under More. */}
          <div className="flex flex-wrap gap-2">
            {open && <ButtonLink data-tour="begin-return" href={`/jobs/${job.id}/return`} icon={<PackageOpen className="size-4" />}>{t("job.detail.log_return")}</ButtonLink>}
            {open && <Button variant="secondary" loading={calling} onClick={callNow} icon={<PhoneCall className="size-4" />}>{t("job.detail.call_now")}</Button>}
            <div className="hidden gap-2 lg:flex">
              {extra.map((a) => (
                <Button key={a.label} variant={a.ghost ? "ghost" : "secondary"} onClick={a.onSelect} icon={a.icon}>{a.label}</Button>
              ))}
            </div>
            <MoreMenu className="lg:hidden" label={t("common.more")} items={extra} />
          </div>
        </div>
        <Stepper status={job.status} />
      </div>

      {demoPhoneUrl && (
        <div className="no-print flex flex-wrap items-center gap-3 rounded-xl border border-ok/30 bg-ok-soft/60 px-4 py-2.5 text-sm">
          <PhoneCall className="size-4 text-ok" aria-hidden />
          <span className="font-semibold text-ok">{t("job.detail.calling", { name: job.karigar.name })}</span>
          <Link href={demoPhoneUrl} target="_blank" className="font-semibold text-bahi hover:underline">{t("job.detail.open_phone")} ↗</Link>
        </div>
      )}

      <TermChanges changes={s.term_changes} endpoint={`/api/jobs/${job.id}/term-change`} onChanged={() => mutate()} />

      {line && <JobCallBar line={line} call={call} />}

      {pending && <div data-glow={callProposal ? "true" : undefined} data-tour={callProposal ? "call-approve" : undefined}
        className={callProposal ? "live-glow rounded-2xl" : ""}>
        {callProposal && <p className="px-4 pt-3 text-sm font-semibold text-gold">Asked on the call · waiting for owner</p>}
        <DateChangeCard jobId={job.id} jobNo={job.job_no} karigar={job.karigar.name} proposal={pending}
          approveLabel={callProposal ? "Approve as owner" : undefined} />
      </div>}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="space-y-6">
          {callProposal && <p data-glow="true" className="live-glow rounded-xl bg-gold-soft/60 px-4 py-2 text-sm">
            <strong>Due date on this parchi:</strong> {fmtDate(job.due_date, lang)} → {fmtDate(callProposal.new_date, lang)}
            {" "}· waiting for owner
          </p>}
          <ParchiSlip lang={lang} d={{
            shopName: me?.name ?? "", karigarName: job.karigar.name, jobNo: job.job_no,
            receiptId: `HGH-${String(job.job_no).padStart(4, "0")}-${s.version_seq}`, item: job.item, karat: job.karat,
            fineness: job.fineness, issuedMg: job.issued_mg, fineMg: job.fine_mg, topUps: s.issues.map((i) => i.gross_mg),
            wastageBp: job.wastage_bp, labourPaise: job.labour_paise, dueDate: job.due_date,
            issuedAt: versionEvent?.created_at ?? s.issued_at, issueCode: versionEvent?.receipt_code ?? null,
            confirmed: s.confirmed_seq !== null && s.status !== "issued", confirmedAt: confirmEvent?.created_at ?? null,
            confirmCode: confirmEvent?.receipt_code ?? null, disputed: s.status === "disputed",
          }} />

          {job.challan && <Challan c={job.challan} shop={me?.name ?? ""} karigar={job.karigar.name} />}

          {s.status === "disputed" && s.disputes.filter((d) => !d.resolved_by_seq).map((d) => (
            <div key={d.seq} className="rounded-2xl border border-bad/30 bg-bad-soft/60 p-4">
              <p className="font-semibold text-bad">{job.karigar.name}: “{d.text || t("job.detail.voice_note")}”</p>
              <p className="mt-1 text-sm text-ink-soft">{t("job.detail.dispute_help")}</p>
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
                <p className="text-sm text-muted">{t("job.detail.scan_hint")}</p>
                <div className="flex flex-wrap justify-center gap-2 sm:justify-start">
                  <CopyButton text={job.parchi_url} label={t("common.copy")} done={t("common.copied")} />
                  <a href={job.parchi_url} target="_blank" rel="noreferrer" className="inline-flex h-9 items-center rounded-lg px-3 text-sm font-semibold text-bahi hover:bg-bahi-soft">
                    {t("common.open")} ↗
                  </a>
                </div>
              </div>
            </Card>
          )}
        </div>

        <div className="space-y-6">
          {s.loss && <LossCard loss={s.loss} lang={lang} />}
          {s.loss && (s.status === "loss_checked" || s.status === "settled" || s.status === "paid") && <SettlementPanel job={job} />}
          {(s.status === "settled" || s.status === "paid" || s.status === "loss_checked") && <PaymentsPanel job={job} today={todayIso} />}
          {!s.loss && open && <OpenJobSummary job={job} glow={fromCall} />}
          <RefinerPanel job={job} />
          <AgentDeskCard jobId={job.id} />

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
        <Card className="p-5"><Timeline events={job.timeline} karigar={job.karigar.name} lang={lang} hideDisputeHeading={me?.demo}
          glow={(e) => fromCall.has(e.seq)} /></Card>
      </section>

      <TopUpSheet job={job} open={topUp} onClose={() => setTopUp(false)} />
      <CorrectionSheet job={job} open={correct} onClose={() => { setCorrect(false); globalMutate("/api/today"); }} />
    </div>
  );
}

function Stepper({ status }: { status: string }) {
  const { t } = useT();
  const at = Math.max(stepIndex(status), 0);
  const label = t(`status.${status}` as Key);
  return (
    <div className="mt-6">
      {/* Phones and tablets: one line and a bar, so no step name is cut to a letter. */}
      <div className="lg:hidden" role="group" aria-label={t("job.detail.progress")}>
        <p className="flex items-baseline justify-between gap-3 text-sm">
          <span className="font-semibold text-ink">{t("job.detail.step", { n: at + 1, total: STEPS.length })} · {label}</span>
        </p>
        <div className="mt-2 flex gap-1" aria-hidden>
          {STEPS.map((x, i) => <span key={x} className={`h-1.5 flex-1 rounded-full ${i <= at ? (status === "disputed" ? "bg-bad" : "bg-ok") : "bg-line-strong"}`} />)}
        </div>
      </div>
      <ol className="hidden items-center gap-1 lg:flex" aria-label={t("job.detail.progress")}>
        {STEPS.map((x, i) => {
          const done = i <= at;
          return (
            <li key={x} className="flex min-w-0 flex-1 items-center gap-1" aria-current={i === at ? "step" : undefined}>
              <span className={`flex size-6 shrink-0 items-center justify-center rounded-full text-[11px] font-bold ${done ? "bg-ok text-white" : "border border-line-strong bg-card text-muted"}`}>
                {done ? <Check className="size-3.5" strokeWidth={3} aria-label={t("common.done")} /> : i + 1}
              </span>
              <span className={`text-xs font-semibold ${done ? "text-ink" : "text-muted"}`}>{t(`status.${x}` as const)}</span>
              {i < STEPS.length - 1 && <span className={`mx-1 h-px min-w-3 flex-1 ${i < at ? "bg-ok" : "bg-line-strong"}`} aria-hidden />}
            </li>
          );
        })}
      </ol>
    </div>
  );
}

function WhatsAppStatus({ label, message, fresh }: { label: string; message: JobDetail["messages"][number]; fresh: boolean }) {
  const { t } = useT();
  const { status, provider, error } = message;
  const ready = ["delivered", "read"].includes(status) || (provider === "simulator" && status === "sent");
  const known = ["accepted", "sending", "sent", "delivered", "read", "queued", "failed", "unknown", "window_closed"];
  const text = provider === "simulator" && status === "sent" ? t("wa.simulated")
    : known.includes(status) ? t(`wa.${status}` as Key) : t("wa.unknown");
  return (
    <p role="status" title={error ?? undefined}
      className={`inline-flex flex-wrap items-center gap-1.5 rounded-xl px-2.5 py-1 text-xs font-semibold ${ready ? "bg-ok-soft text-ok" : "bg-warn-soft text-warn"} ${fresh ? "animate-rise" : ""}`}>
      <MessageCircle className="size-3.5" aria-hidden />
      <span>{label} · {text}</span>
    </p>
  );
}

function OpenJobSummary({ job, glow }: { job: JobDetail; glow: Set<number> }) {
  const { t } = useT();
  const returns = job.state.returns;
  return (
    <Card className="p-5">
      <p className="text-xs font-bold uppercase tracking-[0.16em] text-muted">{t("job.detail.with_him")}</p>
      <p className="mt-2 num font-display text-4xl font-semibold">{(job.gold_held_mg / 1000).toFixed(3)} <span className="text-lg text-muted">g</span></p>
      {returns.length > 0 && <p className="mt-2 text-sm text-muted">{t("job.detail.partials", { n: returns.length })}</p>}
      {job.state.notes.length > 0 && (
        <ul className="mt-4 space-y-2">
          {job.state.notes.slice(-3).map((n) => (
            <li key={n.seq} data-glow={glow.has(n.seq) ? "true" : undefined}
              className={`rounded-xl bg-paper-deep/60 px-3 py-2 text-sm text-ink-soft ${glow.has(n.seq) ? "live-glow" : ""}`}>
              {glow.has(n.seq) && <span className="block text-xs font-semibold text-gold">Said on the call</span>}“{n.text}”
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

/** Printed under the parchi only: the same handover as a job-work delivery challan, a draft for the CA. */
function Challan({ c, shop, karigar }: { c: NonNullable<JobDetail["challan"]>; shop: string; karigar: string }) {
  const { t, lang } = useT();
  return (
    <section className="print-only rounded-xl border border-dashed border-line-strong p-4 text-sm" aria-label={t("challan.title")}>
      <h2 className="font-semibold">{t("challan.title")}</h2>
      <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1">
        <dt className="text-muted">{t("challan.no")}</dt><dd className="num font-semibold">{c.no}</dd>
        <dt className="text-muted">{t("pay.date")}</dt><dd>{fmtDate(c.date, lang)} {c.date.slice(0, 4)}</dd>
        <dt className="text-muted">GSTIN</dt><dd>{c.gstin ?? t("challan.no_gstin")} · {shop}</dd>
        <dt className="text-muted">{t("job.new.karigar")}</dt><dd>{karigar}</dd>
        <dt className="text-muted">HSN</dt><dd>{c.hsn} · {c.description}</dd>
        <dt className="text-muted">{t("job.new.weight")}</dt><dd className="num">{formatMg(c.quantity_mg)} ({c.uqc})</dd>
        <dt className="text-muted">{t("challan.value")}</dt><dd className="num">{c.value_paise === null ? "—" : formatPaise(c.value_paise, { exact: true })}</dd>
      </dl>
      <p className="mt-2 text-xs text-muted">{t("challan.draft")}</p>
    </section>
  );
}
