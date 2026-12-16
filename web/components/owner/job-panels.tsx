"use client";

import { CheckCircle2, Coins, Hourglass, ShieldAlert, Smartphone } from "lucide-react";
import Link from "next/link";
import { useRef, useState } from "react";
import { useSWRConfig } from "swr";
import { Button } from "@/components/ui/button";
import { Field, GramsInput, Input, RupeesInput, Segmented, Select, Textarea } from "@/components/ui/field";
import { Card, KeyValue, Money } from "@/components/ui/primitives";
import { QR } from "@/components/ui/qr";
import { Sheet } from "@/components/ui/sheet";
import { toast } from "@/components/ui/toast";
import { api, errorText } from "@/lib/api";
import { daysBetween, formatMg, formatPaise, istDate } from "@/lib/format";
import { useMe } from "@/lib/hooks";
import { useT } from "@/lib/i18n";
import { newIdempotencyKey } from "@/lib/offline";
import { updatePracticeTour } from "@/lib/practice-tour";
import type { JobDetail } from "@/lib/types";

function useRefresh(jobId: string) {
  const { mutate } = useSWRConfig();
  const jobKey = `/api/jobs/${jobId}`;
  return async (confirmed?: JobDetail) => {
    if (confirmed) await mutate(jobKey, confirmed, { revalidate: false });
    return mutate((k) => typeof k === "string" && (!confirmed || k !== jobKey) &&
      (k === "/api/today" || k.includes(jobId) || k === "/api/jobs" || k === "/api/karigars"));
  };
}

/** Owner picks how to settle and approves it; the karigar must approve too before anything changes. */
export function SettlementPanel({ job }: { job: JobDetail }) {
  const { t } = useT();
  const refresh = useRefresh(job.id);
  const loss = job.state.loss!;
  const st = job.state.settlement;
  const excess = Math.max(loss.excess_mg, 0);
  const value = Math.max(loss.excess_value_paise, 0);
  const [option, setOption] = useState<"absorb" | "gold_back" | "adjust_pay">(excess > 0 ? "adjust_pay" : "absorb");
  const [busy, setBusy] = useState(false);
  const cap = Math.min(value, job.labour_paise);

  if (st && !st.dispute) {
    const both = Boolean(st.approvals.owner && st.approvals.karigar);
    return (
      <Card data-tour="settlement-owner" className="p-5">
        <p className="text-xs font-bold uppercase tracking-[0.16em] text-muted">{t("settle.title")}</p>
        <div className="mt-3 flex items-center gap-3">
          {both ? <CheckCircle2 className="size-7 text-ok" aria-hidden /> : <Hourglass className="size-7 text-gold" aria-hidden />}
          <div>
            <p className="font-semibold">{both ? t("settle.done") : t("settle.waiting")}</p>
            <p className="text-sm text-muted">
              {t(`settle.${st.option}` as const)}
              {st.adjust_paise ? ` · ${formatPaise(-st.adjust_paise)}` : ""}
              {st.gold_back_mg ? ` · ${formatMg(st.gold_back_mg)}` : ""}
            </p>
          </div>
        </div>
        <div className="mt-4 grid grid-cols-2 gap-2 text-sm">
          <Approval who={t("settle.shop")} done={Boolean(st.approvals.owner)} />
          <Approval who={t("settle.karigar")} done={Boolean(st.approvals.karigar)} />
        </div>
      </Card>
    );
  }

  async function approve() {
    setBusy(true);
    const startedAt = Date.now();
    updatePracticeTour(tour => tour.mode === "active" && tour.stage === 4 && tour.job === job.id
      ? { ...tour, settlementStartedAt: startedAt } : tour);
    try {
      const confirmed = await api<JobDetail>(`/api/jobs/${job.id}/settlement`, { body: { option } });
      toast(t("settle.approved_toast"));
      void refresh(confirmed);
    } catch (e) {
      toast(errorText(e), "bad");
    } finally {
      setBusy(false);
    }
  }

  const options = [
    ...(excess > 0 ? [{ value: "adjust_pay" as const, label: t("settle.adjust_pay"), hint: `${formatPaise(cap)} ${cap < value ? t("settle.capped") : ""}` }] : []),
    ...(excess > 0 ? [{ value: "gold_back" as const, label: t("settle.gold_back"), hint: formatMg(excess) }] : []),
    { value: "absorb" as const, label: t("settle.absorb"), hint: excess > 0 ? formatPaise(0) : "" },
  ];

  return (
    <Card data-tour="settlement-owner" className="p-5">
      <p className="text-xs font-bold uppercase tracking-[0.16em] text-muted">{t("settle.title")}</p>
      <p className="mt-1 text-sm text-muted">{t("settle.subtitle")}</p>
      {st?.dispute && (
        <p data-tour="settlement-blocked" role="status" className="mt-3 flex items-start gap-2 rounded-xl bg-bad-soft px-3 py-2 text-sm text-bad">
          <ShieldAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span><strong className="block">{t("jury.blocked")}</strong>{st.dispute.text && <>“{st.dispute.text}”</>}</span>
        </p>
      )}
      <div role="radiogroup" aria-label={t("settle.title")} className="mt-4 space-y-2">
        {options.map((o) => (
          <button key={o.value} type="button" role="radio" aria-checked={option === o.value} onClick={() => setOption(o.value)}
            className={`flex w-full items-center justify-between gap-3 rounded-xl border px-4 py-3 text-left transition ${option === o.value ? "border-bahi bg-bahi-soft/60" : "border-line-strong bg-white hover:border-ink/30"}`}>
            <span>
              <span className="block font-semibold">{o.label}</span>
              <span className="block text-xs text-muted">{o.value === "adjust_pay" ? t("settle.adjust_hint") : o.value === "gold_back" ? t("settle.gold_back_hint") : t("settle.absorb_hint")}</span>
            </span>
            <span className="num text-sm font-semibold text-ink-soft">{o.hint}</span>
          </button>
        ))}
      </div>
      <dl className="mt-4 border-t border-line pt-3">
        <KeyValue label={t("job.detail.labour")}><Money paise={job.labour_paise} /></KeyValue>
        {option === "adjust_pay" && <KeyValue label={t("job.detail.adjustment")}><span className="num font-semibold text-bad">−{formatPaise(cap)}</span></KeyValue>}
        <KeyValue label={t("settle.he_gets")} strong><Money paise={job.labour_paise - (option === "adjust_pay" ? cap : 0)} className="text-lg" /></KeyValue>
      </dl>
      <Button className="mt-4" full size="lg" loading={busy} onClick={approve}>{t("settle.approve")}</Button>
    </Card>
  );
}

function Approval({ who, done }: { who: string; done: boolean }) {
  return (
    <div className={`flex items-center gap-2 rounded-xl border px-3 py-2 ${done ? "border-ok/30 bg-ok-soft text-ok" : "border-dashed border-line-strong text-faint"}`}>
      {done ? <CheckCircle2 className="size-4" aria-hidden /> : <Hourglass className="size-4" aria-hidden />}
      <span className="font-semibold">{who}</span>
    </div>
  );
}

export function PaymentsPanel({ job, today }: { job: JobDetail; today: string }) {
  const { data: me } = useMe();
  const { t } = useT();
  const refresh = useRefresh(job.id);
  const [open, setOpen] = useState(false);
  const [match, setMatch] = useState<{ seq: number; reference: string } | null>(null);
  const [matching, setMatching] = useState(false);
  const owed = job.owed_paise;
  const [amount, setAmount] = useState("");
  const [date, setDate] = useState(today);
  const [method, setMethod] = useState<"cash" | "upi" | "bank" | "other">("upi");
  const [reference, setReference] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const st = job.state.settlement;

  const paymentAttempt = useRef<{ payload: string; key: string } | null>(null);

  async function pay() {
    setBusy(true);
    setError(null);
    try {
      const body = { amount_rupees: amount, date, method, reference: reference || null };
      const payload = JSON.stringify([job.id, body]);
      if (paymentAttempt.current?.payload !== payload) {
        paymentAttempt.current = { payload, key: newIdempotencyKey() };
      }
      await api(`/api/jobs/${job.id}/payments`, { body, headers: { "Idempotency-Key": paymentAttempt.current.key } });
      paymentAttempt.current = null;
      toast(t("pay.recorded", { amount: formatPaise(Math.round(Number(amount) * 100)) }));
      setOpen(false);
      refresh();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  async function matchStatement() {
    if (!match) return;
    setMatching(true);
    try {
      await api(`/api/jobs/${job.id}/payments/${match.seq}/bank-match`, {
        body: { statement_reference: match.reference },
      });
      setMatch(null);
      refresh();
    } catch (err) {
      toast(errorText(err), "bad");
    } finally {
      setMatching(false);
    }
  }

  return (
    <Card data-tour="payments" className="p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-muted">{t("job.detail.payments")}</p>
          {owed === null ? (
            <p className="mt-2 text-sm text-muted">{t("job.detail.not_settled")}</p>
          ) : (
            <>
              <p className="mt-2 text-sm text-muted">{t("job.detail.owed")}</p>
              <Money paise={owed} className={`text-3xl ${owed > 0 ? "text-ink" : "text-ok"}`} />
            </>
          )}
        </div>
        {owed !== null && owed > 0 && (
          <Button icon={<Coins className="size-4" />} onClick={() => { setAmount((owed / 100).toFixed(2).replace(/\.00$/, "")); setDate(today); setError(null); setOpen(true); }}>
            {t("job.detail.record_payment")}
          </Button>
        )}
      </div>
      <PayWait job={job} today={today} />
      {owed !== null && owed > 0 && (
        <UpiPay job={job} owed={owed} onRecord={() => {
          setMethod("upi"); setAmount((owed / 100).toFixed(2).replace(/\.00$/, "")); setDate(today); setError(null); setOpen(true);
        }} />
      )}
      <dl className="mt-3 border-t border-line pt-2">
        <KeyValue label={t("job.detail.labour")}><Money paise={job.labour_paise} /></KeyValue>
        {st && st.adjust_paise !== 0 && <KeyValue label={t("job.detail.adjustment")}><span className="num font-semibold text-bad">{formatPaise(st.adjust_paise)}</span></KeyValue>}
        <KeyValue label={t("job.detail.paid")}><Money paise={job.paid_paise} /></KeyValue>
      </dl>
      {job.state.payments.length > 0 && (
        <ul className="mt-3 space-y-1.5">
          {job.state.payments.map((p) => (
            <li key={p.seq} className="space-y-2 rounded-lg bg-paper-deep/50 px-3 py-2 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span>#{p.payment_no} · {p.method.toUpperCase()} · {p.date}</span>
                <Money paise={p.amount_paise} />
              </div>
              <p className="text-xs text-muted">{[t("pay.recorded_shop"), p.confirmed && t("pay.confirmed_worker"),
                p.bank_match && t("pay.bank_matched")].filter(Boolean).join(" · ")}</p>
              {p.dispute && <p className="text-xs font-bold text-bad">{t("pay.disputed")}</p>}
              {me && !me.staff_name && !p.bank_match && (p.method === "upi" || p.method === "bank") && (
                <Button size="sm" variant="secondary" onClick={() => setMatch({ seq: p.seq, reference: "" })}>
                  {t("pay.match")}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      <Sheet open={match !== null} onClose={() => { if (!matching) setMatch(null); }} title={t("pay.match")}
        description={t("pay.match_hint")}
        footer={<Button full loading={matching} disabled={!match?.reference.trim()} onClick={matchStatement}>{t("common.save")}</Button>}>
        <Field label={t("pay.statement_reference")} htmlFor="statement-reference">
          <Input id="statement-reference" value={match?.reference ?? ""} maxLength={60}
            onChange={(e) => setMatch((current) => current && { ...current, reference: e.target.value })} />
        </Field>
      </Sheet>
      <Sheet open={open} onClose={() => setOpen(false)} title={t("job.detail.record_payment")}
        description={`#${job.job_no} · ${job.karigar.name}`}
        footer={<Button full size="lg" loading={busy} onClick={pay} disabled={!amount || !date}>{t("common.save")}</Button>}>
        <div className="space-y-4 pt-2">
          <Field label={t("pay.amount")} htmlFor="amt" error={error} hint={owed ? t("pay.owed_hint", { amount: formatPaise(owed, { exact: true }) }) : undefined}>
            <RupeesInput id="amt" value={amount} onChange={setAmount} />
          </Field>
          <Field label={t("pay.method")}>
            <Segmented label={t("pay.method")} value={method} onChange={setMethod}
              options={(["upi", "cash", "bank", "other"] as const).map((m) => ({ value: m, label: t(`pay.${m}`) }))} />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label={t("pay.date")} htmlFor="pdate"><Input id="pdate" type="date" max={today} value={date} onChange={(e) => setDate(e.target.value)} /></Field>
            <Field label={t("pay.reference")} htmlFor="pref" optional={t("common.optional")}>
              <Input id="pref" value={reference} maxLength={60} onChange={(e) => setReference(e.target.value)} placeholder={t("pay.ref_placeholder")} />
            </Field>
          </div>
        </div>
      </Sheet>
    </Card>
  );
}

/** A upi:// link opens the owner's own UPI app with the karigar's ID and the amount filled in. The app never moves money. */
export function upiLink(vpa: string, name: string, paise: number, jobNo: number): string {
  return `upi://pay?pa=${encodeURIComponent(vpa)}&pn=${encodeURIComponent(name)}&am=${(paise / 100).toFixed(2)}&cu=INR` +
    `&tn=${encodeURIComponent(`Job ${jobNo} labour`)}`;
}

function UpiPay({ job, owed, onRecord }: { job: JobDetail; owed: number; onRecord: () => void }) {
  const { t } = useT();
  const vpa = job.karigar.upi_id;
  if (!vpa) {
    return (
      <p className="mt-3 rounded-xl bg-paper-deep/50 px-3 py-2 text-sm">
        <Link href={`/karigars/${job.karigar.id}`} className="font-semibold text-bahi hover:underline">{t("pay.upi_missing", { name: job.karigar.name })}</Link>
      </p>
    );
  }
  const href = upiLink(vpa, job.karigar.name, owed, job.job_no);
  return (
    <div className="mt-4 rounded-xl border border-gold/40 bg-gold-soft/50 p-3.5" data-tour="upi">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
        <div className="min-w-0 flex-1 space-y-2">
          <a href={href} className="inline-flex h-11 items-center gap-2 rounded-xl bg-bahi px-4 text-[15px] font-semibold text-white shadow-[inset_0_-2px_0_rgb(0_0_0/0.18)] hover:bg-bahi-deep">
            <Smartphone className="size-4" aria-hidden /> {t("pay.upi_button", { amount: formatPaise(owed, { exact: owed % 100 !== 0 }) })}
          </a>
          <p className="text-xs text-muted">{t("pay.upi_hint")}</p>
          <p className="break-all text-xs font-semibold text-ink-soft">{vpa}</p>
          <Button size="sm" variant="secondary" onClick={onRecord}>{t("pay.upi_record")}</Button>
        </div>
        <div className="hidden flex-col items-center gap-1 sm:flex">
          <QR value={href} size={120} label={t("pay.upi_scan")} />
          <p className="max-w-[9rem] text-center text-[11px] leading-tight text-muted">{t("pay.upi_scan")}</p>
        </div>
      </div>
    </div>
  );
}

/** How long the karigar has waited for his labour since both sides settled, or how long it took. */
function PayWait({ job, today }: { job: JobDetail; today: string }) {
  const { t } = useT();
  const s = job.state;
  if (!s.settled_at || !today) return null;
  const settled = istDate(s.settled_at);
  if (s.status === "paid" && s.paid_at) {
    const n = Math.max(daysBetween(settled, istDate(s.paid_at)), 0);
    return <p className="mt-2 text-sm text-muted">{n === 0 ? t("pay.paid_same_day") : t("pay.paid_in", { n })}</p>;
  }
  const n = Math.max(daysBetween(settled, today), 0);
  if ((job.owed_paise ?? 0) <= 0 || n < 1) return null;
  return <p className={`mt-2 text-sm font-semibold ${n >= 3 ? "text-bad" : "text-warn"}`}>{t("pay.waiting_days", { n })}</p>;
}

export function TopUpSheet({ job, open, onClose }: { job: JobDetail; open: boolean; onClose: () => void }) {
  const { t } = useT();
  const refresh = useRefresh(job.id);
  const [weight, setWeight] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function submit() {
    setBusy(true);
    setError(null);
    try {
      const updated = await api<JobDetail>(`/api/jobs/${job.id}/top-up`, { body: { weight_g: weight } });
      toast(t(updated.state.term_changes?.some((p) => p.status === "pending") ? "terms.pending" : "topup.done"));
      onClose();
      refresh();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Sheet open={open} onClose={onClose} title={t("job.detail.top_up")} description={t("topup.desc")}
      footer={<Button full size="lg" loading={busy} disabled={!weight} onClick={submit}>{t("job.detail.top_up")}</Button>}>
      <Field label={t("job.new.weight")} htmlFor="tw" error={error}><GramsInput id="tw" value={weight} onChange={setWeight} /></Field>
    </Sheet>
  );
}

/** Mistakes are never overwritten: a correction is a new entry pointing at the old one. */
export function CorrectionSheet({ job, open, onClose }: { job: JobDetail; open: boolean; onClose: () => void }) {
  const { t } = useT();
  const refresh = useRefresh(job.id);
  const targets = [
    ...(job.state.closed_seq === null ? job.state.issues.map((i) => ({ seq: i.seq, label: t(i.kind === "issue" ? "correct.issue_label" : "correct.topup_label", { weight: formatMg(i.gross_mg), seq: i.seq }), kind: "issue" as const })) : []),
    ...job.state.returns.map((r) => ({ seq: r.seq, label: t("correct.return_label", { n: r.return_no, weight: formatMg(r.piece_mg), seq: r.seq }), kind: "return" as const })),
  ];
  const [target, setTarget] = useState<number | "">(targets[0]?.seq ?? "");
  const [field, setField] = useState("weight_g");
  const [value, setValue] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const kind = targets.find((x) => x.seq === target)?.kind ?? "issue";
  const fields = kind === "issue"
    ? [["weight_g", t("correct.f_weight")], ["wastage_pct", t("correct.f_wastage")], ["labour_rupees", t("correct.f_labour")]]
    : [["piece_g", t("return.piece")], ["stones_g", t("return.stones")], ["scrap_g", t("return.scrap")], ["dust_g", t("return.dust")], ["dust_recovered_fine_g", t("correct.f_refined")]];

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      const updated = await api<JobDetail>(`/api/jobs/${job.id}/corrections`, { body: { target_seq: target, reason, [field]: value } });
      toast(t(updated.state.term_changes?.some((p) => p.status === "pending") ? "terms.pending" : kind === "issue" ? "correct.done_issue" : "correct.done_return"));
      onClose();
      refresh();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Sheet open={open} onClose={onClose} title={t("job.detail.correct")}
      description={t("correct.desc")}
      footer={<Button full size="lg" loading={busy} disabled={!target || !value || reason.trim().length < 3} onClick={submit}>{t("common.save")}</Button>}>
      <div className="space-y-4 pt-2">
        <Field label={t("correct.entry")} htmlFor="ct">
          <Select id="ct" value={target} onChange={(e) => { setTarget(Number(e.target.value)); setField(targets.find((x) => x.seq === Number(e.target.value))?.kind === "issue" ? "weight_g" : "piece_g"); }}>
            {targets.map((x) => <option key={x.seq} value={x.seq}>{x.label}</option>)}
          </Select>
        </Field>
        <Field label={t("correct.what")} htmlFor="cf">
          <Select id="cf" value={field} onChange={(e) => { setField(e.target.value); setValue(""); }}>
            {fields.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </Select>
        </Field>
        <Field label={t("correct.value")} htmlFor="cv">
          {field.endsWith("_g") ? <GramsInput id="cv" value={value} onChange={setValue} /> :
            <Input id="cv" inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value.replace(/[^\d.]/g, ""))} />}
        </Field>
        <Field label={t("correct.why")} htmlFor="cr" error={error}>
          <Textarea id="cr" value={reason} onChange={(e) => setReason(e.target.value)} rows={2} maxLength={300} placeholder={t("correct.why_placeholder")} />
        </Field>
      </div>
    </Sheet>
  );
}
