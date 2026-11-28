"use client";

import { AlertTriangle, CheckCircle2, CircleDashed, Clock3, Coins, PackageCheck, Scale, ShieldAlert } from "lucide-react";
import type { Key } from "@/lib/i18n";
import { useT } from "@/lib/i18n";

const STATUS_STYLE: Record<string, { cls: string; icon: typeof CheckCircle2 }> = {
  issued: { cls: "bg-warn-soft text-warn border-warn/25", icon: CircleDashed },
  confirmed: { cls: "bg-ok-soft text-ok border-ok/25", icon: CheckCircle2 },
  disputed: { cls: "bg-bad-soft text-bad border-bad/25", icon: ShieldAlert },
  returned: { cls: "bg-info-soft text-info border-info/25", icon: PackageCheck },
  loss_checked: { cls: "bg-info-soft text-info border-info/25", icon: Scale },
  settled: { cls: "bg-gold-soft text-gold border-gold/30", icon: CheckCircle2 },
  paid: { cls: "bg-ink/5 text-ink-soft border-ink/10", icon: Coins },
};

export function StatusPill({ status, size = "md" }: { status: string; size?: "sm" | "md" }) {
  const { t } = useT();
  const s = STATUS_STYLE[status] ?? STATUS_STYLE.issued;
  const Icon = s.icon;
  return (
    <span className={`inline-flex items-center gap-1 rounded-full border font-semibold ${s.cls} ${size === "sm" ? "px-2 py-0.5 text-[11px]" : "px-2.5 py-1 text-xs"}`}>
      <Icon className={size === "sm" ? "size-3" : "size-3.5"} aria-hidden />
      {t(`status.${status}` as Key)}
    </span>
  );
}

const FLAG_TONE: Record<string, string> = {
  not_confirmed: "text-warn bg-warn-soft",
  disputed: "text-bad bg-bad-soft",
  overdue: "text-bad bg-bad-soft",
  due_today: "text-warn bg-warn-soft",
  due_tomorrow: "text-info bg-info-soft",
  date_change_pending: "text-info bg-info-soft",
  occasion_risk: "text-bad bg-bad-soft",
  loss_red: "text-bad bg-bad-soft",
  settlement_disputed: "text-bad bg-bad-soft",
  waiting_karigar_settlement: "text-gold bg-gold-soft",
  payment_disputed: "text-bad bg-bad-soft",
  problem_reported: "text-bad bg-bad-soft",
  callback_requested: "text-info bg-info-soft",
};

export function Flags({ flags, max = 3 }: { flags: string[]; max?: number }) {
  const { t } = useT();
  if (!flags?.length) return null;
  return (
    <div className="flex flex-wrap gap-1.5">
      {flags.slice(0, max).map((f) => (
        <span key={f} className={`inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px] font-semibold ${FLAG_TONE[f] ?? "bg-ink/5 text-muted"}`}>
          {["overdue", "occasion_risk", "loss_red", "disputed"].includes(f) ? <AlertTriangle className="size-3" aria-hidden /> :
            f.startsWith("due") ? <Clock3 className="size-3" aria-hidden /> : null}
          {t(`flag.${f}` as Key)}
        </span>
      ))}
    </div>
  );
}

export function VerdictBadge({ verdict }: { verdict: string | null | undefined }) {
  const { t } = useT();
  if (!verdict) return null;
  const cls = verdict === "green" ? "bg-ok text-white" : verdict === "amber" ? "bg-warn text-white" : "bg-bad text-white";
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-bold uppercase tracking-wide ${cls}`}>
      {t(`loss.${verdict}` as Key)}
    </span>
  );
}
