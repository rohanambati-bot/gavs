"use client";

import { DatabaseBackup, Fingerprint, Link2, Lock, ShieldAlert, ShieldCheck, Smartphone } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, ReceiptCode } from "@/components/ui/primitives";
import { toast } from "@/components/ui/toast";
import { api, errorText } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { useT } from "@/lib/i18n";
import type { VerifyResult } from "@/lib/types";

export function LedgerScreen() {
  const { t, lang } = useT();
  const [result, setResult] = useState<VerifyResult | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  async function verify() {
    setBusy("verify");
    try {
      // A short pause so the check reads as a check, not a cached answer.
      const [r] = await Promise.all([api<VerifyResult>("/api/ledger/verify"), new Promise((ok) => setTimeout(ok, 450))]);
      setResult(r);
    } catch (e) {
      toast(errorText(e), "bad");
    } finally {
      setBusy(null);
    }
  }

  async function act(path: string, done: (r: Record<string, unknown>) => string) {
    setBusy(path);
    try {
      const r = await api<Record<string, unknown>>(path, { body: {} });
      toast(done(r));
    } catch (e) {
      toast(errorText(e), "bad");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="font-display text-[2rem] font-semibold tracking-tight">{t("ledger.title")}</h1>
        <p className="mt-1 max-w-2xl text-muted">{t("ledger.subtitle")}</p>
      </div>

      <Card data-tour="verify" className="overflow-hidden">
        <div className="flex flex-col items-center gap-5 px-6 py-8 text-center">
          <Button size="xl" onClick={verify} loading={busy === "verify"} icon={<ShieldCheck className="size-6" />}>{t("ledger.verify")}</Button>
          {!result && <p className="max-w-md text-sm text-muted">Walks the chain from the first entry, recomputes every fingerprint, and checks them against the receipt codes already sent to karigars.</p>}
        </div>
        {result && (
          <div aria-live="polite" className={`border-t-4 px-6 py-6 animate-rise ${result.ok ? "border-ok bg-ok-soft/40" : "border-bad bg-bad-soft/50"}`}>
            {result.ok ? (
              <div className="flex items-start gap-4">
                <ShieldCheck className="size-10 shrink-0 text-ok" aria-hidden />
                <div className="space-y-1">
                  <p className="font-display text-2xl font-semibold text-ok">{t("ledger.ok")}</p>
                  <p className="text-ink-soft"><strong className="num">{result.checked}</strong> {t("ledger.entries")} · <strong className="num">{result.witnessed}</strong> {t("ledger.witnessed")}</p>
                  <p className="flex flex-wrap items-center gap-2 text-sm text-muted">{t("ledger.fingerprint")}: <ReceiptCode code={result.fingerprint} /> <span>· {fmtDateTime(result.verified_at, lang)}</span></p>
                </div>
              </div>
            ) : (
              <div className="flex items-start gap-4">
                <ShieldAlert className="size-10 shrink-0 text-bad" aria-hidden />
                <div className="min-w-0 space-y-2">
                  <p className="font-display text-2xl font-semibold text-bad">{t("ledger.broken")}</p>
                  <p className="text-[17px] font-medium leading-relaxed text-ink">{result.first_break?.message}</p>
                  {result.first_break?.receipt_code && (
                    <div className="flex flex-wrap items-center gap-2 text-sm">
                      <span className="text-muted">Karigar holds</span><ReceiptCode code={result.first_break.receipt_code} />
                      <span className="text-muted">· the record now hashes to</span>
                      <span className="rounded-md border border-bad/40 bg-bad-soft px-2 py-1 font-mono text-sm text-bad line-through decoration-2">{result.first_break.current_code}</span>
                    </div>
                  )}
                  {result.first_break?.backup && <p className="text-sm text-ink-soft">The separate nightly backup still says: <strong>{result.first_break.backup}</strong>.</p>}
                  {result.first_break?.job_id && <Link href={`/jobs/${result.first_break.job_id}`} className="inline-block text-sm font-semibold text-bahi hover:underline">Open the job →</Link>}
                </div>
              </div>
            )}
          </div>
        )}
      </Card>

      <div className="grid gap-4 md:grid-cols-2">
        <Layer icon={Link2} title="1 · Chain">Each entry stores the fingerprint of the one before it. Change one and every check after it fails.</Layer>
        <Layer icon={Lock} title="2 · Database lock">The database refuses edits and deletes on the record. Mistakes are fixed with a new correction entry.</Layer>
        <Layer icon={Smartphone} title="3 · Outside witness">Every WhatsApp message to a karigar ends with a receipt code. A rewritten database no longer matches the codes on his phone.</Layer>
        <Layer icon={DatabaseBackup} title="4 · Backup and open check">A nightly export goes to separate storage, and anyone can check a receipt code against the log.</Layer>
      </div>

      <Card className="flex flex-col gap-3 p-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="font-semibold">Share and protect</p>
          <p className="text-sm text-muted">These also run on their own every night.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" icon={<Fingerprint className="size-4" />} loading={busy === "/api/ledger/fingerprint"}
            onClick={() => act("/api/ledger/fingerprint", (r) => r.already ? `Already sent today: ${r.code}` : `Fingerprint ${r.code} sent to both sides`)}>
            {t("ledger.send_fingerprint")}
          </Button>
          <Button variant="secondary" icon={<DatabaseBackup className="size-4" />} loading={busy === "/api/ledger/backup"}
            onClick={() => act("/api/ledger/backup", (r) => `Backed up ${r.events} entries (${r.fingerprint})`)}>
            {t("ledger.backup")}
          </Button>
          <Link href="/check" className="inline-flex h-11 items-center rounded-xl px-4 text-[15px] font-semibold text-bahi hover:bg-bahi-soft">{t("ledger.check_code")} →</Link>
        </div>
      </Card>
      <p className="text-center text-xs text-muted">Tamper-evident, not tamper-proof: the log cannot stop a change, but it makes every change visible.</p>
    </div>
  );
}

function Layer({ icon: Icon, title, children }: { icon: typeof Lock; title: string; children: React.ReactNode }) {
  return (
    <Card className="flex gap-3 p-4">
      <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-gold-soft text-gold"><Icon className="size-5" aria-hidden /></span>
      <div><p className="font-semibold">{title}</p><p className="mt-0.5 text-sm text-muted">{children}</p></div>
    </Card>
  );
}
