"use client";

import Link from "next/link";
import useSWR from "swr";
import { DateChangeCard } from "@/components/owner/date-change";
import { Card, Money, Weight } from "@/components/ui/primitives";
import { fetcher } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { useJob } from "@/lib/hooks";
import { useT } from "@/lib/i18n";
import type { Lang } from "@/lib/format";

export type LiveCall = {
  status: string;
  summary: string | null;
  lang: Lang;
  job_id?: string;
  transcript: { role: "agent" | "karigar"; text: string; english?: string | null }[];
  live_feed?: { kind: "question" | "understood" | "action"; tool?: string; text: string }[];
};

const FEED = { question: "Question asked", understood: "Answer understood", action: "Action taken" };

export function LivePhoneTranscript({ callId, showJobLink = true, showFacts = true }: {
  callId: string; showJobLink?: boolean; showFacts?: boolean;
}) {
  const { lang } = useT();
  const { data: call } = useSWR<LiveCall>(`/api/calls/${callId}`, fetcher, {
    refreshInterval: (value) => value?.status === "in_progress" ? 4000 : 0,
  });
  const { data: job } = useJob(call?.job_id);
  if (!call?.live_feed) return null;
  const proposed = job?.state.due_proposals.findLast((proposal) => proposal.call_id === callId);
  const actions = call.live_feed.filter((entry) => entry.kind === "action");
  const note = actions.findLast(entry => entry.tool === "log_note");
  const objection = actions.findLast(entry => entry.tool === "report_problem");
  const ended = call.status !== "in_progress";
  const changes = [proposed ? "Deadline proposal" : null, note ? "Job note" : null, objection ? "Labour objection" : null]
    .filter(Boolean).join(" · ");

  return <Card className="space-y-4 p-4" aria-label="Live call panel">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <h2 className="font-display text-lg font-semibold">{ended ? "Call summary" : "Live call transcript"}</h2>
      {job && showJobLink && <Link href={`/jobs/${job.id}`} className="text-sm font-semibold text-bahi underline">
        Open job #{job.job_no}
      </Link>}
    </div>
    {job && showFacts && <dl className="grid grid-cols-2 gap-2 text-sm sm:grid-cols-3">
      <div><dt>Gold held</dt><dd><Weight mg={job.gold_held_mg} size="sm" /></dd></div>
      <div><dt>Agreed labour</dt><dd><Money paise={job.labour_paise} /></dd></div>
      <div><dt>Money owed</dt><dd>{job.owed_paise === null ? "Pending settlement" : <Money paise={job.owed_paise} />}</dd></div>
    </dl>}
    {job && proposed && <section key={proposed.seq}
      className="space-y-2 rounded-xl border border-gold/60 bg-gold-soft/70 p-3 motion-safe:animate-rise">
      <p className="text-sm font-semibold">Changed during your call</p>
      <p className="text-sm">Agreed deadline {fmtDate(job.due_date, lang)}</p>
      {proposed.status === "pending" ? <DateChangeCard jobId={job.id} jobNo={job.job_no} karigar={job.karigar.name}
        proposal={proposed} approveLabel="Approve as owner" /> :
        <p role="status" className="text-sm">Proposal {proposed.status}</p>}
    </section>}
    {note && <p key={note.text} className="rounded-xl bg-gold-soft/70 p-3 text-sm motion-safe:animate-rise">
      <strong className="block">Changed during your call</strong>{note.text}
    </p>}
    {objection && <p key={objection.text} className="rounded-xl bg-gold-soft/70 p-3 text-sm motion-safe:animate-rise">
      <strong className="block">Changed during your call</strong>{objection.text}
    </p>}
    {ended && <p className="text-sm">{changes || "No job updates were recorded."}</p>}
    <div className="grid gap-3 lg:grid-cols-2">
      <div role="log" aria-label="Call transcript" className="max-h-80 space-y-2 overflow-auto rounded-xl bg-paper-deep/50 p-3 text-sm">
        {call.transcript.map((entry, index) => <div key={index}>
          <p className="font-semibold">{entry.role === "agent" ? "AI" : "Caller"}</p>
          <p lang={call.lang}>{entry.text}</p>
          {call.lang !== "en" && <p lang="en" className="text-muted">{entry.english || "English caption unavailable."}</p>}
        </div>)}
      </div>
      <div role="log" aria-label="Call activity" className="max-h-80 space-y-2 overflow-auto rounded-xl bg-paper-deep/50 p-3 text-sm">
        <ol className="space-y-2">{call.live_feed.map((event, index) => <li key={index}>
          <strong>{FEED[event.kind]}</strong>
          <p>{event.text}</p>
        </li>)}</ol>
      </div>
    </div>
  </Card>;
}
