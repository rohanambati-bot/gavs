"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/primitives";
import { api, errorText } from "@/lib/api";
import { fmtDate, formatMg, formatPaise, itemName, type Lang } from "@/lib/format";
import { useT, type Key } from "@/lib/i18n";
import type { TermChange } from "@/lib/types";

type Row = { field: string; before: number | string | null; after: number | string | null };
/** Read only known accounting fields. Unknown/incomplete data must never look like approval-ready terms. */
export function termRows(change: TermChange): Row[] {
  const p = change.payload;
  const basis = change.basis;
  const target = [...(basis?.issues ?? []), ...(basis?.returns ?? [])].find((x) => x.seq === p.target_seq);
  const before: Record<string, number | string | null | undefined> = change.before ?? { ...target, labour_paise: basis?.labour_paise, wastage_bp: basis?.wastage_bp, item: basis?.item };
  if (change.kind === "due_date") return typeof p.new_date === "string" && typeof (p.old_date ?? basis?.due_date) === "string"
    ? [{ field: "due_date", before: p.old_date ?? basis!.due_date!, after: p.new_date }] : [];
  if (change.kind === "top_up") return typeof p.gross_mg === "number" ? [{ field: "gross_mg", before: 0, after: p.gross_mg }, ...(typeof p.fineness === "number" ? [{ field: "fineness", before: null, after: p.fineness }] : [])] : [];
  const known = new Set(["gross_mg", "piece_mg", "stones_mg", "scrap_mg", "dust_mg", "dust_recovered_fine_mg", "labour_paise", "wastage_bp", "karat", "fineness", "item"]);
  const entries = Object.entries(p.changes ?? {});
  if (!entries.length || entries.some(([key]) => !known.has(key) || before[key] === undefined || (key === "item" && (typeof before[key] !== "string" || typeof p.changes?.[key] !== "string")))) return [];
  return entries.map(([field, after]) => ({ field, before: before[field] ?? null, after }));
}
const labels: Record<string, Key> = { item: "job.new.item", gross_mg: "correct.f_weight", piece_mg: "return.piece", stones_mg: "return.stones", scrap_mg: "return.scrap", dust_mg: "return.dust", dust_recovered_fine_mg: "correct.f_refined", labour_paise: "correct.f_labour", wastage_bp: "correct.f_wastage", due_date: "terms.due_date", karat: "job.new.karat", fineness: "terms.fineness" };
function value(field: string, n: Row["before"], lang: Lang) {
  if (n === null) return "—";
  if (field === "due_date") return fmtDate(String(n), lang, true);
  if (field === "item" && typeof n === "string") return itemName(n, lang);
  if (typeof n !== "number") return "—";
  if (field.endsWith("_mg")) return formatMg(n);
  if (field === "labour_paise") return formatPaise(n, { exact: true });
  if (field === "wastage_bp") return `${n / 100}%`;
  return field === "karat" ? `${n}K` : `${n}‰`;
}

export function TermChanges({ changes = [], endpoint, worker = false, onChanged }: { changes?: TermChange[]; endpoint: string; worker?: boolean; onChanged: () => void | Promise<unknown> }) {
  const { t, lang } = useT();
  const [busy, setBusy] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  async function decide(seq: number, approve: boolean) {
    setBusy(`${seq}-${approve}`); setProblem(null);
    try { await api(endpoint, { body: { proposal_seq: seq, approve } }); await onChanged(); }
    catch (e) { setProblem(errorText(e)); }
    finally { setBusy(null); }
  }
  if (!changes.length) return null;
  return <section aria-label={t("terms.title")} className="space-y-3">
    {problem && <p role="alert" className="text-sm text-bad">{problem}</p>}
    {[...changes].reverse().map((change) => {
      const rows = termRows(change);
      const pending = change.status === "pending";
      return <Card key={change.seq} className={`space-y-3 p-4 ${pending ? "border-info/40 bg-info-soft/30" : ""}`}>
        <h2 className="font-semibold">{t("terms.title")} · {t(`terms.${change.kind}`)}</h2>
        <p className={`text-sm ${pending ? "font-semibold text-info" : "text-muted"}`}>{t(`terms.${change.status}`)}</p>
        {change.payload.target_seq != null && <p className="text-xs text-muted">{t("terms.entry", { seq: change.payload.target_seq })}</p>}
        {rows.length ? <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr className="border-b border-line"><th className="py-2"><span className="sr-only">{t("terms.title")}</span></th><th className="px-2 py-2">{t(pending ? "terms.current" : "terms.before")}</th><th className="px-2 py-2">{t("terms.proposed")}</th></tr></thead><tbody>{rows.map((row) => <tr key={row.field} className="border-b border-line/60"><th scope="row" className="py-2 pr-3 font-medium">{t(labels[row.field])}</th><td className="whitespace-nowrap px-2 py-2 num">{value(row.field, row.before, lang)}</td><td className="whitespace-nowrap px-2 py-2 num font-semibold">{value(row.field, row.after, lang)}</td></tr>)}</tbody></table></div> : <p role="alert" className="text-sm text-bad">{t("terms.invalid")}</p>}
        {change.reason && <p className="text-sm text-ink-soft">“{change.reason}”</p>}
        {pending && <div className="no-print flex flex-wrap gap-2">{worker && <Button variant="ok" disabled={busy !== null || !rows.length} loading={busy === `${change.seq}-true`} onClick={() => decide(change.seq, true)}>{t("terms.approve")}</Button>}<Button variant="secondary" disabled={busy !== null} loading={busy === `${change.seq}-false`} onClick={() => decide(change.seq, false)}>{t(worker ? "terms.reject" : "terms.cancel")}</Button></div>}
      </Card>;
    })}
  </section>;
}
