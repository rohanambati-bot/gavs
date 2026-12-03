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
          {!result && <p className="max-w-md text-sm text-muted">{t("ledger.verify_hint")}</p>}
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
                      <span className="text-muted">{t("ledger.karigar_holds")}</span><ReceiptCode code={result.first_break.receipt_code} />
                      <span className="text-muted">{t("ledger.now_hashes")}</span>
                      <span className="rounded-md border border-bad/40 bg-bad-soft px-2 py-1 font-mono text-sm text-bad line-through decoration-2">{result.first_break.current_code}</span>
                    </div>
                  )}
                  {result.first_break?.backup && <p className="text-sm text-ink-soft">{t("ledger.backup_says", { value: result.first_break.backup })}</p>}
                  {result.first_break?.job_id && <Link href={`/jobs/${result.first_break.job_id}`} className="inline-block text-sm font-semibold text-bahi hover:underline">{t("ledger.open_job")}</Link>}
                </div>
              </div>
            )}
          </div>
        )}
      </Card>

      <div className="grid gap-4 md:grid-cols-2">
        <Layer icon={Link2} title={t("ledger.l1_title")}>{t("ledger.l1")}</Layer>
        <Layer icon={Lock} title={t("ledger.l2_title")}>{t("ledger.l2")}</Layer>
        <Layer icon={Smartphone} title={t("ledger.l3_title")}>{t("ledger.l3")}</Layer>
        <Layer icon={DatabaseBackup} title={t("ledger.l4_title")}>{t("ledger.l4")}</Layer>
      </div>

      <Card className="flex flex-col gap-3 p-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="font-semibold">{t("ledger.share_title")}</h2>
          <p className="text-sm text-muted">{t("ledger.share_hint")}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" icon={<Fingerprint className="size-4" />} loading={busy === "/api/ledger/fingerprint"}
            onClick={() => act("/api/ledger/fingerprint", (r) => r.already ? t("ledger.fp_already", { code: String(r.code) }) : t("ledger.fp_sent", { code: String(r.code) }))}>
            {t("ledger.send_fingerprint")}
          </Button>
          <Button variant="secondary" icon={<DatabaseBackup className="size-4" />} loading={busy === "/api/ledger/backup"}
            onClick={() => act("/api/ledger/backup", (r) => t("ledger.backed_up", { n: String(r.events), code: String(r.fingerprint) }))}>
            {t("ledger.backup")}
          </Button>
          <Link href="/check" className="inline-flex h-11 items-center rounded-xl px-4 text-[15px] font-semibold text-bahi hover:bg-bahi-soft">{t("ledger.check_code")} →</Link>
        </div>
      </Card>
      <p className="text-center text-xs text-muted">{t("ledger.footer")}</p>
    </div>
  );
}

function Layer({ icon: Icon, title, children }: { icon: typeof Lock; title: string; children: React.ReactNode }) {
  return (
    <Card className="flex gap-3 p-4">
      <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-gold-soft text-gold"><Icon className="size-5" aria-hidden /></span>
      <div><h2 className="font-semibold">{title}</h2><p className="mt-0.5 text-sm text-muted">{children}</p></div>
    </Card>
  );
}
