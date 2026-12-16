"use client";

import { ChevronDown, PhoneCall } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import useSWR from "swr";
import { fetcher } from "@/lib/api";
import type { Lang } from "@/lib/format";

type LiveCall = { status: string; lang: Lang;
  transcript: { role: "agent" | "karigar"; text: string; english?: string | null }[] };

type Line = { status: "idle" | "ringing" | "connected" | "ended" | "failed"; call_id?: string | null; pin?: string;
  job_id?: string | null; phase?: "language" | "pin" | null; call_language?: "en" | "hi" | "te" | "kn" | null };
const LANGUAGE = { en: "English", hi: "Hindi", te: "Telugu", kn: "Kannada" } as const;
const STATUS = { idle: "Line ready", ringing: "Calling you now…", connected: "On the call", ended: "Call ended",
  failed: "The carrier did not confirm the call" } as const;

/** The practice call, shown on the job it talks about: one slim bar, the transcript in a drawer. */
export function useLiveCall(jobId: string, enabled: boolean) {
  const { data: line } = useSWR<Line>(enabled ? "/api/demo/phone-line" : null, fetcher, {
    refreshInterval: (latest) => latest?.status === "ringing" || latest?.status === "connected" ? 3000 : 0,
  });
  const callId = line?.job_id === jobId ? line.call_id ?? null : null;
  const { data: call } = useSWR<LiveCall>(callId ? `/api/calls/${callId}` : null, fetcher, {
    refreshInterval: (value) => value?.status === "in_progress" ? 2000 : 0,
  });
  return { line: line?.job_id === jobId ? line : undefined, callId, call };
}

export function JobCallBar({ line, call }: { line: Line; call?: LiveCall }) {
  const [open, setOpen] = useState(false);
  const log = useRef<HTMLOListElement>(null);
  const transcript = call?.transcript ?? [];
  const last = transcript.at(-1);
  useEffect(() => { log.current?.lastElementChild?.scrollIntoView({ block: "nearest" }); }, [transcript.length, open]);
  if (line.status === "idle" && !call) return null;
  const ended = call ? call.status !== "in_progress" : line.status === "ended";
  return <section aria-label="Live call" data-tour="call-bar" className="no-print rounded-xl border border-gold/40 bg-paper">
    <div className="flex flex-wrap items-center gap-3 px-4 py-2">
      <PhoneCall className={`size-4 text-gold ${ended ? "" : "motion-safe:animate-pulse"}`} aria-hidden />
      <p role="status" aria-live="polite" className="font-semibold">{ended ? "Call ended" : STATUS[line.status]}</p>
      {!ended && line.phase === "language" && !call &&
        <p className="text-sm font-semibold">Press 1 English · 2 Hindi · 3 Telugu · 4 Kannada</p>}
      {line.call_language && <p className="text-sm">Language: <strong>{LANGUAGE[line.call_language]}</strong></p>}
      {line.pin && !call && <p className="text-sm">PIN <strong className="font-mono tracking-widest">{line.pin}</strong></p>}
      {last && <p className="min-w-0 flex-1 truncate text-sm text-ink-soft">
        <span className="font-semibold">{last.role === "agent" ? "AI" : "Caller"}:</span> {last.english || last.text}
      </p>}
      {transcript.length > 0 && <button type="button" aria-expanded={open} aria-controls="call-drawer"
        onClick={() => setOpen(!open)}
        className="ml-auto inline-flex min-h-11 items-center gap-1 rounded-lg px-3 text-sm font-semibold text-bahi hover:bg-bahi-soft focus-visible:outline-2">
        Transcript ({transcript.length}) <ChevronDown className={`size-4 transition-transform ${open ? "rotate-180" : ""}`} aria-hidden />
      </button>}
    </div>
    {open && <ol id="call-drawer" ref={log} role="log" aria-label="Call transcript"
      className="max-h-72 space-y-2 overflow-auto border-t border-line px-4 py-3 text-sm">
      {transcript.map((entry, index) => <li key={index}>
        <span className="font-semibold">{entry.role === "agent" ? "AI" : "Caller"}: </span>
        <span lang={call?.lang}>{entry.text}</span>
        {call?.lang !== "en" && entry.english && <span lang="en" className="block text-muted">{entry.english}</span>}
      </li>)}
    </ol>}
  </section>;
}
