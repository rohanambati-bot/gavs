"use client";

import { ArrowLeft, Scale } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { useSWRConfig } from "swr";
import { ScalePhotoButton } from "@/components/owner/scale-photo";
import { Button } from "@/components/ui/button";
import { Checkbox, Field, GramsInput } from "@/components/ui/field";
import { Card, Empty, KeyValue, Skeleton, Weight } from "@/components/ui/primitives";
import { toast } from "@/components/ui/toast";
import { api, errorText } from "@/lib/api";
import { formatPaise, gramsToMg, itemName } from "@/lib/format";
import { useJob, useToday } from "@/lib/hooks";
import { useT } from "@/lib/i18n";

type Part = "piece_g" | "stones_g" | "scrap_g" | "dust_g";

export function ReturnScreen() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { mutate } = useSWRConfig();
  const { t, lang } = useT();
  const { data: job } = useJob(id);
  const { data: today } = useToday();
  const [w, setW] = useState<Record<Part, string>>({ piece_g: "", stones_g: "", scrap_g: "", dust_g: "" });
  const [photos, setPhotos] = useState<Record<string, string>>({});
  const [final, setFinal] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!job) return <Skeleton className="h-96" />;
  if (job.state.closed_seq !== null) {
    return <Empty title="This job is already closed."><Link href={`/jobs/${id}`} className="font-semibold text-bahi">Open the job</Link></Empty>;
  }

  const mg = (k: Part) => gramsToMg(w[k] || "0") ?? 0;
  const earlier = job.state.returns.reduce((s, r) => s + r.piece_mg - r.stones_mg + r.scrap_mg + r.dust_mg, 0);
  const returned = earlier + mg("piece_g") - mg("stones_g") + mg("scrap_g") + mg("dust_g");
  const actual = job.issued_mg - returned;
  const agreed = Math.round((job.issued_mg * job.wastage_bp) / 10000);
  const excess = actual - agreed;
  const rate = today?.rates.find((r) => r.karat === job.karat);
  const value = rate && excess > 0 ? Math.round((excess * rate.paise_per_g) / 1000) : 0;
  const anything = mg("piece_g") + mg("scrap_g") + mg("dust_g") > 0;
  const stonesTooHeavy = mg("stones_g") > mg("piece_g");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!anything || stonesTooHeavy) return;
    setBusy(true);
    setError(null);
    try {
      await api(`/api/jobs/${id}/returns`, { body: { ...w, piece_g: w.piece_g || "0", stones_g: w.stones_g || "0",
        scrap_g: w.scrap_g || "0", dust_g: w.dust_g || "0", final, photo_ids: photos } });
      mutate((k) => typeof k === "string" && (k === "/api/today" || k.includes(id) || k === "/api/jobs"));
      toast(final ? "Loss checked. Review it and settle." : "Partial return logged.");
      router.push(`/jobs/${id}`);
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  }

  const row = (k: Part, label: string, hint?: string) => (
    <Field label={label} htmlFor={k} hint={hint}>
      <div className="flex gap-2">
        <div className="flex-1"><GramsInput id={k} value={w[k]} onChange={(v) => setW((x) => ({ ...x, [k]: v }))} invalid={k === "stones_g" && stonesTooHeavy} /></div>
        <ScalePhotoButton compact onRead={(g, pid) => { if (g) setW((x) => ({ ...x, [k]: g })); setPhotos((p) => ({ ...p, [k]: pid })); }} />
      </div>
    </Field>
  );

  return (
    <div className="mx-auto max-w-5xl">
      <Link href={`/jobs/${id}`} className="mb-4 inline-flex items-center gap-1.5 text-sm font-semibold text-muted hover:text-ink">
        <ArrowLeft className="size-4" aria-hidden /> #{job.job_no} · {job.karigar.name}
      </Link>
      <h1 className="font-display text-[2rem] font-semibold tracking-tight">{t("return.title")}</h1>
      <p className="mt-1 text-muted">{itemName(job.item, lang)} · {job.karat}K · issued <Weight mg={job.issued_mg} size="sm" /> · {job.wastage_bp / 100}% wastage</p>

      <form data-tour="return-form" onSubmit={submit} className="mt-6 grid gap-6 lg:grid-cols-[1fr_360px]">
        <Card className="space-y-5 p-5 sm:p-6">
          {row("piece_g", t("return.piece"), "Gross weight of the finished piece, with any stones in it.")}
          {row("stones_g", t("return.stones"), stonesTooHeavy ? "Stones can't weigh more than the piece." : "Weighed separately and taken off the piece.")}
          <div className="grid gap-5 sm:grid-cols-2">
            {row("scrap_g", t("return.scrap"))}
            {row("dust_g", t("return.dust"), "Counted at gross weight until the refiner reports.")}
          </div>
          {job.state.returns.length > 0 && (
            <p className="rounded-xl bg-info-soft px-3 py-2 text-sm text-info">Earlier returns on this job: <Weight mg={earlier} size="sm" /></p>
          )}
          <Checkbox checked={final} onChange={setFinal}>{t("return.final")}</Checkbox>
          {error && <p role="alert" className="rounded-xl bg-bad-soft px-3 py-2 text-sm font-medium text-bad">{error}</p>}
        </Card>

        <aside className="lg:sticky lg:top-8 lg:self-start">
          <Card className="ruled p-5">
            <p className="flex items-center gap-2 text-xs font-bold uppercase tracking-[0.16em] text-muted"><Scale className="size-4" aria-hidden /> Preview</p>
            <dl className="mt-3">
              <KeyValue label={t("loss.issued")}><Weight mg={job.issued_mg} /></KeyValue>
              <KeyValue label={t("loss.returned")}><Weight mg={returned} /></KeyValue>
              <KeyValue label={t("loss.actual")}><Weight mg={actual} /></KeyValue>
              <KeyValue label={t("loss.agreed")}><Weight mg={agreed} /></KeyValue>
            </dl>
            <div className={`mt-3 rounded-xl px-4 py-3 ${!anything ? "bg-paper-deep/60" : excess > 0 ? "bg-bad-soft" : "bg-ok-soft"}`}>
              <p className="text-sm font-semibold text-muted">{excess > 0 ? t("loss.excess") : t("loss.within")}</p>
              <p className="mt-0.5 flex items-baseline gap-3">
                <Weight mg={anything ? Math.abs(excess) : null} size="lg" className={excess > 0 ? "text-bad" : "text-ok"} />
                {anything && excess > 0 && rate && <span className="num text-xl font-semibold">{formatPaise(value)}</span>}
              </p>
              {!final && anything && <p className="mt-1 text-xs text-muted">Partial: the loss is only checked when the job closes.</p>}
            </div>
            <Button type="submit" size="lg" full className="mt-4" loading={busy} disabled={!anything || stonesTooHeavy}>
              {final ? t("return.submit") : t("return.submit_partial")}
            </Button>
            <p className="mt-2 text-center text-xs text-muted">The server checks the numbers in milligrams and saves the rate it used.</p>
          </Card>
        </aside>
      </form>
    </div>
  );
}
