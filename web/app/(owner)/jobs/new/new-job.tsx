"use client";

import { ArrowLeft, CalendarHeart, Send, Volume2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { useSWRConfig } from "swr";
import { ScalePhotoButton } from "@/components/owner/scale-photo";
import { VoiceCapture } from "@/components/owner/voice-capture";
import { Button } from "@/components/ui/button";
import { Checkbox, Field, GramsInput, Input, RupeesInput, Segmented, Select } from "@/components/ui/field";
import { Card, KeyValue, Weight } from "@/components/ui/primitives";
import { toast } from "@/components/ui/toast";
import { api, ApiError, errorText } from "@/lib/api";
import { FINENESS, ITEMS, fmtDate, gramsToMg, itemName } from "@/lib/format";
import { useKarigars, useMe, useToday } from "@/lib/hooks";
import { updatePracticeTour, usePracticeTour } from "@/lib/practice-tour";
import { TOUR_COPY } from "@/components/tour/copy";
import { useT } from "@/lib/i18n";
import { sendOrQueue } from "@/lib/offline";
import { say } from "@/lib/speech";
import type { JobDetail, ParsedJob } from "@/lib/types";

type Form = {
  karigar_id: string; item: string; karat: number; weight_g: string; wastage_pct: string; labour_rupees: string;
  due_date: string; occasion: boolean; occasion_date: string;
};

const ISSUE_TIMEOUT_MS = 8000;

// No item is chosen until the owner says or taps one, so an item nobody chose cannot slip into the record.
const EMPTY: Form = { karigar_id: "", item: "", karat: 22, weight_g: "", wastage_pct: "", labour_rupees: "",
  due_date: "", occasion: false, occasion_date: "" };

function addDays(iso: string, n: number) {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

export function NewJobScreen() {
  const { t, lang } = useT();
  const router = useRouter();
  const { mutate } = useSWRConfig();
  const { data: me } = useMe();
  const tour = usePracticeTour();
  const guided = me?.demo && tour?.mode === "active" && tour.stage === 1 && tour.practice.shop_id === me.shop_id ? tour : null;
  const { data: today } = useToday();
  const { data: karigars } = useKarigars();
  const [form, setForm] = useState<Form>(EMPTY);
  const [filled, setFilled] = useState<Set<keyof Form>>(new Set());
  const [heard, setHeard] = useState<ParsedJob | null>(null);
  const [dictationMode, setDictationMode] = useState<"new" | "correct">("new");
  const [parsing, setParsing] = useState(false);
  const [issuing, setIssuing] = useState(false);
  const [issueWaking, setIssueWaking] = useState(false);
  const [photoIds, setPhotoIds] = useState<string[]>([]);
  const [errors, setErrors] = useState<Partial<Record<keyof Form | "form", string>>>({});
  const [source, setSource] = useState<"form" | "voice">("form");

  const todayIso = today?.today ?? "";
  const active = (karigars ?? []).filter((k) => !k.erased);
  const set = <K extends keyof Form>(k: K, v: Form[K]) => {
    setForm((f) => ({ ...f, [k]: v }));
    setErrors((e) => ({ ...e, [k]: undefined }));
  };

  const mg = gramsToMg(form.weight_g || "");
  const fine = mg ? Math.floor((mg * FINENESS[form.karat]) / 1000) : null;
  const wastageBp = /^\d{1,2}(\.\d{1,2})?$/.test(form.wastage_pct) ? Math.round(Number(form.wastage_pct) * 100) : null;
  const allowance = mg && wastageBp !== null ? Math.round((mg * wastageBp) / 10000) : null;
  const karigar = active.find((k) => k.id === form.karigar_id);

  async function fromSpeech(text: string) {
    setParsing(true);
    try {
      const p = await api<ParsedJob>("/api/voice/parse-job", { body: { text } });
      setHeard(p);
      setSource("voice");
      const next: Partial<Form> = {};
      if (p.karigar_id) next.karigar_id = p.karigar_id;
      if (p.item) next.item = p.item;
      if (p.karat) next.karat = p.karat;
      if (p.weight_g) next.weight_g = p.weight_g;
      if (p.wastage_pct) next.wastage_pct = p.wastage_pct;
      if (p.labour_rupees) next.labour_rupees = p.labour_rupees;
      if (p.due_date) next.due_date = p.due_date;
      const correction = dictationMode === "correct" && (!next.karigar_id || next.karigar_id === form.karigar_id);
      const draft = { ...(correction ? form : EMPTY), ...next };
      if (!correction) setPhotoIds([]);
      setErrors({});
      setForm(draft);
      setDictationMode("new");
      setFilled(new Set(Object.keys(next) as (keyof Form)[]));
      setTimeout(() => setFilled(new Set()), 2400);
      readBack(draft);
    } catch (e) {
      toast(errorText(e), "bad");
    } finally {
      setParsing(false);
    }
  }

  function readBack(draft = form) {
    const person = active.find((k) => k.id === draft.karigar_id);
    const line = [
      lang === "en" ? person?.name : person?.name_local || person?.name,
      draft.item && itemName(draft.item, lang),
      draft.weight_g && `${t("job.new.weight")} ${draft.weight_g} ${t("voice.grams")}`,
      `${t("job.new.karat")} ${draft.karat} ${t("voice.karat")}`,
      draft.labour_rupees && `${t("job.new.labour")} ₹${draft.labour_rupees}`,
      draft.wastage_pct && `${t("job.new.wastage")} ${draft.wastage_pct}%`,
      draft.due_date && `${t("job.new.due")} ${fmtDate(draft.due_date, lang)}`,
    ].filter(Boolean).join(". ");
    say(line, lang, me?.integrations.speech
      ? () => fetch("/api/voice/speak", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: line, language: lang }) })
        .then((r) => (r.ok ? r.blob() : Promise.reject(new Error("tts"))))
      : undefined);
  }

  function validate(): boolean {
    const e: typeof errors = {};
    if (!form.karigar_id) e.karigar_id = t("job.new.err_karigar");
    if (!form.item) e.item = t("job.new.err_item");
    if (!mg) e.weight_g = t("job.new.err_weight");
    if (wastageBp === null) e.wastage_pct = t("job.new.err_wastage");
    else if (wastageBp > 3000) e.wastage_pct = t("job.new.err_wastage_high");
    if (!form.due_date) e.due_date = t("job.new.err_due");
    else if (form.due_date < todayIso) e.due_date = t("job.new.err_due_past");
    if (form.occasion && (!form.occasion_date || form.occasion_date < form.due_date)) e.occasion_date = t("job.new.err_occasion");
    setErrors(e);
    return Object.keys(e).length === 0;
  }

  async function issue(ev: React.FormEvent) {
    ev.preventDefault();
    if (parsing || issuing || !validate()) return;
    setIssuing(true);
    const waking = window.setTimeout(() => setIssueWaking(true), ISSUE_TIMEOUT_MS);
    try {
      const body = {
        karigar_id: form.karigar_id, item: form.item, karat: form.karat, weight_g: form.weight_g,
        wastage_pct: form.wastage_pct, labour_rupees: form.labour_rupees || "0", due_date: form.due_date,
        occasion: form.occasion ? { kind: "wedding", date: form.occasion_date } : null, photo_ids: photoIds, source,
      };
      const out = await sendOrQueue<JobDetail>("issue", "/api/jobs", body,
        `${karigar?.name ?? ""} · ${form.weight_g} g · ${itemName(form.item, lang)}`, me?.demo === true, ISSUE_TIMEOUT_MS);
      mutate((k) => typeof k === "string" && (k === "/api/today" || k.startsWith("/api/jobs") || k === "/api/karigars" || k.startsWith("/api/agent/desk")));
      if (out.queued) {
        // No network: it waits on this phone (the banner shows it). Stay here, ready for the next one.
        toast(t("job.new.offline_saved"), "info");
        setForm(EMPTY);
        setHeard(null);
        setPhotoIds([]);
        setIssuing(false);
        return;
      }
      const job = out.result;
      if (guided && job.karigar.id === guided.practice.karigar_id) {
        updatePracticeTour(tour => tour.practice.shop_id === guided.practice.shop_id ? { ...tour, job: job.id } : tour);
      }
      toast(t("job.new.sent", { no: job.job_no, name: job.karigar.name }));
      router.push(`/jobs/${job.id}?new=1`);
    } catch (e) {
      if (e instanceof ApiError && e.field) setErrors({ [e.field as keyof Form]: e.message });
      else setErrors({ form: errorText(e) });
      setIssuing(false);
    } finally {
      window.clearTimeout(waking);
      setIssueWaking(false);
    }
  }

  const glow = (k: keyof Form) => (filled.has(k) ? "rounded-2xl bg-gold-soft/80 ring-2 ring-gold/40 transition-all duration-700" : "transition-all duration-700");
  const dueChips = useMemo(() => {
    if (!todayIso) return [];
    const next5 = (() => { let d = addDays(todayIso, 1); while (d.slice(8, 10) !== "05") d = addDays(d, 1); return d; })();
    return [
      { label: lang === "hi" ? "5 तारीख" : "5th", value: next5 },
      { label: lang === "hi" ? "+7 दिन" : "+7 days", value: addDays(todayIso, 7) },
      { label: lang === "hi" ? "+15 दिन" : "+15 days", value: addDays(todayIso, 15) },
    ];
  }, [todayIso, lang]);

  return (
    <div data-jury-parsed={heard ? "true" : "false"} className="mx-auto max-w-5xl">
      <Link href="/" className="mb-4 inline-flex items-center gap-1.5 text-sm font-semibold text-muted hover:text-ink">
        <ArrowLeft className="size-4" aria-hidden /> {t("common.back")}
      </Link>
      <h1 className="font-display text-[2rem] font-semibold tracking-tight">{t("job.new.title")}</h1>
      <p className="mt-1 max-w-xl text-muted">{t("job.new.subtitle")}</p>

      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_340px]">
        <div className="space-y-6">
          <Card className="ruled p-6">
            {Object.keys(form).some((key) => form[key as keyof Form] !== EMPTY[key as keyof Form]) && (
              <fieldset disabled={parsing || issuing} className="mb-4">
                <legend className="mb-2 text-sm font-semibold">{t("voice.draft_mode")}</legend>
                <Segmented label={t("voice.draft_mode")} value={dictationMode} onChange={setDictationMode}
                  options={[{ value: "new", label: t("voice.new_draft") }, { value: "correct", label: t("voice.correct_draft") }]} />
              </fieldset>
            )}
            <VoiceCapture
              lyzrDictation={Boolean(me?.integrations.lyzr_dictation)}
              serverSpeech={Boolean(me?.integrations.speech)}
              onText={fromSpeech}
              busy={parsing || issuing}
              ready={Boolean(me)}
            />
            {heard && heard.missing.length > 0 && (
              <p className="mt-4 rounded-xl bg-warn-soft px-3 py-2 text-center text-sm font-medium text-warn">
                {t("job.new.missing")}: {heard.missing.join(", ")}
              </p>
            )}
            {heard && (heard.conflicts?.length ?? 0) > 0 && (
              <p className="mt-2 rounded-xl bg-warn-soft px-3 py-2 text-center text-sm font-medium text-warn">
                {t("job.new.conflicts")}: {heard.conflicts!.join(", ")}
              </p>
            )}
            {heard && (heard.check?.length ?? 0) > 0 && (
              <p className="mt-2 text-center text-sm text-muted">
                {t("job.new.check")}: {heard.check!.join(", ")}
              </p>
            )}
          </Card>

          <form id="new-job" data-tour="new-job" onSubmit={issue} noValidate className="space-y-5">
            {guided && <Button type="button" data-tour={form.weight_g ? undefined : "practice-draft"} variant="secondary" disabled={!todayIso || issuing || !active.some(k => k.id === guided.practice.karigar_id)}
              onClick={() => {
                setForm({ ...EMPTY, karigar_id: guided.practice.karigar_id, item: "haar", weight_g: "62.400",
                  wastage_pct: "8", labour_rupees: "25000", due_date: addDays(todayIso, 3) });
                setErrors({});
              }}>{TOUR_COPY[lang].practiceDraft}</Button>}
            <div className={glow("karigar_id")}>
              <Field label={t("job.new.karigar")} htmlFor="karigar" error={errors.karigar_id}>
                <Select id="karigar" value={form.karigar_id} onChange={(e) => set("karigar_id", e.target.value)}
                  aria-invalid={Boolean(errors.karigar_id) || undefined}>
                  <option value="">{t("job.new.choose_karigar")}</option>
                  {active.map((k) => (
                    <option key={k.id} value={k.id}>{k.name}{k.name_local ? ` · ${k.name_local}` : ""}</option>
                  ))}
                </Select>
              </Field>
            </div>

            <div className={glow("item")}>
              <Field label={t("job.new.item")} error={errors.item}>
                <Segmented label={t("job.new.item")} value={form.item} onChange={(v) => set("item", v)}
                  options={Object.keys(ITEMS).slice(0, 8).map((k) => ({ value: k, label: itemName(k, lang) }))} />
              </Field>
            </div>

            <div className="grid gap-5 sm:grid-cols-2">
              <div className={glow("weight_g")}>
                <Field label={t("job.new.weight")} htmlFor="weight" error={errors.weight_g}>
                  <div className="flex gap-2">
                    <div className="flex-1">
                      <GramsInput id="weight" value={form.weight_g} onChange={(v) => set("weight_g", v)} invalid={Boolean(errors.weight_g)} />
                    </div>
                    <ScalePhotoButton compact onRead={(g, id) => { if (g) set("weight_g", g); setPhotoIds((p) => [...p, id]); }} />
                  </div>
                </Field>
              </div>
              <div className={glow("karat")}>
                <Field label={t("job.new.karat")}>
                  <Segmented label={t("job.new.karat")} value={form.karat} onChange={(v) => set("karat", v)}
                    options={[24, 22, 18, 14].map((k) => ({ value: k, label: `${k}K` }))} />
                </Field>
              </div>
              <div className={glow("wastage_pct")}>
                <Field label={t("job.new.wastage")} htmlFor="wastage" error={errors.wastage_pct}
                  hint={allowance !== null ? `${t("job.new.allowance")}: ${(allowance / 1000).toFixed(3)} g` : undefined}>
                  <div className="relative">
                    <Input id="wastage" inputMode="decimal" value={form.wastage_pct} placeholder="8"
                      onChange={(e) => /^\d{0,2}(\.\d{0,2})?$/.test(e.target.value) && set("wastage_pct", e.target.value)}
                      invalid={Boolean(errors.wastage_pct)} className="num pr-9 text-lg font-semibold" />
                    <span className="pointer-events-none absolute right-3.5 top-1/2 -translate-y-1/2 font-semibold text-muted">%</span>
                  </div>
                </Field>
              </div>
              <div className={glow("labour_rupees")}>
                <Field label={t("job.new.labour")} htmlFor="labour" optional={t("common.optional")}>
                  <RupeesInput id="labour" value={form.labour_rupees} onChange={(v) => set("labour_rupees", v)} placeholder="25000" />
                </Field>
              </div>
            </div>

            <div className={glow("due_date")}>
              <Field label={t("job.new.due")} htmlFor="due" error={errors.due_date}>
                <div className="flex flex-wrap items-center gap-2">
                  <Input id="due" type="date" min={todayIso || undefined} value={form.due_date} onChange={(e) => set("due_date", e.target.value)}
                    invalid={Boolean(errors.due_date)} className="max-w-52" />
                  {dueChips.map((c) => (
                    <button key={c.label} type="button" onClick={() => set("due_date", c.value)}
                      className={`h-10 rounded-full border px-3 text-sm font-semibold ${form.due_date === c.value ? "border-bahi bg-bahi-soft text-bahi" : "border-line-strong bg-white text-ink-soft hover:border-ink/30"}`}>
                      {c.label}
                    </button>
                  ))}
                </div>
              </Field>
            </div>

            <Checkbox checked={form.occasion} onChange={(v) => set("occasion", v)}>
              <span className="inline-flex items-center gap-1.5 font-semibold"><CalendarHeart className="size-4 text-bahi" aria-hidden /> {t("job.new.occasion")}</span>
              <span className="block text-xs text-muted">{t("job.new.occasion_hint")}</span>
            </Checkbox>
            {form.occasion && (
              <Field label={t("job.new.occasion_date")} htmlFor="occ" error={errors.occasion_date}>
                <Input id="occ" type="date" min={form.due_date || todayIso} value={form.occasion_date}
                  onChange={(e) => set("occasion_date", e.target.value)} className="max-w-52" />
              </Field>
            )}
            {errors.form && <p role="alert" className="rounded-xl bg-bad-soft px-3 py-2 text-sm font-medium text-bad">{errors.form}</p>}
          </form>
        </div>

        {/* The parchi as it will be sent */}
        <aside className="lg:sticky lg:top-8 lg:self-start">
          <Card className="perforated overflow-visible">
            <div className="border-b border-dashed border-line-strong px-5 pb-4 pt-6">
              <p className="text-xs font-bold uppercase tracking-[0.16em] text-gold">{t("job.detail.parchi")}</p>
              <p className="mt-1 font-display text-xl font-semibold">{karigar?.name ?? "—"}</p>
              <p className="text-sm text-muted">{itemName(form.item, lang)} · {form.karat}K ({FINENESS[form.karat]})</p>
            </div>
            <dl className="px-5 py-3">
              <KeyValue label={t("job.new.weight")} strong><Weight mg={mg} size="lg" /></KeyValue>
              <KeyValue label={t("job.new.fine")}><Weight mg={fine} /></KeyValue>
              <KeyValue label={t("job.new.wastage")}>{form.wastage_pct ? `${form.wastage_pct}%` : "—"}</KeyValue>
              <KeyValue label={t("job.new.allowance")}><Weight mg={allowance} /></KeyValue>
              <KeyValue label={t("job.new.labour")}>{form.labour_rupees ? `₹${Number(form.labour_rupees).toLocaleString("en-IN")}` : "—"}</KeyValue>
              <KeyValue label={t("job.new.due")} strong>{fmtDate(form.due_date, lang, true)}</KeyValue>
            </dl>
            <div className="space-y-2.5 border-t border-line px-5 py-4">
              <Button type="button" variant="secondary" full icon={<Volume2 className="size-4" />}
                disabled={!form.karigar_id || !mg} onClick={() => readBack()}>
                {t("job.new.readback")}
              </Button>
              <Button data-tour={form.weight_g ? "issue-practice" : undefined} type="submit" form="new-job" size="lg" full loading={issuing} disabled={parsing} icon={<Send className="size-4" />}>
                {issuing ? t("job.new.issuing") : t("job.new.issue")}
              </Button>
              {issueWaking && <p role="status" className="text-center text-sm text-bahi">{t("job.new.issue_waking")}</p>}
              <p className="text-center text-xs text-muted">
                {t("job.new.issue_hint")}
              </p>
            </div>
          </Card>
        </aside>
      </div>
    </div>
  );
}
