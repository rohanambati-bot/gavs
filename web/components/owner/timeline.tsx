"use client";

import { Bot, MessageCircle, Phone, Settings2, Store, User } from "lucide-react";
import { ReceiptCode } from "@/components/ui/primitives";
import { fmtDate, fmtDateTime, formatMg, formatPaise } from "@/lib/format";
import type { Lang } from "@/lib/format";
import type { TimelineEvent } from "@/lib/types";

const CHANNEL: Record<string, Record<Lang, string>> = {
  app: { en: "in the app", hi: "ऐप में", kn: "ಆ್ಯಪ್‌ನಲ್ಲಿ", te: "యాప్‌లో" },
  voice: { en: "by voice", hi: "बोलकर", kn: "ಮಾತಿನ ಮೂಲಕ", te: "మాటల ద్వారా" },
  whatsapp: { en: "on WhatsApp", hi: "WhatsApp पर", kn: "WhatsApp ನಲ್ಲಿ", te: "WhatsApp లో" },
  parchi_link: { en: "on the parchi link", hi: "पर्ची लिंक पर", kn: "ಪರ್ಚಿ ಲಿಂಕ್‌ನಲ್ಲಿ", te: "పర్చీ లింక్‌లో" },
  phone: { en: "on the phone", hi: "फ़ोन पर", kn: "ಫೋನ್‌ನಲ್ಲಿ", te: "ఫోన్‌లో" },
  scheduler: { en: "automatically", hi: "अपने आप", kn: "ತಾನಾಗಿಯೇ", te: "ఆటోమేటిక్‌గా" },
};

const OPTION: Record<string, string> = { absorb: "shop absorbs it", gold_back: "gold back", adjust_pay: "adjust against pay" };

function describe(e: TimelineEvent, karigar: string, lang: Lang): { title: string; detail?: string } {
  const p = e.payload as Record<string, never>;
  const ch = CHANNEL[e.channel]?.[lang] ?? e.channel;
  switch (e.type) {
    case "job_issued":
      return { title: `Issued ${formatMg(p.gross_mg)} · ${p.karat}K`, detail: `Due ${fmtDate(p.due_date, lang)} · wastage ${(p.wastage_bp as number) / 100}% · ${ch}` };
    case "top_up_issued":
      return { title: `Issued ${formatMg(p.gross_mg)} more`, detail: ch };
    case "karigar_confirmed":
      return { title: `${karigar} confirmed the parchi`, detail: ch };
    case "karigar_disputed":
      return { title: `${karigar} said something is wrong`, detail: `“${p.text || "voice note"}” · ${ch}` };
    case "correction": {
      const ch2 = Object.entries(p.changes as Record<string, number>).map(([k, v]) =>
        k.endsWith("_mg") ? `${k.replace("_mg", "").replace("_", " ")} → ${formatMg(v)}` :
          k === "wastage_bp" ? `wastage → ${v / 100}%` : k === "labour_paise" ? `labour → ${formatPaise(v)}` : `${k} → ${v}`).join(", ");
      return { title: `Correction to entry ${p.target_seq}`, detail: `${ch2} · “${p.reason}”` };
    }
    case "due_date_proposed":
      return { title: `${e.actor === "agent" ? "Agent" : karigar} asked to move the date to ${fmtDate(p.new_date, lang)}`, detail: p.reason ? `“${p.reason}”` : undefined };
    case "due_date_changed":
      return { title: `Due date set to ${fmtDate(p.new_date, lang)}`, detail: p.old_date ? `was ${fmtDate(p.old_date, lang)}` : undefined };
    case "due_date_rejected":
      return { title: "Kept the old due date" };
    case "call_completed":
      return { title: `Agent call: ${String(p.outcome).replaceAll("_", " ")}`, detail: p.summary };
    case "note_logged":
      return { title: `Note from ${e.actor === "agent" ? "the call" : karigar}`, detail: `“${p.text}”` };
    case "problem_reported":
      return { title: `Problem reported: ${String(p.kind).replaceAll("_", " ")}`, detail: `“${p.text}”` };
    case "callback_requested":
      return { title: `${karigar} asked the owner to call back` };
    case "return_logged": {
      const parts = [`piece ${formatMg(p.piece_mg)}`];
      if (p.stones_mg) parts.push(`stones ${formatMg(p.stones_mg)}`);
      if (p.scrap_mg) parts.push(`scrap ${formatMg(p.scrap_mg)}`);
      if (p.dust_mg) parts.push(`dust ${formatMg(p.dust_mg)}`);
      return { title: "Gold came back", detail: parts.join(" · ") };
    }
    case "job_closed":
      return { title: "Job closed" };
    case "loss_checked": {
      const r = p.result as Record<string, number>;
      return { title: r.excess_mg > 0 ? `Loss checked: ${formatMg(r.excess_mg)} above agreed` : "Loss checked: within agreed wastage",
        detail: r.excess_mg > 0 ? formatPaise(r.excess_value_paise) : undefined };
    }
    case "settlement_proposed":
      return { title: `Settlement proposed: ${OPTION[p.option] ?? p.option}`, detail: p.adjust_paise ? `${formatPaise(-(p.adjust_paise as number))} off labour` : p.gold_back_mg ? `${formatMg(p.gold_back_mg)} to return` : undefined };
    case "settlement_approved":
      return { title: `${p.side === "owner" ? "Shop" : karigar} approved the settlement`, detail: ch };
    case "settlement_disputed":
      return { title: `${karigar} disagreed with the settlement`, detail: `“${p.text}”` };
    case "payment_recorded":
      return { title: `Paid ${formatPaise(p.amount_paise)}`, detail: `${String(p.method).toUpperCase()} · ${fmtDate(p.date, lang)}${p.reference ? ` · ${p.reference}` : ""}` };
    case "payment_disputed":
      return { title: `${karigar} says a payment did not reach him` };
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

export function Timeline({ events, karigar, lang }: { events: TimelineEvent[]; karigar: string; lang: Lang }) {
  return (
    <ol className="relative space-y-0">
      {[...events].reverse().map((e, i, arr) => {
        const a = ACTOR[e.actor] ?? ACTOR.system;
        const d = describe(e, karigar, lang);
        const warn = ["karigar_disputed", "settlement_disputed", "payment_disputed", "problem_reported"].includes(e.type);
        const ChannelIcon = e.channel === "whatsapp" ? MessageCircle : e.channel === "phone" ? Phone : null;
        return (
          <li key={e.seq} className="relative flex gap-3 pb-5">
            {i < arr.length - 1 && <span className="absolute left-[17px] top-9 h-[calc(100%-1.75rem)] w-px bg-line" aria-hidden />}
            <span className={`relative z-10 flex size-9 shrink-0 items-center justify-center rounded-full ${a.cls}`} aria-label={e.actor}>
              <a.icon className="size-4" aria-hidden />
            </span>
            <div className="min-w-0 flex-1 pt-1">
              <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                <p className={`font-semibold ${warn ? "text-bad" : "text-ink"}`}>{d.title}</p>
                <span className="text-xs text-faint">{fmtDateTime(e.created_at, lang)}</span>
              </div>
              {d.detail && <p className="mt-0.5 text-sm text-ink-soft">{d.detail}</p>}
              <div className="mt-1.5 flex items-center gap-2 text-xs text-faint">
                <span className="num">Entry {e.seq}</span>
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
