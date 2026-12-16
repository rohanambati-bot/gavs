"use client";

import { Bot, PhoneIncoming, PhoneOutgoing } from "lucide-react";
import { fmtDateTime, fmtTime } from "@/lib/format";
import type { Lang } from "@/lib/format";
import { type Key, translate } from "@/lib/i18n";
import type { CallRecord } from "@/lib/types";

const OUTCOME_TONE: Record<string, string> = {
  on_track: "bg-ok-soft text-ok",
  new_date_proposed: "bg-info-soft text-info",
  problem_reported: "bg-bad-soft text-bad",
  callback_requested: "bg-warn-soft text-warn",
  no_answer: "bg-ink/5 text-muted",
};

const PURPOSES = ["due_tomorrow", "overdue", "unconfirmed", "manual", "inbound"];
const OUTCOMES = ["on_track", "new_date_proposed", "problem_reported", "callback_requested", "no_answer", "failed", "completed"];

export function CallTranscript({ call, lang }: { call: CallRecord; lang: Lang }) {
  const t = (k: Key, vars?: Record<string, string | number>) => translate(lang, k, vars);
  const purpose = PURPOSES.includes(call.purpose) ? t(`calls.p.${call.purpose}` as Key) : call.purpose.replaceAll("_", " ");
  const outcome = call.outcome?.outcome ?? (call.status === "no_answer" ? "no_answer" : null);
  const Dir = call.direction === "inbound" ? PhoneIncoming : PhoneOutgoing;
  return (
    <details className="group rounded-2xl border border-line bg-card open:shadow-card" open={call.status === "in_progress" || undefined}>
      <summary className="flex cursor-pointer list-none items-center gap-3 px-4 py-3">
        <span className="flex size-9 items-center justify-center rounded-full bg-info-soft text-info"><Dir className="size-4" aria-hidden /></span>
        <div className="min-w-0 flex-1">
          <p className="font-semibold">
            {call.direction === "inbound" ? t("calls.inbound") : t("calls.agent", { purpose })}
          </p>
          <p className="text-xs text-muted">{fmtDateTime(call.created_at, lang)} · {call.transport === "plivo" || call.transport === "vobiz" ? t("calls.via_phone") : t("calls.via_browser")}</p>
        </div>
        {call.status === "ringing" || call.status === "in_progress" ? (
          <span className="rounded-full bg-ok px-2.5 py-1 text-xs font-bold text-white animate-pulse-soft">{call.status === "ringing" ? t("calls.ringing") : t("calls.on_call")}</span>
        ) : outcome ? (
          <span className={`rounded-full px-2.5 py-1 text-xs font-bold ${OUTCOME_TONE[outcome] ?? "bg-ink/5"}`}>{OUTCOMES.includes(outcome) ? t(`outcome.${outcome}` as Key) : outcome.replaceAll("_", " ")}</span>
        ) : null}
      </summary>
      <div className="space-y-2 border-t border-line px-4 py-3">
        {call.summary && <p className="rounded-lg bg-paper-deep/60 px-3 py-2 text-sm text-ink-soft">{call.summary}</p>}
        {call.transcript.length === 0 && <p className="text-sm text-muted">{t("calls.no_words")}</p>}
        <ul className="space-y-2">
          {call.transcript.map((t, i) => (
            <li key={i} className={`flex ${t.role === "agent" ? "justify-start" : "justify-end"}`}>
              <div className={`max-w-[85%] rounded-2xl px-3.5 py-2 text-[15px] ${t.role === "agent" ? "rounded-bl-md bg-info-soft text-ink" : "rounded-br-md bg-ok-soft text-ink"}`}>
                <p className="flex items-center gap-1 text-[11px] font-bold uppercase tracking-wide text-muted">
                  {t.role === "agent" && <Bot className="size-3" aria-hidden />}{t.role === "agent" ? "Agent" : "Karigar"} · {fmtTime(t.at)}
                </p>
                <p>{t.text}</p>
              </div>
            </li>
          ))}
        </ul>
        {call.outcome?.degraded && <p className="text-xs text-faint">The AI fell back to the fixed script ({call.outcome.degraded}).</p>}
      </div>
    </details>
  );
}
