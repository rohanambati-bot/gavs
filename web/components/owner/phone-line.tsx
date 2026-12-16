"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import useSWR from "swr";
import { ServerWaking } from "@/components/public/server-waking";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/primitives";
import { ApiError, api, fetcher } from "@/lib/api";
import { displayIndianMobile, normalizeIndianMobile } from "@/lib/indian-mobile";
import { ensureReady } from "@/lib/server-readiness";
import { updatePracticeTour, usePracticeTour } from "@/lib/practice-tour";

type CallStatus = "idle" | "ringing" | "connected" | "ended" | "failed";
type Line = { pin?: string; reason: string | null; simulator: string; status: CallStatus; call_id?: string | null;
  job_id?: string | null; calls_left?: number };

const PATH = "/api/demo/phone-line";
const REASONS: Record<string, string> = {
  line_off: "Live calls are paused; try it in the browser.",
  low_balance: "Live calls are paused because the carrier balance is below the safety limit.",
  balance_unavailable: "Live calls are paused because the carrier balance could not be checked.",
  daily_cap: "The demo has reached its daily live call limit.",
  number_cap: "This number has already been called today.",
  test_number: "Live calls are in a short test, try the browser version",
  rate_limited: "Too many requests. You can try the browser simulation now.",
};
const STATUS: Record<CallStatus, string> = {
  idle: "Line ready",
  ringing: "Calling you now…",
  connected: "Call connected",
  ended: "Call ended",
  failed: "The carrier did not confirm the call. Try it in the browser.",
};

function active(status?: CallStatus) {
  return status === "ringing" || status === "connected";
}

export function PhoneLine({ live, shopId }: { live: boolean; shopId: string }) {
  const [ready, setReady] = useState(!live);
  const [readyError, setReadyError] = useState(false);
  const [phone, setPhone] = useState("");
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [blocked, setBlocked] = useState<string | null>(null);
  const router = useRouter();
  const tour = usePracticeTour();
  const touring = tour?.mode === "active" && tour.stage === 3;
  // The guided tour follows this call: it learns when "Call me" was accepted, or why the line cannot be used.
  const tell = (change: { dialedAt?: number; callIssue?: string }) =>
    updatePracticeTour(current => current.stage === 3 && current.mode === "active" ? { ...current, ...change } : current);
  const attempt = useRef<string | null>(null);
  const submitting = useRef(false);
  const { data: line, error, mutate } = useSWR<Line>(ready ? [PATH, shopId] as const : null, ([path]) => fetcher<Line>(path), {
    refreshInterval: (latest) => active(latest?.status) ? 4000 : 0,
  });

  useEffect(() => {
    if (!live) return;
    let mounted = true;
    void ensureReady(true).then(() => { if (mounted) setReady(true); },
      () => { if (mounted) setReadyError(true); });
    return () => { mounted = false; };
  }, [live]);

  const number = normalizeIndianMobile(phone);
  const callActive = active(line?.status);
  const reason = blocked || line?.reason;
  const formVisible = live && ready && line?.pin && !reason && !error && line.status !== "failed";

  async function dial(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!formVisible || !number || !consent || submitting.current || callActive) return;
    submitting.current = true;
    setBusy(true);
    setProblem(null);
    attempt.current ??= crypto.randomUUID();
    try {
      const result = await api<{ status: CallStatus }>(PATH, {
        body: { phone: number, consent, attempt: attempt.current },
      });
      await mutate(previous => previous && { ...previous, status: result.status }, { revalidate: false });
      tell(result.status === "failed" ? { callIssue: "failed" } : { dialedAt: Date.now(), callIssue: undefined });
      // The call is watched on the job it talks about: its fields change in place while he speaks.
      if (result.status !== "failed" && line?.job_id) router.push(`/jobs/${line.job_id}`);
      void mutate();
    } catch (failure) {
      const code = failure instanceof ApiError ? failure.code : "";
      if (Object.hasOwn(REASONS, code)) {
        setBlocked(code);
        tell({ callIssue: code });
      }
      else setProblem("The call could not be confirmed. Retry to check the same request.");
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  return <Card className="space-y-3 p-4 sm:p-5" aria-label="Let our AI call you" data-tour="phone-line">
    <h2 className="text-xl font-semibold">Let our AI call you</h2>
    {typeof line?.calls_left === "number" && live &&
      <p className="text-sm text-muted">Live calls left today: <strong>{line.calls_left}</strong></p>}
    {live && !ready && !readyError && <p role="status" className="text-sm text-muted">Checking the line…</p>}
    {live && <ServerWaking />}
    {(readyError || error) && <p role="status" className="text-sm">The line could not be checked. Try it in the browser.</p>}
    {reason && <p role="status" className="text-sm text-ink-soft">{REASONS[reason] || REASONS.line_off}
      {(reason === "balance_unavailable" || reason === "low_balance") && <> <code>{reason}</code></>}
    </p>}
    {line && (line.status !== "idle" || formVisible) &&
      <p role="status" className="text-sm font-semibold text-ink-soft">{STATUS[line.status]}</p>}
    {formVisible && <form onSubmit={dial} className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block space-y-1 text-sm font-semibold">
          Your mobile number
          <input type="tel" autoComplete="tel" placeholder="98765 43210" required maxLength={40}
            value={phone} disabled={busy || callActive} onChange={(event) => {
              setPhone(event.target.value);
              setConsent(false);
              attempt.current = null;
            }} className="block w-full rounded-xl border border-line-strong bg-paper px-3 py-2" />
        </label>
      </div>
      {number && <p className="text-sm">We&apos;ll call {displayIndianMobile(number)}</p>}
      <p className="text-sm">Your practice PIN is <strong className="font-mono text-lg tracking-widest">{line.pin}</strong>. Enter it when the call asks for it.</p>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={consent} required disabled={busy || callActive}
          onChange={(event) => setConsent(event.target.checked)} />
        I own this number and agree to one demo call.
      </label>
      <Button type="submit" disabled={!number || !consent || callActive || busy}>{busy ? "Requesting call…" : "Call me"}</Button>
    </form>}
    {problem && <p role="alert" className="text-sm text-bad">{problem}</p>}
    {line?.simulator && !touring && <Link href={line.simulator}
      className="inline-flex min-h-11 items-center text-sm text-bahi underline">
      {formVisible ? "Can't take a call right now? Try it in the browser" : "Try it in the browser"}
    </Link>}
    {line?.call_id && line.job_id && <Link href={`/jobs/${line.job_id}`}
      className="inline-flex min-h-11 items-center rounded-xl px-1 text-sm font-semibold text-bahi underline">
      Open the job the call is about
    </Link>}
  </Card>;
}
