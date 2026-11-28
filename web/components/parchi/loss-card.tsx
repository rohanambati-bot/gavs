"use client";

import { Info, MessageCircleQuestion } from "lucide-react";
import { VerdictBadge } from "@/components/ui/status";
import { Weight } from "@/components/ui/primitives";
import { fmtDate, formatPaise, formatRate, pct } from "@/lib/format";
import type { Lang } from "@/lib/format";
import { useT } from "@/lib/i18n";
import type { Loss } from "@/lib/types";

type LossLike = Pick<Loss, "issued_mg" | "returned_mg" | "piece_net_mg" | "scrap_mg" | "dust_mg" | "actual_loss_mg" |
  "agreed_wastage_mg" | "excess_mg" | "excess_value_paise" | "rate_paise_per_g" | "rate_karat" | "rate_date" |
  "rate_source" | "verdict" | "dust_unrefined" | "basis"> & { wastage_bp?: number; note?: string | null; excess_fine_mg?: number };

/** The money number: expected loss vs actual, in grams and rupees, found the same day. */
export function LossCard({ loss, lang, showNote = true }: { loss: LossLike; lang: Lang; showNote?: boolean }) {
  const { t } = useT();
  const over = loss.excess_mg > 0;
  const tone = loss.verdict === "green" ? "border-ok/30" : loss.verdict === "amber" ? "border-warn/40" : "border-bad/40";
  const band = loss.verdict === "green" ? "bg-ok" : loss.verdict === "amber" ? "bg-warn" : "bg-bad";
  return (
    <section className={`@container overflow-hidden rounded-[var(--radius-card)] border-2 bg-card shadow-card ${tone}`} aria-label={t("loss.title")}>
      <div className={`h-1.5 ${band}`} aria-hidden />
      <div className="p-5 sm:p-6">
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-muted">{t("loss.title")}</p>
            <p className="mt-2 text-sm font-semibold text-muted">{over ? t("loss.excess") : t("loss.within")}</p>
            <div className="mt-0.5 flex flex-wrap items-baseline gap-x-3">
              <Weight mg={Math.abs(loss.excess_mg)} size="xl" className={over ? (loss.verdict === "red" ? "text-bad" : "text-warn") : "text-ok"} />
              {over && <span className="num font-display text-3xl font-semibold text-ink">{formatPaise(loss.excess_value_paise)}</span>}
            </div>
          </div>
          <VerdictBadge verdict={loss.verdict} />
        </div>

        <dl className="mt-5 grid grid-cols-2 gap-px overflow-hidden rounded-xl border border-line bg-line text-sm @xl:grid-cols-4">
          <Cell label={t("loss.issued")} mg={loss.issued_mg} />
          <Cell label={t("loss.returned")} mg={loss.returned_mg}
            sub={`${(loss.piece_net_mg / 1000).toFixed(3)} + ${(loss.scrap_mg / 1000).toFixed(3)} + ${(loss.dust_mg / 1000).toFixed(3)}`} />
          <Cell label={t("loss.actual")} mg={loss.actual_loss_mg} />
          <Cell label={`${t("loss.agreed")}${loss.wastage_bp ? ` (${pct(loss.wastage_bp)})` : ""}`} mg={loss.agreed_wastage_mg} />
        </dl>

        <p className="mt-3 flex flex-wrap items-center gap-x-2 text-xs text-muted">
          <Info className="size-3.5" aria-hidden />
          {t("loss.rate")}: {formatRate(loss.rate_paise_per_g)} · {loss.rate_karat}K · {loss.rate_source} · {fmtDate(loss.rate_date, lang)}
          {loss.basis === "fine" && <span>· compared in fine gold</span>}
          {loss.dust_unrefined && <span className="font-semibold text-warn">· {t("loss.unrefined")}</span>}
        </p>
        {over && loss.basis === "gross" && loss.excess_fine_mg !== undefined && (
          <p className="mt-1 text-xs text-faint">
            In fine gold: {(loss.excess_fine_mg / 1000).toFixed(3)} g.
          </p>
        )}

        {showNote && loss.note && (
          <div className="mt-4 flex gap-3 rounded-xl bg-paper-deep/60 p-3.5">
            <MessageCircleQuestion className="mt-0.5 size-5 shrink-0 text-gold" aria-hidden />
            <div>
              <p className="text-xs font-bold uppercase tracking-wide text-gold">{t("loss.note")}</p>
              <p className="mt-1 text-[15px] leading-relaxed text-ink-soft">{loss.note}</p>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}

function Cell({ label, mg, sub }: { label: string; mg: number; sub?: string }) {
  return (
    <div className="bg-card px-3 py-2.5">
      <dt className="text-xs font-semibold text-muted">{label}</dt>
      <dd className="mt-0.5"><Weight mg={mg} /></dd>
      {sub && <dd className="mt-0.5 font-mono text-[10.5px] text-faint">{sub}</dd>}
    </div>
  );
}
