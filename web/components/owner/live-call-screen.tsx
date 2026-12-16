"use client";

import { useEffect, useRef, type ReactNode } from "react";
import useSWR from "swr";
import { LivePhoneTranscript, type LiveCall } from "@/components/owner/live-phone-transcript";
import { Card, Money, Weight } from "@/components/ui/primitives";
import { fetcher } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { useJob } from "@/lib/hooks";
import { useT } from "@/lib/i18n";

const STATUS: Record<string, string> = {
  idle: "Line ready",
  ringing: "Calling you now… answer your phone",
  connected: "Call connected",
  ended: "Call ended",
  failed: "The carrier did not confirm the call.",
};
// The AI read a value aloud: matched on the English caption of its lines (the spoken text in English calls).
const READ_GOLD = /\b(gold|hold|held)\b/i;
const READ_OWED = /\b(owed|outstanding|balance|settlement|payable)\b/i;

function Row({ label, changed, children }: { label: string; changed?: string | false; children: ReactNode }) {
  // A key per change replays the highlight each time something new happens on that row.
  return <div key={changed || "same"} data-changed={changed ? "true" : undefined}
    className={`rounded-xl p-2 ${changed ? "bg-gold-soft ring-2 ring-gold motion-safe:animate-rise" : ""}`}>
    <dt className="text-sm text-muted">{label}</dt>
    <dd className="font-semibold">{children}</dd>
  </div>;
}

export function LiveCallScreen({ status, callId, pin, onClose }: {
  status: string; callId?: string | null; pin?: string; onClose: () => void;
}) {
  const { lang } = useT();
  const heading = useRef<HTMLHeadingElement>(null);
  const { data: call } = useSWR<LiveCall>(callId ? `/api/calls/${callId}` : null, fetcher, {
    refreshInterval: (value) => value?.status === "in_progress" ? 4000 : 0,
  });
  const { data: job } = useJob(call?.job_id);

  useEffect(() => { heading.current?.focus(); }, []);
  useEffect(() => {
    const close = (event: KeyboardEvent) => { if (event.key === "Escape") onClose(); };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [onClose]);

  const actions = call?.live_feed?.filter(entry => entry.kind === "action") ?? [];
  const objection = actions.findLast(entry => entry.tool === "report_problem");
  const note = actions.findLast(entry => entry.tool === "log_note");
  const proposal = job?.state.due_proposals.findLast(item => item.call_id === callId);
  const agent = (call?.transcript ?? []).filter(line => line.role === "agent").slice(1)  // after the opening
    .map(line => line.english || (call?.lang === "en" ? line.text : ""));
  const goldRead = agent.some(line => READ_GOLD.test(line));
  const owedRead = agent.some(line => READ_OWED.test(line));
  const captions = [
    proposal && `You asked for more days. The AI sent a request for ${fmtDate(proposal.new_date, lang)}; the due date changes only when the owner approves.`,
    objection && `Your objection is on the job for the owner: “${objection.text}”`,
    note && `Noted on the job: ${note.text}`,
    goldRead && "The AI read your gold held from the record.",
    owedRead && "The AI read the money owed from the record.",
  ].filter(Boolean) as string[];

  return <div role="dialog" aria-modal="true" aria-labelledby="live-call-title"
    className="fixed inset-0 z-50 overflow-auto bg-paper p-4 sm:p-6">
    <div className="mx-auto max-w-6xl space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 id="live-call-title" ref={heading} tabIndex={-1} className="font-display text-2xl font-semibold">Live call</h2>
          <p role="status" className="text-sm font-semibold text-ink-soft">
            {call && call.status !== "in_progress" ? STATUS.ended : STATUS[status] ?? STATUS.connected}
          </p>
        </div>
        <button type="button" onClick={onClose}
          className="rounded-xl border border-line-strong px-4 py-2 font-semibold text-bahi">Back to dashboard</button>
      </div>
      {!callId && pin && status !== "failed" &&
        <p className="text-lg">When the call asks for it, type your practice PIN <strong className="font-mono tracking-widest">{pin}</strong> and #.</p>}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <Card aria-label="Job on the call" className="space-y-3 p-4">
          <h2 className="font-display text-lg font-semibold">{job ? `Job #${job.job_no} · ${job.item}` : "Your practice job"}</h2>
          {job ? <dl className="grid gap-2">
            <Row label="Gold issued"><Weight mg={job.issued_mg} size="sm" /> · {job.karat}K</Row>
            <Row label="Due date" changed={proposal && `due-${proposal.seq}-${proposal.status}`}>
              {fmtDate(job.due_date, lang)}
              {proposal?.status === "pending" && <> → {fmtDate(proposal.new_date, lang)} · waiting for owner</>}
              {proposal && proposal.status !== "pending" && <> · proposal {proposal.status}</>}
            </Row>
            <Row label="Agreed labour" changed={objection && `objection-${objection.text}`}>
              <Money paise={job.labour_paise} />
              {objection && <span className="block text-sm font-normal">Objection: {objection.text}</span>}
            </Row>
            <Row label="Gold held" changed={goldRead && "read"}><Weight mg={job.gold_held_mg} size="sm" /></Row>
            <Row label="Money owed" changed={owedRead && "read"}>
              {job.owed_paise === null ? "Pending settlement" : <Money paise={job.owed_paise} />}
            </Row>
          </dl> : <p className="text-sm text-muted">The job appears here once you have entered the PIN.</p>}
          {captions.length > 0 && <ol aria-label="What just happened" aria-live="polite" className="space-y-2">
            {captions.map(text => <li key={text} className="rounded-xl bg-paper-deep/60 p-3 text-sm motion-safe:animate-rise">{text}</li>)}
          </ol>}
        </Card>
        {callId ? <LivePhoneTranscript callId={callId} showJobLink={false} showFacts={false} />
          : <Card className="p-4 text-sm text-muted">The transcript starts when you answer.</Card>}
      </div>
    </div>
  </div>;
}
