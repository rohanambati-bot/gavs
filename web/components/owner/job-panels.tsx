"use client";

import { CheckCircle2, Coins, Hourglass, ShieldAlert } from "lucide-react";
import { useState } from "react";
import { useSWRConfig } from "swr";
import { Button } from "@/components/ui/button";
import { Field, GramsInput, Input, RupeesInput, Segmented, Select, Textarea } from "@/components/ui/field";
import { Card, KeyValue, Money } from "@/components/ui/primitives";
import { Sheet } from "@/components/ui/sheet";
import { toast } from "@/components/ui/toast";
import { api, errorText } from "@/lib/api";
import { formatMg, formatPaise } from "@/lib/format";
import { useT } from "@/lib/i18n";
import type { JobDetail } from "@/lib/types";

function useRefresh(jobId: string) {
  const { mutate } = useSWRConfig();
  return () => mutate((k) => typeof k === "string" && (k === "/api/today" || k.includes(jobId) || k === "/api/jobs" || k === "/api/karigars"));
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
      <Card className="p-5">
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
          <Approval who="Shop" done={Boolean(st.approvals.owner)} />
          <Approval who="Karigar" done={Boolean(st.approvals.karigar)} />
        </div>
      </Card>
    );
  }

  async function approve() {
    setBusy(true);
    try {
      await api(`/api/jobs/${job.id}/settlement`, { body: { option } });
      toast("Settlement approved and sent to the karigar for his approval");
      refresh();
    } catch (e) {
      toast(errorText(e), "bad");
    } finally {
      setBusy(false);
    }
  }

  const options = [
    ...(excess > 0 ? [{ value: "adjust_pay" as const, label: t("settle.adjust_pay"), hint: `${formatPaise(cap)} ${cap < value ? "(capped at labour)" : ""}` }] : []),
    ...(excess > 0 ? [{ value: "gold_back" as const, label: t("settle.gold_back"), hint: formatMg(excess) }] : []),
    { value: "absorb" as const, label: t("settle.absorb"), hint: excess > 0 ? formatPaise(0) : "" },
  ];

  return (
    <Card className="p-5">
      <p className="text-xs font-bold uppercase tracking-[0.16em] text-muted">{t("settle.title")}</p>
      <p className="mt-1 text-sm text-muted">{t("settle.subtitle")}</p>
      {st?.dispute && (
        <p className="mt-3 flex items-start gap-2 rounded-xl bg-bad-soft px-3 py-2 text-sm text-bad">
          <ShieldAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span><strong>{t("settle.disputed")}:</strong> “{st.dispute.text}”</span>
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
        <KeyValue label="He will be paid" strong><Money paise={job.labour_paise - (option === "adjust_pay" ? cap : 0)} className="text-lg" /></KeyValue>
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
  const { t } = useT();
  const refresh = useRefresh(job.id);
  const [open, setOpen] = useState(false);
  const owed = job.owed_paise;
  const [amount, setAmount] = useState("");
  const [date, setDate] = useState(today);
  const [method, setMethod] = useState<"cash" | "upi" | "bank" | "other">("upi");
  const [reference, setReference] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const st = job.state.settlement;

  async function pay() {
    setBusy(true);
    setError(null);
    try {
      await api(`/api/jobs/${job.id}/payments`, { body: { amount_rupees: amount, date, method, reference: reference || null } });
      toast(`Recorded ${formatPaise(Math.round(Number(amount) * 100))}. A receipt went to the karigar.`);
      setOpen(false);
      refresh();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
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
      <dl className="mt-3 border-t border-line pt-2">
        <KeyValue label={t("job.detail.labour")}><Money paise={job.labour_paise} /></KeyValue>
        {st && st.adjust_paise !== 0 && <KeyValue label={t("job.detail.adjustment")}><span className="num font-semibold text-bad">{formatPaise(st.adjust_paise)}</span></KeyValue>}
        <KeyValue label={t("job.detail.paid")}><Money paise={job.paid_paise} /></KeyValue>
      </dl>
      {job.state.payments.length > 0 && (
        <ul className="mt-3 space-y-1.5">
          {job.state.payments.map((p) => (
            <li key={p.seq} className="flex items-center justify-between rounded-lg bg-paper-deep/50 px-3 py-2 text-sm">
              <span>#{p.payment_no} · {p.method.toUpperCase()} · {p.date}</span>
              <span className="flex items-center gap-2">
                {p.dispute && <span className="rounded bg-bad-soft px-1.5 py-0.5 text-xs font-bold text-bad">Disputed</span>}
                <Money paise={p.amount_paise} />
              </span>
            </li>
          ))}
        </ul>
      )}
      <Sheet open={open} onClose={() => setOpen(false)} title={t("job.detail.record_payment")}
        description={`#${job.job_no} · ${job.karigar.name}`}
        footer={<Button full size="lg" loading={busy} onClick={pay} disabled={!amount || !date}>{t("common.save")}</Button>}>
        <div className="space-y-4 pt-2">
          <Field label={t("pay.amount")} htmlFor="amt" error={error} hint={owed ? `Owed: ${formatPaise(owed, { exact: true })}` : undefined}>
            <RupeesInput id="amt" value={amount} onChange={setAmount} />
          </Field>
          <Field label={t("pay.method")}>
            <Segmented label={t("pay.method")} value={method} onChange={setMethod}
              options={(["upi", "cash", "bank", "other"] as const).map((m) => ({ value: m, label: t(`pay.${m}`) }))} />
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label={t("pay.date")} htmlFor="pdate"><Input id="pdate" type="date" max={today} value={date} onChange={(e) => setDate(e.target.value)} /></Field>
            <Field label={t("pay.reference")} htmlFor="pref" optional={t("common.optional")}>
              <Input id="pref" value={reference} maxLength={60} onChange={(e) => setReference(e.target.value)} placeholder="UPI ref" />
            </Field>
          </div>
        </div>
      </Sheet>
    </Card>
  );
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
      await api(`/api/jobs/${job.id}/top-up`, { body: { weight_g: weight } });
      toast("More gold issued. A new parchi went to the karigar to confirm.");
      onClose();
      refresh();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Sheet open={open} onClose={onClose} title={t("job.detail.top_up")} description="He confirms this handover on WhatsApp too."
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
    ...(job.state.closed_seq === null ? job.state.issues.map((i) => ({ seq: i.seq, label: `${i.kind === "issue" ? "Issue" : "Top-up"} · ${formatMg(i.gross_mg)} (entry ${i.seq})`, kind: "issue" as const })) : []),
    ...job.state.returns.map((r) => ({ seq: r.seq, label: `Return ${r.return_no} · piece ${formatMg(r.piece_mg)} (entry ${r.seq})`, kind: "return" as const })),
  ];
  const [target, setTarget] = useState<number | "">(targets[0]?.seq ?? "");
  const [field, setField] = useState("weight_g");
  const [value, setValue] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const kind = targets.find((x) => x.seq === target)?.kind ?? "issue";
  const fields = kind === "issue"
    ? [["weight_g", "Gold weight"], ["wastage_pct", "Wastage %"], ["labour_rupees", "Labour ₹"]]
    : [["piece_g", "Piece"], ["stones_g", "Stones"], ["scrap_g", "Scrap"], ["dust_g", "Dust"], ["dust_recovered_fine_g", "Refiner: fine gold recovered from dust"]];

  async function submit() {
    setBusy(true);
    setError(null);
    try {
      await api(`/api/jobs/${job.id}/corrections`, { body: { target_seq: target, reason, [field]: value } });
      toast(kind === "issue" ? "Corrected. The karigar must confirm the new parchi." : "Corrected. The loss was checked again.");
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
      description="The original entry stays in the record. The correction is added after it, and the karigar sees both."
      footer={<Button full size="lg" loading={busy} disabled={!target || !value || reason.trim().length < 3} onClick={submit}>{t("common.save")}</Button>}>
      <div className="space-y-4 pt-2">
        <Field label="Entry" htmlFor="ct">
          <Select id="ct" value={target} onChange={(e) => { setTarget(Number(e.target.value)); setField(targets.find((x) => x.seq === Number(e.target.value))?.kind === "issue" ? "weight_g" : "piece_g"); }}>
            {targets.map((x) => <option key={x.seq} value={x.seq}>{x.label}</option>)}
          </Select>
        </Field>
        <Field label="What changes" htmlFor="cf">
          <Select id="cf" value={field} onChange={(e) => { setField(e.target.value); setValue(""); }}>
            {fields.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </Select>
        </Field>
        <Field label="Correct value" htmlFor="cv">
          {field.endsWith("_g") ? <GramsInput id="cv" value={value} onChange={setValue} /> :
            <Input id="cv" inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value.replace(/[^\d.]/g, ""))} />}
        </Field>
        <Field label="Why" htmlFor="cr" error={error}>
          <Textarea id="cr" value={reason} onChange={(e) => setReason(e.target.value)} rows={2} maxLength={300} placeholder="Re-weighed with the karigar present" />
        </Field>
      </div>
    </Sheet>
  );
}
