"use client";

import { Bot, MessageCircle, Phone, Settings2, Store, User } from "lucide-react";
import { ReceiptCode } from "@/components/ui/primitives";
import { fmtDate, fmtDateTime, formatMg, formatPaise } from "@/lib/format";
import type { Lang } from "@/lib/format";
import { type Key, translate } from "@/lib/i18n";
import type { TimelineEvent } from "@/lib/types";

const CHANNEL: Record<string, Record<Lang, string>> = {
  app: { en: "in the app", hi: "ऐप में", kn: "ಆ್ಯಪ್‌ನಲ್ಲಿ", te: "యాప్‌లో" },
  voice: { en: "by voice", hi: "बोलकर", kn: "ಮಾತಿನ ಮೂಲಕ", te: "మాటల ద్వారా" },
  whatsapp: { en: "on WhatsApp", hi: "WhatsApp पर", kn: "WhatsApp ನಲ್ಲಿ", te: "WhatsApp లో" },
  parchi_link: { en: "on the parchi link", hi: "पर्ची लिंक पर", kn: "ಪರ್ಚಿ ಲಿಂಕ್‌ನಲ್ಲಿ", te: "పర్చీ లింక్‌లో" },
  phone: { en: "on the phone", hi: "फ़ोन पर", kn: "ಫೋನ್‌ನಲ್ಲಿ", te: "ఫోన్‌లో" },
  scheduler: { en: "automatically", hi: "अपने आप", kn: "ತಾನಾಗಿಯೇ", te: "ఆటోమేటిక్‌గా" },
};

const OPTION: Record<string, Key> = { absorb: "settle.absorb", gold_back: "settle.gold_back", adjust_pay: "settle.adjust_pay" };
const FIELD: Record<string, Key> = {
  gross: "correct.f_weight", piece: "return.piece", stones: "return.stones", scrap: "return.scrap", dust: "return.dust",
  dust_recovered_fine: "correct.f_refined",
};
const OUTCOMES = ["on_track", "new_date_proposed", "problem_reported", "callback_requested", "no_answer", "failed", "completed"];

function describe(e: TimelineEvent, karigar: string, lang: Lang): { title: string; detail?: string } {
  const t = (k: Key, vars?: Record<string, string | number>) => translate(lang, k, vars);
  const p = e.payload as Record<string, never>;
  const ch = CHANNEL[e.channel]?.[lang] ?? e.channel;
  const who = e.actor === "agent" ? t("tl.agent") : karigar;
  switch (e.type) {
    case "job_issued":
      return { title: t("tl.issued", { weight: formatMg(p.gross_mg), karat: p.karat }),
        detail: t("tl.issued_detail", { date: fmtDate(p.due_date, lang), pct: (p.wastage_bp as number) / 100, ch }) };
    case "top_up_issued":
      return { title: t("tl.top_up", { weight: formatMg(p.gross_mg) }), detail: ch };
    case "karigar_confirmed":
      return { title: t("tl.confirmed", { name: karigar }), detail: ch };
    case "karigar_disputed":
      return { title: t("tl.disputed", { name: karigar }), detail: `“${p.text || t("job.detail.voice_note")}” · ${ch}` };
    case "correction": {
      const ch2 = Object.entries(p.changes as Record<string, number>).map(([k, v]) =>
        k.endsWith("_mg") ? `${FIELD[k.replace(/_mg$/, "")] ? t(FIELD[k.replace(/_mg$/, "")]) : k} → ${formatMg(v)}` :
          k === "wastage_bp" ? t("tl.c_wastage", { v: v / 100 }) : k === "labour_paise" ? t("tl.c_labour", { v: formatPaise(v) }) : `${k} → ${v}`).join(", ");
      return { title: t("tl.correction", { seq: p.target_seq }), detail: `${ch2} · “${p.reason}”` };
    }
    case "due_date_proposed":
      return { title: t("tl.date_proposed", { who, date: fmtDate(p.new_date, lang) }), detail: p.reason ? `“${p.reason}”` : undefined };
    case "due_date_changed":
      return { title: t("tl.date_changed", { date: fmtDate(p.new_date, lang) }), detail: p.old_date ? t("tl.date_was", { date: fmtDate(p.old_date, lang) }) : undefined };
    case "due_date_rejected":
      return { title: t("tl.date_rejected") };
    case "call_completed": {
      const o = String(p.outcome);
      return { title: t("tl.call", { outcome: OUTCOMES.includes(o) ? t(`outcome.${o}` as Key) : o.replaceAll("_", " ") }), detail: p.summary };
    }
    case "note_logged":
      return { title: t("tl.note", { who: e.actor === "agent" ? t("tl.the_call") : karigar }), detail: p.text ? `“${p.text}”` : undefined };
    case "problem_reported":
      return { title: t("tl.problem", { kind: String(p.kind).replaceAll("_", " ") }), detail: `“${p.text}”` };
    case "callback_requested":
      return { title: t("tl.callback", { name: karigar }) };
    case "return_logged": {
      const parts = [`${t("return.piece")} ${formatMg(p.piece_mg)}`];
      if (p.stones_mg) parts.push(`${t("return.stones")} ${formatMg(p.stones_mg)}`);
      if (p.scrap_mg) parts.push(`${t("return.scrap")} ${formatMg(p.scrap_mg)}`);
      if (p.dust_mg) parts.push(`${t("return.dust")} ${formatMg(p.dust_mg)}`);
      if (p.huid) parts.push(`HUID ${p.huid}`);
      return { title: t("tl.returned"), detail: parts.join(" · ") };
    }
    case "job_closed":
      return { title: t("tl.closed") };
    case "loss_checked": {
      const r = p.result as Record<string, number>;
      return { title: r.excess_mg > 0 ? t("tl.loss_over", { weight: formatMg(r.excess_mg) }) : t("tl.loss_ok"),
        detail: r.excess_mg > 0 ? formatPaise(r.excess_value_paise) : undefined };
    }
    case "settlement_proposed":
      return { title: t("tl.settle_proposed", { option: OPTION[p.option] ? t(OPTION[p.option]) : p.option }),
        detail: p.adjust_paise ? t("tl.settle_off", { amount: formatPaise(p.adjust_paise) }) : p.gold_back_mg ? t("tl.settle_back", { weight: formatMg(p.gold_back_mg) }) : undefined };
    case "settlement_approved":
      return { title: t("tl.settle_approved", { who: p.side === "owner" ? t("settle.shop") : karigar }), detail: ch };
    case "settlement_disputed":
      return { title: t("tl.settle_disputed", { name: karigar }), detail: p.text ? `“${p.text}”` : undefined };
    case "payment_recorded":
      return { title: t("tl.paid", { amount: formatPaise(p.amount_paise) }), detail: `${String(p.method).toUpperCase()} · ${fmtDate(p.date, lang)}${p.reference ? ` · ${p.reference}` : ""}` };
    case "payment_confirmed":
      return { title: t("pay.confirmed_worker") };
    case "payment_matched":
      return { title: t("pay.bank_matched") };
    case "payment_disputed":
      return { title: t("tl.pay_disputed", { name: karigar }) };
    default:
      return { title: e.type.replaceAll("_", " ") };
  }
}

const ACTOR = {
  owner: { icon: Store, cls: "bg-bahi-soft text-bahi" },
  karigar: { icon: User, cls: "bg-ok-soft text-ok" },
  agent: { icon: Bot, cls: "bg-info-soft text-info" },
  system: { icon: Settings2, cls: "bg-ink/5 text-muted" },
};

export function Timeline({ events, karigar, lang, hideDisputeHeading, glow }: {
  events: TimelineEvent[]; karigar: string; lang: Lang; hideDisputeHeading?: boolean;
  glow?: (event: TimelineEvent) => boolean; // events written during the live call
}) {
  return (
    <ol className="relative space-y-0">
      {[...events].reverse().map((e, i, arr) => {
        const a = ACTOR[e.actor] ?? ACTOR.system;
        const d = describe(e, karigar, lang);
        const staff = e.payload.staff as { name?: string } | undefined;
        const warn = ["karigar_disputed", "settlement_disputed", "payment_disputed", "problem_reported"].includes(e.type);
        const showHeading = !hideDisputeHeading || e.type !== "settlement_disputed";
        const ChannelIcon = e.channel === "whatsapp" ? MessageCircle : e.channel === "phone" ? Phone : null;
        return (
          <li key={e.seq} data-glow={glow?.(e) ? "true" : undefined}
            className={`relative flex gap-3 pb-5 ${glow?.(e) ? "live-glow rounded-xl" : ""}`}>
            {i < arr.length - 1 && <span className="absolute left-[17px] top-9 h-[calc(100%-1.75rem)] w-px bg-line" aria-hidden />}
            <span role="img" className={`relative z-10 flex size-9 shrink-0 items-center justify-center rounded-full ${a.cls}`} aria-label={e.actor}>
              <a.icon className="size-4" aria-hidden />
            </span>
            <div className="min-w-0 flex-1 pt-1">
              {showHeading && (
                <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                  <p className={`font-semibold ${warn ? "text-bad" : "text-ink"}`}>{d.title}</p>
                  <span className="text-xs text-faint">{fmtDateTime(e.created_at, lang)}</span>
                </div>
              )}
              {typeof e.payload.audio_id === "string" && (
                <audio className="mt-2 w-full max-w-sm" controls preload="none" aria-label={translate(lang, "dispute.play")}
                  src={`/api/uploads/${encodeURIComponent(e.payload.audio_id)}`} />
              )}
              {staff?.name && <p className="text-sm text-muted">{staff.name}</p>}
              {d.detail && <p className="mt-0.5 text-sm text-ink-soft">{d.detail}</p>}
              <div className="mt-1.5 flex items-center gap-2 text-xs text-faint">
                <span className="num">{translate(lang, "tl.entry", { n: e.seq })}</span>
                <ReceiptCode code={e.receipt_code} size="sm" />
                {ChannelIcon && <ChannelIcon className="size-3.5" aria-label={e.channel} />}
              </div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
