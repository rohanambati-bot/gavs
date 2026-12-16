"use client";

import { CheckCircle2, CircleDashed, Download, LogOut } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import useSWR, { useSWRConfig } from "swr";
import { Button } from "@/components/ui/button";
import { Field, GramsInput, Input, RupeesInput, Segmented } from "@/components/ui/field";
import { Card, SectionTitle } from "@/components/ui/primitives";
import { toast } from "@/components/ui/toast";
import { forgetSessionCache } from "@/lib/swr-session";
import { api, errorText, fetcher } from "@/lib/api";
import { fmtDate, formatMg, formatRate } from "@/lib/format";
import { useMe, useToday } from "@/lib/hooks";
import { useT } from "@/lib/i18n";
import type { Me } from "@/lib/types";

type Rate = { karat: number; paise_per_g: number; date: string; source: string };

export function SettingsScreen() {
  const { t, lang } = useT();
  const router = useRouter();
  const { mutate: m } = useSWRConfig();
  const { data: me, mutate: mutateMe } = useMe();
  const { data: today } = useToday();
  const { data: rates, mutate } = useSWR<Rate[]>("/api/rates", fetcher);
  const [karat, setKarat] = useState(22);
  const [rupees, setRupees] = useState("");
  const [source, setSource] = useState("IBJA");
  const [tol, setTol] = useState("");
  const [gstin, setGstin] = useState<string | null>(null);
  const [gstError, setGstError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  async function saveRate() {
    setBusy("rate");
    try {
      await api("/api/rates", { body: { date: today?.today, karat, rupees_per_g: rupees, source } });
      toast(t("settings.rate_saved", { karat, date: fmtDate(today?.today, lang) }));
      setRupees("");
      mutate();
      m("/api/today");
    } catch (e) {
      toast(errorText(e), "bad");
    } finally {
      setBusy(null);
    }
  }

  async function saveTolerance() {
    setBusy("tol");
    try {
      await api("/api/shop/settings", { method: "PUT", body: { loss_tolerance_g: tol } });
      toast(t("settings.tol_saved"));
      mutateMe();
    } catch (e) {
      toast(errorText(e), "bad");
    } finally {
      setBusy(null);
    }
  }

  async function saveGstin() {
    setBusy("gst");
    setGstError(null);
    try {
      await api("/api/shop/settings", { method: "PUT", body: { gstin: (gstin ?? "").trim() } });
      toast(t("gst.saved"));
      setGstin(null);
      mutateMe();
    } catch (e) {
      setGstError(errorText(e));
    } finally {
      setBusy(null);
    }
  }

  async function logout() {
    try {
      await api("/api/auth/logout", { body: {} });
      forgetSessionCache();
    } catch (e) {
      toast(errorText(e), "bad");
      return;
    }
    await m(() => true, undefined, { revalidate: false });
    router.replace("/login");
  }

  const ig = me?.integrations;
  if (!me) return null;
  if (me.shop_id.startsWith("shop_jury_")) {
    return (
      <div className="mx-auto max-w-3xl space-y-4">
        <h1 className="font-display text-[2rem] font-semibold tracking-tight">{t("settings.title")}</h1>
        <p className="text-muted">{t("settings.practice_locked")}</p>
        <Button variant="secondary" onClick={logout} icon={<LogOut className="size-4" />}>{t("settings.logout")}</Button>
      </div>
    );
  }
  return (
    <div className="mx-auto max-w-3xl space-y-8">
      <h1 className="font-display text-[2rem] font-semibold tracking-tight">{t("settings.title")}</h1>

      <section>
        <SectionTitle>{t("settings.rates")}</SectionTitle>
        <Card className="space-y-4 p-5">
          <ul className="divide-y divide-line">
            {(rates ?? []).map((r) => (
              <li key={r.karat} className="flex items-center justify-between py-2.5">
                <span className="font-semibold">{r.karat}K</span>
                <span className="text-sm text-muted">{r.source} · {fmtDate(r.date, lang)}</span>
                <span className="num font-semibold">{formatRate(r.paise_per_g)}</span>
              </li>
            ))}
          </ul>
          <div className="grid gap-3 border-t border-line pt-4 sm:grid-cols-[auto_1fr_1fr_auto] sm:items-end">
            <Field label={t("settings.karat")}><Segmented label={t("settings.karat")} value={karat} onChange={setKarat} options={[22, 24, 18].map((k) => ({ value: k, label: `${k}K` }))} /></Field>
            <Field label={t("settings.per_gram")} htmlFor="rate"><RupeesInput id="rate" value={rupees} onChange={setRupees} placeholder="12313" /></Field>
            <Field label={t("settings.source")} htmlFor="src"><Input id="src" value={source} onChange={(e) => setSource(e.target.value)} /></Field>
            <Button loading={busy === "rate"} disabled={!rupees || !source.trim()} onClick={saveRate}>{t("settings.rate_add")}</Button>
          </div>
          <p className="text-xs text-muted">{t("settings.rate_note")}</p>
        </Card>
      </section>

      <section>
        <SectionTitle>{t("settings.tolerance")}</SectionTitle>
        <Card className="flex flex-col gap-3 p-5 sm:flex-row sm:items-end">
          <div className="flex-1">
            <Field label={`${t("settings.tolerance")} · ${t("settings.tol_now", { w: formatMg(me?.loss_tolerance_mg ?? 0) })}`} htmlFor="tol" hint={t("settings.tolerance_hint")}>
              <GramsInput id="tol" value={tol} onChange={setTol} placeholder="0.020" />
            </Field>
          </div>
          <Button variant="secondary" loading={busy === "tol"} disabled={!tol} onClick={saveTolerance}>{t("common.save")}</Button>
        </Card>
      </section>

      <section>
        <SectionTitle>{t("gst.title")}</SectionTitle>
        <Card className="space-y-4 p-5" data-tour="gst">
          <p className="text-sm text-muted">{t("gst.sub")}</p>
          <Field label={t("gst.gstin")} htmlFor="gstin" error={gstError ?? undefined}>
            <div className="flex gap-2">
              <Input id="gstin" value={gstin ?? me?.gstin ?? ""} maxLength={15} autoCapitalize="characters" spellCheck={false}
                placeholder="29ABCDE1234F1Z5" className="max-w-64 font-mono uppercase tracking-wider" invalid={Boolean(gstError)}
                onChange={(e) => setGstin(e.target.value.toUpperCase())} />
              <Button variant="secondary" loading={busy === "gst"} disabled={gstin === null || gstin === (me?.gstin ?? "")} onClick={saveGstin}>{t("common.save")}</Button>
            </div>
          </Field>
          {(() => {
            const d = today?.today ?? "";
            if (!d) return null;
            const y = Number(d.slice(0, 4));
            const fy = Number(d.slice(5, 7)) >= 4 ? y : y - 1;
            const label = `${fy}-${String((fy + 1) % 100).padStart(2, "0")}`;
            return (
              <div>
                <p className="text-sm font-semibold">{t("gst.download", { fy: label })}</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {([["1", t("gst.h1")], ["2", t("gst.h2")], ["all", t("gst.year")]] as const).map(([half, name]) => (
                    <a key={half} href={`/api/reports/itc04?fy=${fy}&half=${half}`} download
                      className="inline-flex h-10 items-center gap-1.5 rounded-lg border border-line-strong bg-card px-3 text-sm font-semibold hover:border-ink/30">
                      <Download className="size-4" aria-hidden /> {name}
                    </a>
                  ))}
                </div>
                <p className="mt-2 text-xs text-muted">{t("gst.due")}</p>
              </div>
            );
          })()}
        </Card>
      </section>

      <section>
        <SectionTitle>{t("settings.integrations")}</SectionTitle>
        <Card className="divide-y divide-line">
          <Integration on={ig?.whatsapp === "meta"} name="WhatsApp" detail={ig?.whatsapp === "meta" ? "WhatsApp Cloud API" : t("settings.i_wa_sim")} />
          <Integration on={ig?.telephony === "plivo"} name={t("settings.i_calls")} detail={ig?.telephony === "plivo" ? "Plivo" : t("settings.i_calls_browser")} />
          <Integration on={Boolean(ig?.speech)} name={t("settings.i_speech")} detail={ig?.speech ? t("settings.i_speech_on") : t("settings.i_speech_off")} />
          <Integration on={Boolean(ig?.lyzr?.configured)} name={t("settings.i_ai")} detail={lyzrDetail(ig?.lyzr, t)} />
          <Integration on={ig?.ai?.photo === "gemini"} name="Gemini" detail={ig?.ai?.photo === "gemini" ? t("settings.i_gemini_on") : t("settings.i_gemini_off")} />
        </Card>
      </section>

      <Button variant="ghost" icon={<LogOut className="size-4" />} onClick={logout}>{t("settings.logout")}</Button>
    </div>
  );
}

function Integration({ on, name, detail }: { on: boolean; name: string; detail: string }) {
  return (
    <div className="flex items-center gap-3 px-5 py-3.5">
      {on ? <CheckCircle2 className="size-5 text-ok" aria-hidden /> : <CircleDashed className="size-5 text-faint" aria-hidden />}
      <div><p className="font-semibold">{name}</p><p className="text-sm text-muted">{detail}</p></div>
    </div>
  );
}

function lyzrDetail(l: NonNullable<Me["integrations"]["lyzr"]> | undefined, t: ReturnType<typeof useT>["t"]): string {
  if (!l?.configured) return t("settings.lyzr_off");
  const ready = Object.values(l.agents).filter(Boolean).length;
  if (ready === 0) return t("settings.lyzr_noagents");
  const parts = [t("settings.lyzr_agents", { ready, model: l.model }), t("settings.lyzr_runs", { n: l.runs_today, cap: l.daily_cap })];
  if (l.last_latency_ms) parts.push(t("settings.lyzr_last", { s: (l.last_latency_ms / 1000).toFixed(1) }));
  if (l.last_error) parts.push(t("settings.lyzr_err", { err: l.last_error }));
  return parts.join(" · ");
}
