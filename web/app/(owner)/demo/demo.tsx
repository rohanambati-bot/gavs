"use client";

import { Clock, FastForward, Lock, PhoneCall, RotateCcw, ShieldAlert, Smartphone, Sparkles, UserCog } from "lucide-react";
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
import { useT } from "@/lib/i18n";
import type { DemoState } from "@/lib/types";

/** The 3-minute run, step by step, plus reset. Hidden from the main navigation on phones. */
export function DemoScreen() {
  const { lang } = useT();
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
  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <DemoRibbon label="Simulated demo data" />
          <h1 className="mt-2 font-display text-[2rem] font-semibold tracking-tight">Demo controls</h1>
          <p className="text-muted">Run the story, reset, and run it again between judges.</p>
        </div>
        <Card className="flex items-center gap-3 px-4 py-3">
          <Clock className="size-5 text-gold" aria-hidden />
          <div>
            <p className="text-xs font-semibold text-muted">Demo clock</p>
            <p className="num font-semibold">{data ? new Date(data.now).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "short" }) : "—"}</p>
          </div>
          {data && data.offset_s !== 0 && (
            <Button size="sm" variant="ghost" loading={busy === "clock"} onClick={() => run("clock", "/api/demo/clock/reset", {}, () => "Back to real time")}>
              Real time
            </Button>
          )}
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-[1fr_300px]">
        <div className="space-y-3">
          <Step n={1} title="The owner speaks the job" icon={Sparkles}>
            <p>“Ramesh ko 62.4 gram 22 carat diya, 8% wastage, 5 tareekh tak.” If the mic fails on stage, create it in one tap.</p>
            <div className="flex flex-wrap gap-2">
              <ButtonLink href="/jobs/new" size="sm">Open New job</ButtonLink>
              <Button size="sm" variant="secondary" loading={busy === "create"}
                onClick={() => run("create", "/api/demo/create-job", {}, () => "Slide 6 job issued and sent to Ramesh")}>
                Create the slide 6 job
              </Button>
            </div>
          </Step>
          <Step n={2} title="A judge plays Ramesh" icon={Smartphone}>
            <p>Open the job and put its QR on the projector. The judge confirms on their own phone; the owner’s screen turns green live.</p>
            {job && <ButtonLink href={`/jobs/${job.id}`} size="sm" variant="secondary">Job #{job.job_no} · {job.status} · due {fmtDate(job.due_date, lang)}</ButtonLink>}
          </Step>
          <Step n={3} title="The agent calls before the due date" icon={PhoneCall}>
            <p>Jump the clock to one day before the due date. The agent rings Ramesh’s phone within seconds. Ramesh says “do din aur lagenge”.</p>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" icon={<FastForward className="size-4" />} loading={busy === "jump"} disabled={!job}
                onClick={() => run("jump", "/api/demo/jump", { job_id: job?.id, days_before_due: 1 }, (r) => `Clock is now ${String(r.local).replace("T", " ")}. Calling Ramesh.`)}>
                Jump to 1 day before due
              </Button>
              <Button size="sm" variant="secondary" loading={busy === "ring"} disabled={!job}
                onClick={() => run("ring", "/api/demo/ring", {}, () => "Ringing Ramesh now")}>
                Ring now (no jump)
              </Button>
            </div>
          </Step>
          <Step n={4} title="Return from a photo of the scale" icon={Sparkles}>
            <p>Piece 52.310 g, scrap 2.940 g, dust 0.538 g → 1.620 g unexplained, ₹19,947. Both approve; record the payment.</p>
            {job && <ButtonLink href={`/jobs/${job.id}/return`} size="sm" variant="secondary">Log the return</ButtonLink>}
          </Step>
          <Step n={5} title="Nobody can quietly rewrite the record" icon={ShieldAlert}>
            <p>First the app itself tries to edit the return and is refused. Then a database admin bypasses the lock and changes one weight. Press Verify.</p>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="secondary" icon={<Lock className="size-4" />} loading={busy === "app"} disabled={!data?.tamper_target}
                onClick={() => run("app", "/api/demo/tamper/app-edit", {}, (r) => { setRefusal(String(r.refused)); })}>
                Try to edit from the app
              </Button>
              <Button size="sm" variant="danger" icon={<UserCog className="size-4" />} loading={busy === "insider"} disabled={!data?.tamper_target}
                onClick={() => run("insider", "/api/demo/tamper/insider-edit", { piece_g: "54.310" }, (r) => `Entry ${r.seq} quietly changed: piece 52.310 g → 54.310 g`)}>
                Insider edit
              </Button>
              <ButtonLink href="/ledger" size="sm">Go to Verify</ButtonLink>
            </div>
            {refusal && <p className="rounded-lg bg-ink px-3 py-2 font-mono text-xs text-[#ffb4a8]">✗ {refusal}</p>}
          </Step>
        </div>

        <aside className="space-y-4">
          <Card data-tour="helpline" className="space-y-3 p-4 text-center">
            <p className="font-semibold">Ramesh’s phone</p>
            <p className="text-sm text-muted">Open on the team phone: WhatsApp and the agent’s calls land here.</p>
            {phoneUrl && <div className="flex justify-center"><QR value={phoneUrl} size={180} label="Ramesh’s demo phone" /></div>}
            <div className="flex flex-wrap justify-center gap-2">
              {phoneUrl && <CopyButton text={phoneUrl} label="Copy link" done="Copied" />}
              {phoneUrl && <Link href={phoneUrl.replace(/^https?:\/\/[^/]+/, "")} target="_blank" className="inline-flex h-9 items-center rounded-lg px-3 text-sm font-semibold text-bahi hover:bg-bahi-soft">Open ↗</Link>}
            </div>
          </Card>
          <Card className="space-y-3 p-4">
            <p className="font-semibold">Between runs</p>
            <Button full variant="secondary" loading={busy === "tick"} onClick={() => run("tick", "/api/demo/tick", {}, (r) => `Agent rounds: ${JSON.stringify((r.calls as unknown[]).length)} call checks, ${r.reminders} reminders, ${r.nudges} nudges`)}>
              Run the agent’s rounds now
            </Button>
            <Button full variant="danger" icon={<RotateCcw className="size-4" />} onClick={() => setConfirmReset(true)}>Reset demo data</Button>
          </Card>
        </aside>
      </div>

      <Sheet open={confirmReset} onClose={() => setConfirmReset(false)} title="Reset demo data?"
        description="Wipes everything (including the record) and reloads the simulated shop. Demo mode only."
        footer={<div className="flex gap-2"><Button full variant="secondary" onClick={() => setConfirmReset(false)}>Cancel</Button>
          <Button full variant="danger" loading={busy === "reset"} onClick={() => run("reset", "/api/demo/reset", {}, () => { setConfirmReset(false); setRefusal(null); return "Demo reset"; })}>Reset</Button></div>}>
        <p className="text-sm text-ink-soft">The clock returns to real time. Phone links stay the same.</p>
      </Sheet>
    </div>
  );
}

function Step({ n, title, icon: Icon, children }: { n: number; title: string; icon: typeof Clock; children: React.ReactNode }) {
  return (
    <Card className="flex gap-4 p-4">
      <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-bahi font-display font-semibold text-white">{n}</span>
      <div className="min-w-0 flex-1 space-y-2.5 text-sm text-ink-soft">
        <p className="flex items-center gap-2 text-base font-semibold text-ink"><Icon className="size-4 text-gold" aria-hidden /> {title}</p>
        {children}
      </div>
    </Card>
  );
}
