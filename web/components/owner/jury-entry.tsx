"use client";

import { ArrowRight, MessageCircle, Phone, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useT } from "@/lib/i18n";

/** A single editorial band, not another dashboard grid. Only mounted for demo shops. */
export function JuryEntry({ compact = false, loggedOut = false }: { compact?: boolean; loggedOut?: boolean }) {
  const { t } = useT();
  return (
    <section aria-label={t("jury.label")} className={`border-y border-gold/40 ${compact ? "my-5 py-4" : "bg-gold-soft/25 px-4 py-6 sm:px-6"}`}>
      <p className="text-xs font-bold uppercase tracking-[0.15em] text-bahi">{t("jury.label")}</p>
      <h2 className={`mt-2 max-w-2xl font-display font-semibold leading-tight tracking-tight ${compact ? "text-xl" : "text-2xl sm:text-3xl"}`}>{t("jury.title")}</h2>
      <ul className={`mt-3 flex flex-wrap gap-x-5 gap-y-2 text-sm font-semibold text-ink-soft ${compact ? "text-xs" : ""}`}>
        {([[MessageCircle, "jury.chat"], [Phone, "jury.keypad"], [ShieldCheck, "jury.trust"]] as const).map(([Icon, key]) => (
          <li key={key} className="flex items-center gap-1.5"><Icon className="size-4 shrink-0 text-gold" aria-hidden />{t(key)}</li>
        ))}
      </ul>
      {!compact && <p className="mt-2 text-sm text-muted">{t("jury.ledger")} · {t("jury.ai")}</p>}
      <Link href={loggedOut ? "/login?next=/jury" : "/jury"}
        className="mt-4 inline-flex min-h-11 items-center gap-2 rounded-xl bg-bahi px-4 py-2 text-sm font-semibold text-white hover:bg-bahi-deep">
        {t("jury.open")}<ArrowRight className="size-4" aria-hidden />
      </Link>
      <p className="mt-2 text-xs leading-relaxed text-muted">{t("jury.status")}</p>
    </section>
  );
}
