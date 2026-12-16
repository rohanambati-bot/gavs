"use client";

import { AlertTriangle, CalendarClock, Phone } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { useSWRConfig } from "swr";
import { Button } from "@/components/ui/button";
import { toast } from "@/components/ui/toast";
import { api, errorText } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { useT } from "@/lib/i18n";
import type { DueProposal } from "@/lib/types";

/** The agent proposed a new date; the owner approves with one tap. */
export function DateChangeCard({ jobId, jobNo, karigar, proposal, approveLabel }: {
  jobId: string; jobNo: number; karigar: string; proposal: DueProposal; approveLabel?: string;
}) {
  const { t, lang } = useT();
  const { mutate } = useSWRConfig();
  const [busy, setBusy] = useState<"yes" | "no" | null>(null);

  async function decide(approve: boolean) {
    setBusy(approve ? "yes" : "no");
    try {
      await api(`/api/jobs/${jobId}/due-date/decision`, { body: { proposal_id: proposal.proposal_id, approve } });
      toast(approve ? t("date.sent", { date: fmtDate(proposal.new_date, lang), name: karigar }) : t("date.kept"));
      mutate((k) => typeof k === "string" && (k === "/api/today" || k.includes(jobId)));
    } catch (e) {
      toast(errorText(e), "bad");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className={`rounded-2xl border p-4 animate-rise ${proposal.risk ? "border-bad/30 bg-bad-soft/40" : "border-info/25 bg-info-soft/50"}`}>
      <div className="flex items-start gap-3">
        <div className={`mt-0.5 rounded-xl p-2 ${proposal.risk ? "bg-bad/10 text-bad" : "bg-info/10 text-info"}`}>
          <CalendarClock className="size-5" aria-hidden />
        </div>
        <div className="min-w-0 flex-1">
          <p className="text-[15px] text-ink">
            <Link href={`/jobs/${jobId}`} className="font-semibold hover:underline">{karigar} · #{jobNo}</Link>{" "}
            {t("job.detail.date_request")}
          </p>
          <p className="mt-1 flex items-center gap-2 text-lg font-semibold num">
            <span className="text-muted line-through decoration-1">{fmtDate(proposal.old_date, lang)}</span>
            <span aria-hidden>→</span>
            <span>{fmtDate(proposal.new_date, lang, true)}</span>
          </p>
          {proposal.reason && (
            <p className="mt-1 flex items-center gap-1.5 text-sm text-ink-soft">
              {proposal.by === "agent" && <Phone className="size-3.5 text-muted" aria-label={t("date.on_call")} />}
              “{proposal.reason}”
            </p>
          )}
          {proposal.risk && (
            <p className="mt-2 flex items-center gap-1.5 text-sm font-semibold text-bad">
              <AlertTriangle className="size-4" aria-hidden />
              {t("date.risk", { occasion: proposal.risk.kind === "wedding" ? t("date.wedding") : proposal.risk.kind, date: fmtDate(proposal.risk.date, lang) })}
            </p>
          )}
          <div className="mt-3 flex flex-wrap gap-2">
            <Button size="sm" variant="ok" loading={busy === "yes"} disabled={busy !== null} onClick={() => decide(true)}>
              {approveLabel ?? t("job.detail.approve")}
            </Button>
            <Button size="sm" variant="secondary" loading={busy === "no"} disabled={busy !== null} onClick={() => decide(false)}>
              {t("job.detail.reject")}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
