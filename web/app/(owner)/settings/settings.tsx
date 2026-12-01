"use client";

import { CheckCircle2, CircleDashed, LogOut } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import useSWR, { useSWRConfig } from "swr";
import { Button } from "@/components/ui/button";
import { Field, GramsInput, Input, RupeesInput, Segmented } from "@/components/ui/field";
import { Card, SectionTitle } from "@/components/ui/primitives";
import { toast } from "@/components/ui/toast";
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
  const [busy, setBusy] = useState<string | null>(null);

  async function saveRate() {
    setBusy("rate");
    try {
      await api("/api/rates", { body: { date: today?.today, karat, rupees_per_g: rupees, source } });
      toast(`${karat}K rate saved for ${fmtDate(today?.today, lang)}`);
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
      toast("Tolerance saved. It applies to the next loss check.");
      mutateMe();
    } catch (e) {
      toast(errorText(e), "bad");
    } finally {
      setBusy(null);
    }
  }

  async function logout() {
    await api("/api/auth/logout", { body: {} }).catch(() => {});
    await m(() => true, undefined, { revalidate: false });
    router.replace("/login");
  }

  const ig = me?.integrations;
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
            <Field label="Karat"><Segmented label="Karat" value={karat} onChange={setKarat} options={[22, 24, 18].map((k) => ({ value: k, label: `${k}K` }))} /></Field>
            <Field label="₹ per gram" htmlFor="rate"><RupeesInput id="rate" value={rupees} onChange={setRupees} placeholder="12313" /></Field>
            <Field label="Source" htmlFor="src"><Input id="src" value={source} onChange={(e) => setSource(e.target.value)} /></Field>
            <Button loading={busy === "rate"} disabled={!rupees || !source.trim()} onClick={saveRate}>{t("settings.rate_add")}</Button>
          </div>
          <p className="text-xs text-muted">A loss check uses the latest rate on or before that day, and saves the rate, date and source with the result for good.</p>
        </Card>
      </section>

      <section>
        <SectionTitle>{t("settings.tolerance")}</SectionTitle>
        <Card className="flex flex-col gap-3 p-5 sm:flex-row sm:items-end">
          <div className="flex-1">
            <Field label={`${t("settings.tolerance")} · now ${formatMg(me?.loss_tolerance_mg ?? 0)}`} htmlFor="tol" hint={t("settings.tolerance_hint")}>
              <GramsInput id="tol" value={tol} onChange={setTol} placeholder="0.020" />
            </Field>
          </div>
          <Button variant="secondary" loading={busy === "tol"} disabled={!tol} onClick={saveTolerance}>{t("common.save")}</Button>
        </Card>
      </section>

      <section>
        <SectionTitle>{t("settings.integrations")}</SectionTitle>
        <Card className="divide-y divide-line">
          <Integration on={ig?.whatsapp === "meta"} name="WhatsApp" detail={ig?.whatsapp === "meta" ? "WhatsApp Cloud API" : "Simulator — messages show on the demo phone"} />
          <Integration on={ig?.telephony === "plivo"} name="Phone calls" detail={ig?.telephony === "plivo" ? "Plivo" : "Browser phone (same agent, no phone number needed)"} />
          <Integration on={Boolean(ig?.speech)} name="Speech (Sarvam)" detail={ig?.speech ? "Saaras speech-to-text, Bulbul voice" : "Off — the browser's own Hindi voice and recognition are used"} />
          <Integration on={Boolean(ig?.lyzr?.configured)} name="AI (Lyzr)" detail={lyzrDetail(ig?.lyzr)} />
          <Integration on={ig?.ai?.photo === "gemini"} name="Gemini" detail={ig?.ai?.photo === "gemini" ? "Scale photos, and backup when Lyzr is unavailable" : "Off — type the weight; rules and the fixed call script are the backup"} />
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

function lyzrDetail(l: NonNullable<Me["integrations"]["lyzr"]> | undefined): string {
  if (!l?.configured) return "Off — set LYZR_API_KEY, then run lyzr-setup";
  const ready = Object.values(l.agents).filter(Boolean).length;
  if (ready === 0) return "Key set — run `uv run python -m app.cli lyzr-setup` to create the agents";
  const parts = [`${ready}/4 agents · ${l.model}`, `${l.runs_today}/${l.daily_cap} runs today`];
  if (l.last_latency_ms) parts.push(`last reply ${(l.last_latency_ms / 1000).toFixed(1)} s`);
  if (l.last_error) parts.push(`last error: ${l.last_error}`);
  return parts.join(" · ");
}
