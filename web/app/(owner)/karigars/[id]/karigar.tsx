"use client";

import { ArrowLeft, ExternalLink, ShieldOff } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import useSWR, { useSWRConfig } from "swr";
import { CafeCard } from "@/components/owner/cafe-card";
import { JobRow } from "@/components/owner/job-row";
import { Button } from "@/components/ui/button";
import { Checkbox, Field, Input } from "@/components/ui/field";
import { Avatar, Card, CopyButton, Empty, Money, SectionTitle, Skeleton, Weight } from "@/components/ui/primitives";
import { Sheet } from "@/components/ui/sheet";
import { toast } from "@/components/ui/toast";
import { api, errorText, fetcher } from "@/lib/api";
import { displayPhone, fmtDateTime } from "@/lib/format";
import { useMe, useToday } from "@/lib/hooks";
import { useT } from "@/lib/i18n";
import type { KarigarDetail as Detail } from "@/lib/types";

export function KarigarScreen() {
  const { id } = useParams<{ id: string }>();
  const { t, lang } = useT();
  const { data: k, error, mutate } = useSWR<Detail>(`/api/karigars/${id}`, fetcher);
  const { data: today } = useToday();
  const { data: me } = useMe();
  const canEditUpi = Boolean(me && !me.staff_name);
  const { mutate: m } = useSWRConfig();
  const [erasing, setErasing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [upi, setUpi] = useState<string | null>(null);
  const [upiError, setUpiError] = useState<string | null>(null);

  if (error) return <Empty title={errorText(error)} />;
  if (!k) return <Skeleton className="h-96" />;

  async function consent(v: boolean) {
    try {
      await api(`/api/karigars/${id}/consent`, { method: "PUT", body: { calls_consent: v } });
      mutate();
    } catch (e) {
      toast(errorText(e), "bad");
    }
  }

  async function erase() {
    setBusy(true);
    try {
      const r = await api<{ chain: boolean }>(`/api/karigars/${id}/personal-data`, { method: "DELETE" });
      toast(r.chain ? t("karigar.erased_ok") : t("karigar.erased_bad"), r.chain ? "ok" : "bad");
      setErasing(false);
      mutate();
      m("/api/karigars");
    } catch (e) {
      toast(errorText(e), "bad");
    } finally {
      setBusy(false);
    }
  }

  async function saveUpi() {
    setUpiError(null);
    try {
      await api(`/api/karigars/${id}/upi`, { method: "PUT", body: { upi_id: (upi ?? "").trim() || null } });
      toast(t("karigar.upi_saved"));
      setUpi(null);
      mutate();
    } catch (e) {
      setUpiError(errorText(e));
    }
  }

  const phone = displayPhone(k.phone, t("common.demo_number"));
  return (
    <div className="space-y-6">
      <Link href="/karigars" className="inline-flex items-center gap-1.5 text-sm font-semibold text-muted hover:text-ink">
        <ArrowLeft className="size-4" aria-hidden /> {t("nav.karigars")}
      </Link>
      <div className="flex flex-wrap items-center gap-4">
        <Avatar name={k.name ?? "?"} size={64} />
        <div>
          <h1 className="font-display text-[2rem] font-semibold leading-tight tracking-tight">{k.erased ? t("karigar.erased_name") : k.name}</h1>
          <p className="text-muted">{k.name_local}{k.name_local && k.phone ? " · " : ""}{k.phone ? phone : ""}</p>
        </div>
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        <Card className="p-4"><p className="text-sm text-muted">{t("karigar.holds")}</p><Weight mg={k.gold_held_mg} size="lg" /></Card>
        <Card className="p-4"><p className="text-sm text-muted">{t("karigar.owed")}</p><Money paise={k.dues.total_paise} className={`text-2xl ${k.dues.total_paise > 0 ? "" : "text-muted"}`} /></Card>
        <Card className="p-4"><p className="text-sm text-muted">{t("karigar.labour_pending")}</p><Money paise={k.dues.labour_pending_settlement_paise} className="text-2xl" /></Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
        <section>
          <SectionTitle count={k.jobs.length}>{t("nav.jobs")}</SectionTitle>
          {k.jobs.length ? <div className="space-y-2.5">{k.jobs.map((j) => <JobRow key={j.id} job={j} today={today?.today ?? ""} />)}</div>
            : <Empty title={t("today.nothing")} />}
        </section>
        <aside className="space-y-4">
          {!k.erased && k.portal_url && (
            <Card className="space-y-3 p-4">
              <p className="font-semibold">{t("karigar.portal")}</p>
              <p className="text-sm text-muted">{t("karigar.page_hint")}</p>
              <div className="flex flex-wrap gap-2">
                <CopyButton text={k.portal_url} label={t("common.copy")} done={t("common.copied")} />
                <a href={k.portal_url} target="_blank" rel="noreferrer" className="inline-flex h-9 items-center gap-1 rounded-lg px-3 text-sm font-semibold text-bahi hover:bg-bahi-soft">
                  {t("common.open")} <ExternalLink className="size-3.5" aria-hidden />
                </a>
              </div>
            </Card>
          )}
          {!k.erased && (
            <Card className="space-y-3 p-4">
              <Checkbox checked={k.calls_consent} onChange={consent}>{t("karigar.calls_consent")}</Checkbox>
              {k.calls_consent_at && <p className="text-xs text-muted">{t("karigar.agreed_at", { date: fmtDateTime(k.calls_consent_at, lang) })}</p>}
            </Card>
          )}
          {!k.erased && (
            <Card className="space-y-2 p-4" data-tour="upi-id">
              <Field label={t("karigar.upi")} htmlFor="upi" hint={upiError ? undefined : t("karigar.upi_hint")} error={upiError ?? undefined}>
                <div className="flex gap-2">
                  <Input id="upi" value={upi ?? k.upi_id ?? ""} maxLength={80} autoComplete="off" spellCheck={false} placeholder="name@bank"
                    onChange={(e) => setUpi(e.target.value)} invalid={Boolean(upiError)} readOnly={!canEditUpi} />
                  {canEditUpi && <Button variant="secondary" disabled={upi === null || upi === (k.upi_id ?? "")} onClick={saveUpi}>{t("common.save")}</Button>}
                </div>
              </Field>
            </Card>
          )}
          {!k.erased && <CafeCard k={k} onChange={() => mutate()} />}
          {!k.erased && (
            <Button variant="danger" full icon={<ShieldOff className="size-4" />} onClick={() => setErasing(true)}>{t("karigar.erase")}</Button>
          )}
        </aside>
      </div>

      <Sheet open={erasing} onClose={() => setErasing(false)} title={t("karigar.erase")} description={t("karigar.erase_confirm")}
        footer={<div className="flex gap-2"><Button variant="secondary" full onClick={() => setErasing(false)}>{t("common.cancel")}</Button>
          <Button variant="danger" full loading={busy} onClick={erase}>{t("karigar.erase")}</Button></div>}>
        <p className="text-sm text-ink-soft">{t("karigar.erase_note")}</p>
      </Sheet>
    </div>
  );
}
