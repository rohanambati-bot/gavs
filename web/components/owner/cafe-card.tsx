"use client";

import { KeyRound, Printer, Volume2 } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/primitives";
import { toast } from "@/components/ui/toast";
import { api, errorText } from "@/lib/api";
import { fmtDateTime, type Lang } from "@/lib/format";
import { useMe } from "@/lib/hooks";
import { translate, useT } from "@/lib/i18n";
import { say } from "@/lib/speech";
import type { KarigarDetail } from "@/lib/types";

/**
 * JanAI Café assisted path: for a karigar with no smartphone, the operator (or the owner) reads the consent aloud in
 * his language, records that he agreed, and gives him a printed one-time code to set his own helpline PIN.
 */
export function CafeCard({ k, onChange }: { k: KarigarDetail; onChange: () => void }) {
  const { t, lang } = useT();
  const { data: me } = useMe();
  const his = (k.language ?? "hi") as Lang;
  const consentText = translate(his, "cafe.consent");
  const [busy, setBusy] = useState<string | null>(null);
  const [code, setCode] = useState<{ code: string; expires_at: string } | null>(null);

  function readAloud() {
    void say(consentText, his, me?.integrations.speech
      ? () => fetch("/api/voice/speak", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: consentText, language: his }) })
        .then((r) => (r.ok ? r.blob() : Promise.reject(new Error("tts"))))
      : undefined);
  }

  async function agreed() {
    setBusy("consent");
    try {
      await api(`/api/karigars/${k.id}/consent`, { method: "PUT", body: { calls_consent: true } });
      toast(t("cafe.consent_saved"));
      onChange();
    } catch (e) {
      toast(errorText(e), "bad");
    } finally {
      setBusy(null);
    }
  }

  async function issue(kind: "pin-setup-code" | "pin-reset") {
    setBusy(kind);
    try {
      setCode(await api<{ code: string; expires_at: string }>(`/api/karigars/${k.id}/${kind}`, { method: "POST" }));
      onChange();
    } catch (e) {
      toast(errorText(e), "bad");
    } finally {
      setBusy(null);
    }
  }

  function print() {
    document.body.classList.add("print-slip");
    const done = () => { document.body.classList.remove("print-slip"); window.removeEventListener("afterprint", done); };
    window.addEventListener("afterprint", done);
    window.print();
  }

  const pinLabel = k.pin === "set" ? t("cafe.pin_set") : k.pin === "locked" ? t("cafe.pin_locked") : t("cafe.pin_unset");
  return (
    <Card className="space-y-3 p-4" data-tour="cafe">
      <div>
        <h2 className="font-semibold">{t("cafe.title")}</h2>
        <p className="mt-1 text-sm text-muted">{t("cafe.sub")}</p>
      </div>
      <blockquote lang={his} className="rounded-xl border border-line bg-paper/60 px-3 py-2.5 text-sm leading-relaxed text-ink-soft">{consentText}</blockquote>
      <div className="flex flex-wrap gap-2">
        <Button size="sm" variant="secondary" onClick={readAloud} icon={<Volume2 className="size-4" />}>{t("cafe.read")}</Button>
        {!k.calls_consent && <Button size="sm" loading={busy === "consent"} onClick={agreed}>{t("cafe.agreed")}</Button>}
      </div>
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
        <p className="text-sm"><span className="text-muted">{t("cafe.pin_state")}:</span> <span className={`font-semibold ${k.pin === "locked" ? "text-bad" : k.pin === "set" ? "text-ok" : "text-ink"}`}>{pinLabel}</span></p>
        {k.pin === "unset" || !k.pin ? (
          <Button size="sm" variant="secondary" loading={busy === "pin-setup-code"} onClick={() => issue("pin-setup-code")} icon={<KeyRound className="size-4" />}>{t("cafe.code")}</Button>
        ) : (
          <Button size="sm" variant="secondary" loading={busy === "pin-reset"} onClick={() => issue("pin-reset")} icon={<KeyRound className="size-4" />}>{t("cafe.reset")}</Button>
        )}
      </div>
      {code && (
        <div className="slip-print rounded-xl border-2 border-dashed border-ink/30 bg-card p-4 text-center" lang={his}>
          <p className="text-xs font-bold uppercase tracking-[0.16em] text-muted">{translate(his, "cafe.slip_title")}</p>
          <p className="mt-1 font-semibold">{k.name_local ?? k.name}</p>
          <p className="mt-3 text-xs text-muted">{translate(his, "cafe.code_label")}</p>
          <p className="num font-mono text-4xl font-bold tracking-[0.3em]">{code.code}</p>
          <p className="mt-3 text-sm leading-relaxed">{translate(his, "cafe.slip_steps")}</p>
          <p className="mt-2 text-xs text-muted">{translate(his, "cafe.expires", { time: fmtDateTime(code.expires_at, his) })}</p>
          <Button size="sm" variant="secondary" className="no-print mt-3" onClick={print} icon={<Printer className="size-4" />}>{t("cafe.print")}</Button>
          {lang !== his && <p className="no-print mt-2 text-xs text-muted">{translate(lang, "cafe.slip_steps")}</p>}
        </div>
      )}
    </Card>
  );
}
