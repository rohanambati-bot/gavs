"use client";

import { Clock, FastForward, Lock, PhoneCall, RotateCcw, ShieldAlert, Smartphone, Sparkles, UserCog, Users } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import useSWR, { useSWRConfig } from "swr";
import { Button, ButtonLink } from "@/components/ui/button";
import { Card, CopyButton, DemoRibbon } from "@/components/ui/primitives";
import { QR } from "@/components/ui/qr";
import { Sheet } from "@/components/ui/sheet";
import { toast } from "@/components/ui/toast";
import { api, errorText, fetcher } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { type Key, useT } from "@/lib/i18n";
import type { DemoState } from "@/lib/types";

/** The 3-minute run, step by step, plus reset. Hidden from the main navigation on phones. */
export function DemoScreen() {
  const { t, lang } = useT();
  const { data, mutate } = useSWR<DemoState>("/api/demo/state", fetcher, { refreshInterval: 5000 });
  const { mutate: m } = useSWRConfig();
  const [busy, setBusy] = useState<string | null>(null);
  const [refusal, setRefusal] = useState<string | null>(null);
  const [confirmReset, setConfirmReset] = useState(false);

  async function run(key: string, path: string, body: object, done: (r: Record<string, unknown>) => string | void) {
    setBusy(key);
    try {
      const r = await api<Record<string, unknown>>(path, { body });
      const msg = done(r);
      if (msg) toast(msg);
      mutate();
      m(() => true);
    } catch (e) {
      toast(errorText(e), "bad");
    } finally {
      setBusy(null);
    }
  }

  const job = data?.demo_job;
  const phoneUrl = data?.ramesh_phone_url ?? "";
  const portalUrl = data?.ramesh_portal_url ?? "";
  const local = (u: string) => u.replace(/^https?:\/\/[^/]+/, "");
  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <DemoRibbon label={t("common.simulated")} />
          <h1 className="mt-2 font-display text-[2rem] font-semibold tracking-tight">{t("demo.title")}</h1>
          <p className="text-muted">{t("demo.sub")}</p>
          <p className="mt-1 text-sm text-muted">{t("demo.resets")}</p>
        </div>
        <Card className="flex items-center gap-3 px-4 py-3">
          <Clock className="size-5 text-gold" aria-hidden />
          <div>
            <p className="text-xs font-semibold text-muted">{t("demo.clock")}</p>
            <p className="num font-semibold">{data ? `${fmtDate(data.local.slice(0, 10), lang, true)} ${data.local.slice(11, 16)}` : "—"}</p>
          </div>
          {data && data.offset_s !== 0 && (
            <Button size="sm" variant="ghost" loading={busy === "clock"} onClick={() => run("clock", "/api/demo/clock/reset", {}, () => t("demo.back_real"))}>
              {t("demo.real_time")}
            </Button>
          )}
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-[1fr_300px]">
        <div className="space-y-3">
          <Step n={1} title={t("demo.s1")} icon={Sparkles}>
            <p><span lang="hi">“{t("job.new.example")}”</span> {t("demo.s1_text")}</p>
            <div className="flex flex-wrap gap-2">
              <ButtonLink href="/jobs/new" size="sm">{t("demo.open_new")}</ButtonLink>
              <Button size="sm" variant="secondary" loading={busy === "create"}
                onClick={() => run("create", "/api/demo/create-job", {}, () => t("demo.created"))}>
                {t("demo.create")}
              </Button>
            </div>
          </Step>
          <Step n={2} title={t("demo.s2")} icon={Smartphone}>
            <p>{t("demo.s2_text")}</p>
            {job ? (
              <ButtonLink href={`/jobs/${job.id}`} size="sm" variant="secondary">
                {t("demo.s2_job", { no: job.job_no, status: t(`status.${job.status}` as Key), date: fmtDate(job.due_date, lang) })}
              </ButtonLink>
            ) : (
              <p className="rounded-lg bg-warn-soft px-3 py-2 text-sm font-semibold text-warn">{t("demo.s2_first")}</p>
            )}
          </Step>
          <Step n={3} title={t("demo.s3")} icon={PhoneCall}>
            <p>{t("demo.s3_text")}</p>
            <div className="flex flex-wrap items-center gap-2">
              <Button size="sm" icon={<FastForward className="size-4" />} loading={busy === "jump"} disabled={!job}
                onClick={() => run("jump", "/api/demo/jump", { job_id: job?.id, days_before_due: 1 }, (r) => t("demo.jumped", { time: String(r.local).replace("T", " ") }))}>
                {t("demo.jump")}
              </Button>
              <Button size="sm" variant="secondary" loading={busy === "ring"} disabled={!job}
                onClick={() => run("ring", "/api/demo/ring", {}, () => t("demo.ringing"))}>
                {t("demo.ring")}
              </Button>
              {phoneUrl && <Link href={local(phoneUrl)} target="_blank" className="inline-flex h-9 items-center rounded-lg px-3 text-sm font-semibold text-bahi hover:bg-bahi-soft">{t("demo.open_phone")} ↗</Link>}
            </div>
            {data?.ringing && (
              <p className="inline-flex items-center gap-1.5 rounded-full bg-ok-soft px-2.5 py-1 text-xs font-semibold text-ok">
                <PhoneCall className="size-3.5" aria-hidden /> {t("demo.ringing")}
              </p>
            )}
          </Step>
          <Step n={4} title={t("demo.s4")} icon={Sparkles}>
            <p>{t("demo.s4_text")}</p>
            {job && <ButtonLink href={`/jobs/${job.id}/return`} size="sm" variant="secondary">{t("demo.log_return")}</ButtonLink>}
          </Step>
          <Step n={5} title={t("demo.s5")} icon={ShieldAlert}>
            <p>{t("demo.s5_text")}</p>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="secondary" icon={<Lock className="size-4" />} loading={busy === "app"} disabled={!data?.tamper_target}
                onClick={() => run("app", "/api/demo/tamper/app-edit", {}, (r) => { setRefusal(String(r.refused)); })}>
                {t("demo.try_edit")}
              </Button>
              <Button size="sm" variant="danger" icon={<UserCog className="size-4" />} loading={busy === "insider"} disabled={!data?.tamper_target}
                onClick={() => run("insider", "/api/demo/tamper/insider-edit", { piece_g: "54.310" }, (r) => t("demo.insider_done", { seq: String(r.seq) }))}>
                {t("demo.insider")}
              </Button>
              <ButtonLink href="/ledger" size="sm">{t("demo.go_verify")}</ButtonLink>
            </div>
            {refusal && <p className="rounded-lg bg-ink px-3 py-2 font-mono text-xs text-[#ffb4a8]">✗ {refusal}</p>}
          </Step>
          <Step n={6} title={t("demo.s6")} icon={Users}>
            <p>{t("demo.s6_text")}</p>
            {portalUrl && <Link href={local(portalUrl)} target="_blank" className="inline-flex h-9 items-center rounded-lg px-3 text-sm font-semibold text-bahi hover:bg-bahi-soft">{t("demo.his_page")} ↗</Link>}
          </Step>
        </div>

        <aside className="space-y-4">
          <Card data-tour="helpline" className="space-y-3 p-4 text-center">
            <h2 className="font-semibold">{t("demo.phone")}</h2>
            <p className="text-sm text-muted">{t("demo.phone_text")}</p>
            {phoneUrl && <div className="flex justify-center"><QR value={phoneUrl} size={180} label={t("demo.phone")} /></div>}
            <div className="flex flex-wrap justify-center gap-2">
              {phoneUrl && <CopyButton text={phoneUrl} label={t("common.copy")} done={t("common.copied")} />}
              {phoneUrl && <Link href={local(phoneUrl)} target="_blank" className="inline-flex h-9 items-center rounded-lg px-3 text-sm font-semibold text-bahi hover:bg-bahi-soft">{t("common.open")} ↗</Link>}
            </div>
          </Card>
          <Card className="space-y-3 p-4">
            <h2 className="font-semibold">{t("demo.between")}</h2>
            <Button full variant="secondary" loading={busy === "tick"} onClick={() => run("tick", "/api/demo/tick", {}, (r) => t("demo.rounds_done", { calls: (r.calls as unknown[]).length, reminders: String(r.reminders), nudges: String(r.nudges) }))}>
              {t("demo.rounds")}
            </Button>
            <Button full variant="danger" icon={<RotateCcw className="size-4" />} onClick={() => setConfirmReset(true)}>{t("demo.reset")}</Button>
          </Card>
        </aside>
      </div>

      <Sheet open={confirmReset} onClose={() => setConfirmReset(false)} title={t("demo.reset_q")}
        description={t("demo.reset_desc")}
        footer={<div className="flex gap-2"><Button full variant="secondary" onClick={() => setConfirmReset(false)}>{t("common.cancel")}</Button>
          <Button full variant="danger" loading={busy === "reset"} onClick={() => run("reset", "/api/demo/reset", {}, () => { setConfirmReset(false); setRefusal(null); return t("demo.reset_done"); })}>{t("demo.reset_btn")}</Button></div>}>
        <p className="text-sm text-ink-soft">{t("demo.reset_note")}</p>
      </Sheet>
    </div>
  );
}

function Step({ n, title, icon: Icon, children }: { n: number; title: string; icon: typeof Clock; children: React.ReactNode }) {
  return (
    <Card className="flex gap-4 p-4">
      <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-bahi font-display font-semibold text-white">{n}</span>
      <div className="min-w-0 flex-1 space-y-2.5 text-sm text-ink-soft">
        <h2 className="flex items-center gap-2 text-base font-semibold text-ink"><Icon className="size-4 text-gold" aria-hidden /> {title}</h2>
        {children}
      </div>
    </Card>
  );
}
