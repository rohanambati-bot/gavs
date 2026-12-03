"use client";

import { MessageCircleQuestion } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { Card } from "@/components/ui/primitives";
import { toast } from "@/components/ui/toast";
import { api, errorText } from "@/lib/api";
import { type Key, useT } from "@/lib/i18n";
import type { AskResult } from "@/lib/types";

const SUGGEST: Key[] = ["ask.placeholder", "ask.s_owe", "ask.s_gold", "ask.s_wastage", "ask.s_due", "ask.s_pay"];

/** Questions in plain words, answered from the shop's own record with the same numbers the screens show. */
export function AskCard() {
  const { t, lang } = useT();
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState<AskResult | null>(null);

  async function ask(question: string) {
    if (question.trim().length < 2) return;
    setQ(question);
    setBusy(true);
    try {
      setRes(await api<AskResult>("/api/ask", { body: { question, lang } }));
    } catch (e) {
      toast(errorText(e), "bad");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="p-5" data-tour="ask">
      <h2 className="flex items-center gap-2 font-display text-xl font-semibold">
        <MessageCircleQuestion className="size-5 text-gold" aria-hidden /> {t("ask.title")}
      </h2>
      <form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); void ask(q); }}>
        <Input value={q} maxLength={200} onChange={(e) => setQ(e.target.value)} placeholder={t("ask.placeholder")} aria-label={t("ask.title")} />
        <Button type="submit" loading={busy} disabled={q.trim().length < 2}>{t("ask.button")}</Button>
      </form>
      <div className="mt-3 flex flex-wrap gap-2">
        {SUGGEST.map((k) => (
          <button key={k} type="button" onClick={() => ask(t(k))}
            className="rounded-full border border-line-strong bg-card px-3 py-1.5 text-sm font-semibold text-ink-soft hover:border-ink/30">
            {t(k)}
          </button>
        ))}
      </div>
      {res && (
        <div className="mt-4 rounded-xl bg-paper-deep/50 p-4" aria-live="polite">
          <p className="font-semibold text-ink">{res.answer}</p>
          {res.rows.length > 0 && (
            <ul className="mt-2 divide-y divide-line">
              {res.rows.map((r) => {
                const href = r.job_id ? `/jobs/${r.job_id}` : r.karigar_id ? `/karigars/${r.karigar_id}` : null;
                const body = <><span className="min-w-0 flex-1 truncate">{r.label}</span><span className="num font-semibold">{r.value}</span></>;
                return (
                  <li key={`${r.label}-${r.value}`}>
                    {href ? <Link href={href} className="flex items-center gap-3 py-2 text-sm hover:text-bahi">{body}</Link>
                      : <p className="flex items-center gap-3 py-2 text-sm">{body}</p>}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
      <p className="mt-3 text-xs text-muted">{t("ask.note")}</p>
    </Card>
  );
}
