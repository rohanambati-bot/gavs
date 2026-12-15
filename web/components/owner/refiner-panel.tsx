"use client";

import { FlaskConical, Link2 } from "lucide-react";
import { useState } from "react";
import { useSWRConfig } from "swr";
import { Button } from "@/components/ui/button";
import { Card, CopyButton } from "@/components/ui/primitives";
import { QR } from "@/components/ui/qr";
import { toast } from "@/components/ui/toast";
import { api, errorText } from "@/lib/api";
import { fmtDateTime, formatMg } from "@/lib/format";
import { useT } from "@/lib/i18n";
import type { JobDetail } from "@/lib/types";

/** Dust goes to a refiner; the refiner reports the fine gold on a link with no login; the owner applies it, which re-runs the loss check. */
export function RefinerPanel({ job }: { job: JobDetail }) {
  const { t, lang } = useT();
  const { mutate } = useSWRConfig();
  const [busy, setBusy] = useState<string | null>(null);
  const s = job.state;
  const requests = job.refiner ?? [];
  const unrefined = s.returns.some((r) => r.dust_mg > 0 && r.dust_recovered_fine_mg === null);
  const canSend = unrefined && (s.status === "returned" || s.status === "loss_checked");
  const waiting = s.term_changes?.some((p) => p.status === "pending");
  const open = requests.filter((r) => !r.applied_at);
  if (!canSend && requests.length === 0) return null;

  const refresh = () => mutate((k) => typeof k === "string" && (k.includes(job.id) || k === "/api/today" || k.startsWith("/api/agent/desk")));

  async function send() {
    setBusy("new");
    try {
      await api(`/api/jobs/${job.id}/refiner`, { method: "POST" });
      refresh();
    } catch (e) {
      toast(errorText(e), "bad");
    } finally {
      setBusy(null);
    }
  }
  async function apply(id: string) {
    setBusy(id);
    try {
      const updated = await api<JobDetail>(`/api/jobs/${job.id}/refiner/${id}/apply`, { method: "POST" });
      toast(t(updated.state.term_changes?.some((p) => p.status === "pending") ? "terms.pending" : "refiner.applied"));
      refresh();
    } catch (e) {
      toast(errorText(e), "bad");
    } finally {
      setBusy(null);
    }
  }

  return (
    <Card className="p-5" data-tour="refiner">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-xs font-bold uppercase tracking-[0.16em] text-muted">
            <FlaskConical className="size-4" aria-hidden /> {t("refiner.title")}
          </h2>
          <p className="mt-1.5 text-sm text-muted">{t("refiner.hint")}</p>
        </div>
      </div>
      <ul className="mt-3 space-y-3">
        {requests.map((r) => (
          <li key={r.id} className="rounded-xl border border-line bg-paper/60 p-3.5">
            <p className="text-sm font-semibold">{t("refiner.dust", { dust: formatMg(r.dust_mg) })}</p>
            {r.fine_mg === null ? (
              <div className="mt-2 flex flex-col gap-3 sm:flex-row sm:items-center">
                <QR value={r.url} size={112} label={t("refiner.link")} />
                <div className="space-y-2">
                  <p className="text-sm text-muted">{t("refiner.waiting")}</p>
                  <div className="flex flex-wrap gap-2">
                    <CopyButton text={r.url} label={t("common.copy")} done={t("common.copied")} />
                    <a href={r.url} target="_blank" rel="noreferrer" className="inline-flex h-9 items-center gap-1.5 rounded-lg px-3 text-sm font-semibold text-bahi hover:bg-bahi-soft">
                      <Link2 className="size-4" aria-hidden /> {t("common.open")} ↗
                    </a>
                  </div>
                </div>
              </div>
            ) : (
              <div className="mt-1.5 space-y-2">
                <p className="text-sm">{t("refiner.reported", { fine: formatMg(r.fine_mg), dust: formatMg(r.dust_mg) })}</p>
                {r.note && <p className="text-sm text-muted">{t("refiner.note", { note: r.note })}</p>}
                {r.upload_id && (
                  <a href={`/api/uploads/${r.upload_id}`} target="_blank" rel="noreferrer" className="inline-block text-sm font-semibold text-bahi hover:underline">
                    {t("refiner.slip")} ↗
                  </a>
                )}
                {r.applied_at ? (
                  <p className="text-sm font-semibold text-ok">{t("refiner.applied")} · {fmtDateTime(r.applied_at, lang)}</p>
                ) : (
                  <Button size="sm" disabled={waiting} loading={busy === r.id} onClick={() => apply(r.id)}>{t("refiner.apply")}</Button>
                )}
              </div>
            )}
          </li>
        ))}
      </ul>
      {canSend && open.length === 0 && (
        <Button className="mt-3" variant="secondary" loading={busy === "new"} onClick={send} icon={<FlaskConical className="size-4" />}>
          {t("refiner.send")}
        </Button>
      )}
    </Card>
  );
}
