"use client";

import { ChevronRight, PhoneCall, UserPlus } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Checkbox, Field, Input, Segmented } from "@/components/ui/field";
import { Avatar, Empty, Money, Skeleton, Weight } from "@/components/ui/primitives";
import { Sheet } from "@/components/ui/sheet";
import { toast } from "@/components/ui/toast";
import { api, ApiError, errorText } from "@/lib/api";
import { useKarigars } from "@/lib/hooks";
import { LANG_NAMES, LANGS, type Lang } from "@/lib/format";
import { useT } from "@/lib/i18n";
import type { KarigarSummary } from "@/lib/types";

export function KarigarsScreen() {
  const { t } = useT();
  const { data, mutate } = useKarigars();
  const [adding, setAdding] = useState(false);
  return (
    <div className="space-y-5">
      <div className="flex items-end justify-between gap-3">
        <h1 className="font-display text-[2rem] font-semibold tracking-tight">{t("nav.karigars")}</h1>
        <Button onClick={() => setAdding(true)} icon={<UserPlus className="size-4" />}>{t("karigar.add")}</Button>
      </div>
      {!data ? (
        <div className="grid gap-3 md:grid-cols-2">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-28" />)}</div>
      ) : data.length ? (
        <div className="grid gap-3 md:grid-cols-2">{data.map((k) => <KarigarCard key={k.id} k={k} />)}</div>
      ) : (
        <Empty title="No karigars yet.">Add the first one to start issuing gold.</Empty>
      )}
      <AddKarigar open={adding} onClose={() => setAdding(false)} onAdded={() => mutate()} />
    </div>
  );
}

function KarigarCard({ k }: { k: KarigarSummary }) {
  const { t, lang } = useT();
  return (
    <Link href={`/karigars/${k.id}`}
      className="group flex items-center gap-4 rounded-[var(--radius-card)] border border-line bg-card p-4 shadow-card transition hover:border-line-strong">
      <Avatar name={k.name ?? "?"} size={52} />
      <div className="min-w-0 flex-1">
        <p className="truncate font-display text-lg font-semibold">{k.erased ? "Karigar (erased)" : k.name}</p>
        <p className="truncate text-sm text-muted">{k.name_local ?? ""}{k.name_local && k.phone ? " · " : ""}{k.phone ?? ""}</p>
        <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm">
          <span><span className="text-muted">{t("karigar.holds")} </span><Weight mg={k.gold_held_mg} size="sm" /></span>
          <span><span className="text-muted">{t("karigar.owed")} </span><Money paise={k.owed_paise} className={k.owed_paise ? "text-bahi" : ""} /></span>
          <span className="text-muted">{k.open_jobs} {t("karigar.open_jobs")}</span>
        </div>
      </div>
      <div className="flex flex-col items-end gap-2">
        {k.calls_consent && <PhoneCall className="size-4 text-ok" aria-label={{ en: "Agreed to agent calls", hi: "फ़ोन की सहमति", kn: "ಕರೆಗಳಿಗೆ ಒಪ್ಪಿಗೆ ಇದೆ", te: "ఫోన్ కాల్స్‌కు అంగీకారం ఉంది" }[lang]} />}
        <ChevronRight className="size-5 text-faint transition group-hover:translate-x-0.5" aria-hidden />
      </div>
    </Link>
  );
}

function AddKarigar({ open, onClose, onAdded }: { open: boolean; onClose: () => void; onAdded: () => void }) {
  const { t } = useT();
  const [f, setF] = useState({ name: "", name_local: "", phone: "", language: "hi" as Lang, calls_consent: true, data_consent: false });
  const [error, setError] = useState<{ field?: string; message: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function save() {
    setBusy(true);
    setError(null);
    try {
      await api("/api/karigars", { body: { ...f, name_local: f.name_local || null } });
      toast(`${f.name} added`);
      onAdded();
      onClose();
      setF({ name: "", name_local: "", phone: "", language: "hi", calls_consent: true, data_consent: false });
    } catch (e) {
      setError({ field: e instanceof ApiError ? (e.field ?? (e.code.includes("phone") ? "phone" : undefined)) : undefined, message: errorText(e) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Sheet open={open} onClose={onClose} title={t("karigar.add")} description="He gets every parchi on this WhatsApp number, in his language."
      footer={<Button full size="lg" loading={busy} disabled={!f.name.trim() || !f.phone.trim() || !f.data_consent} onClick={save}>{t("common.save")}</Button>}>
      <div className="space-y-4 pt-2">
        <Field label={t("karigar.name")} htmlFor="kn" error={error?.field === "name" ? error.message : null}>
          <Input id="kn" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} autoComplete="off" placeholder="Ramesh Soni" />
        </Field>
        <Field label={t("karigar.name_local")} htmlFor="knl" optional={t("common.optional")}>
          <Input id="knl" value={f.name_local} onChange={(e) => setF({ ...f, name_local: e.target.value })} lang="hi" placeholder="रमेश सोनी" />
        </Field>
        <Field label={t("karigar.phone")} htmlFor="kp" error={error?.field === "phone" ? error.message : null}>
          <Input id="kp" type="tel" inputMode="tel" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} placeholder="98200 00014" />
        </Field>
        <Field label={t("karigar.language")}>
          <Segmented label={t("karigar.language")} value={f.language} onChange={(v) => setF({ ...f, language: v })}
            options={LANGS.map((l) => ({ value: l, label: LANG_NAMES[l] }))} />
        </Field>
        <Checkbox checked={f.data_consent} onChange={(v) => setF({ ...f, data_consent: v })}>{t("karigar.data_consent")}</Checkbox>
        <Checkbox checked={f.calls_consent} onChange={(v) => setF({ ...f, calls_consent: v })}>{t("karigar.calls_consent")}</Checkbox>
        <p className="text-xs text-muted">Consent is saved with the time it was given (DPDP Act, 2023). He can withdraw it any time.</p>
        {error && !error.field && <p role="alert" className="rounded-xl bg-bad-soft px-3 py-2 text-sm text-bad">{error.message}</p>}
      </div>
    </Sheet>
  );
}
