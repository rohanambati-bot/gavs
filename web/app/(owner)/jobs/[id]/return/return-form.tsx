"use client";

import { ArrowLeft, Scale } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { useSWRConfig } from "swr";
import { ScalePhotoButton } from "@/components/owner/scale-photo";
import { Button } from "@/components/ui/button";
import { Checkbox, Field, GramsInput, Input } from "@/components/ui/field";
import { Card, Empty, KeyValue, Skeleton, Weight } from "@/components/ui/primitives";
import { toast } from "@/components/ui/toast";
import { errorText } from "@/lib/api";
import { formatMg, formatPaise, gramsToMg, itemName } from "@/lib/format";
import { useJob, useMe, useToday } from "@/lib/hooks";
import { usePracticeTour } from "@/lib/practice-tour";
import { TOUR_COPY } from "@/components/tour/copy";
import { useT } from "@/lib/i18n";
import { sendOrQueue } from "@/lib/offline";
import type { JobDetail } from "@/lib/types";

type Part = "piece_g" | "stones_g" | "scrap_g" | "dust_g";

export function ReturnScreen() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { mutate } = useSWRConfig();
  const { t, lang } = useT();
  const { data: me } = useMe();
  const tour = usePracticeTour();
  const guided = me?.demo && tour?.mode === "active" && tour.stage === 4 && tour.job === id && tour.practice.shop_id === me.shop_id;
  const { data: job } = useJob(id);
  const { data: today } = useToday();
  const [w, setW] = useState<Record<Part, string>>({ piece_g: "", stones_g: "", scrap_g: "", dust_g: "" });
  const [huid, setHuid] = useState("");
  const [queued, setQueued] = useState(false);
  const [photos, setPhotos] = useState<Record<string, string>>({});
  const [final, setFinal] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!job) return <Skeleton className="h-96" />;
  if (job.state.closed_seq !== null) {
    return <Empty title={t("ret.closed")}><Link href={`/jobs/${id}`} className="font-semibold text-bahi">{t("ret.open_job")}</Link></Empty>;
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
  const huidBad = huid !== "" && !/^[A-Z0-9]{6}$/.test(huid);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!anything || stonesTooHeavy || huidBad || queued) return;
    setBusy(true);
    setError(null);
    try {
      const body = { ...w, piece_g: w.piece_g || "0", stones_g: w.stones_g || "0", scrap_g: w.scrap_g || "0",
        dust_g: w.dust_g || "0", final, photo_ids: photos, ...(huid ? { huid } : {}) };
      const jobKey = `/api/jobs/${id}`;
      const out = await sendOrQueue<JobDetail>("return", `${jobKey}/returns`, body, `#${job!.job_no} · ${job!.karigar.name}`,
        me?.demo === true, guided ? 5000 : undefined);
      if (!out.queued) await mutate(jobKey, out.result, { revalidate: false });
      void mutate((k) => typeof k === "string" && (out.queued || k !== jobKey) &&
        (k === "/api/today" || k.includes(id) || k === "/api/jobs" || k.startsWith("/api/agent/desk")));
      if (out.queued) {
        // No network: it waits on this phone and is sent with the same key when the network is back.
        toast(t("offline.saved_return"), "info");
        setQueued(true);
        setBusy(false);
        return;
      }
      toast(final ? t("ret.checked") : t("ret.partial"));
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
      <p className="mt-1 text-muted num">{t("ret.sub", { item: itemName(job.item, lang), karat: job.karat, weight: formatMg(job.issued_mg), pct: job.wastage_bp / 100 })}</p>

      <form data-tour="return-form" onSubmit={submit} className="mt-6 grid gap-6 lg:grid-cols-[1fr_360px]">
        <Card className="space-y-5 p-5 sm:p-6">
          {guided && !job.state.returns.length && <Button type="button" data-tour={anything ? undefined : "practice-return"} variant="secondary"
            onClick={() => {
              const scale = job.issued_mg / 62_400;
              setW({ piece_g: (52.310 * scale).toFixed(3), stones_g: "", scrap_g: (2.940 * scale).toFixed(3), dust_g: (0.538 * scale).toFixed(3) });
            }}>{TOUR_COPY[lang].practiceReturn}</Button>}
          {row("piece_g", t("return.piece"), t("ret.piece_hint"))}
          {row("stones_g", t("return.stones"), stonesTooHeavy ? t("ret.stones_heavy") : t("ret.stones_hint"))}
          <div className="grid gap-5 sm:grid-cols-2">
            {row("scrap_g", t("return.scrap"))}
            {row("dust_g", t("return.dust"), t("ret.dust_hint"))}
          </div>
          <Field label={t("ret.huid")} htmlFor="huid" optional={t("common.optional")} hint={huidBad ? undefined : t("ret.huid_hint")} error={huidBad ? t("ret.huid_bad") : undefined}>
            <Input id="huid" value={huid} maxLength={6} autoCapitalize="characters" autoComplete="off" spellCheck={false} placeholder="AB12C3"
              className="max-w-40 font-mono tracking-[0.2em] uppercase" invalid={huidBad}
              onChange={(e) => setHuid(e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ""))} />
          </Field>
          {job.state.returns.length > 0 && (
            <p className="rounded-xl bg-info-soft px-3 py-2 text-sm text-info">{t("ret.earlier")} <Weight mg={earlier} size="sm" /></p>
          )}
          <Checkbox checked={final} onChange={setFinal}>{t("return.final")}</Checkbox>
          {error && <p role="alert" className="rounded-xl bg-bad-soft px-3 py-2 text-sm font-medium text-bad">{error}</p>}
        </Card>

        <aside className="lg:sticky lg:top-8 lg:self-start">
          <Card data-tour={anything ? "return-preview" : undefined} className="ruled p-5">
            <p className="flex items-center gap-2 text-xs font-bold uppercase tracking-[0.16em] text-muted"><Scale className="size-4" aria-hidden /> {t("ret.preview")}</p>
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
              {!final && anything && <p className="mt-1 text-xs text-muted">{t("ret.partial_note")}</p>}
            </div>
            {queued ? (
              <p role="status" className="mt-4 rounded-xl bg-warn-soft px-3 py-2.5 text-sm font-semibold text-warn">{t("offline.saved_return")}</p>
            ) : (
              <Button type="submit" size="lg" full className="mt-4" loading={busy} disabled={!anything || stonesTooHeavy || huidBad}>
                {final ? t("return.submit") : t("return.submit_partial")}
              </Button>
            )}
            <p className="mt-2 text-center text-xs text-muted">{t("ret.server_note")}</p>
          </Card>
        </aside>
      </form>
    </div>
  );
}
