"use client";

import { ArrowDown, ArrowRight, Check, ChevronLeft, Pause, RotateCcw, Sparkles, X } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import useSWR, { useSWRConfig } from "swr";
import { api, errorText, fetcher } from "@/lib/api";
import { useMe } from "@/lib/hooks";
import { flush, useOutbox } from "@/lib/offline";
import { useT } from "@/lib/i18n";
import { startPracticeTour, updatePracticeTour, type Practice, type PracticeTour } from "@/lib/practice-tour";
import type { JobDetail } from "@/lib/types";
import { TOUR_COPY } from "./copy";
import { placeTooltip, useSpotlight } from "./spotlight";
import { describeStep, RETRY_ISSUES, TOUR_STEPS, type TourLine } from "./steps";
import { ensureReady } from "@/lib/server-readiness";
import { ServerWaking } from "@/components/public/server-waking";

const MAX_STAGE = TOUR_STEPS;
const selectors: Record<string, string> = {
  "practice-draft": '[data-tour="issue-practice"], [data-tour="practice-draft"]',
  "practice-return": '[data-tour="return-preview"], [data-tour="practice-return"]',
  keypad: '[data-tour="keypad-digits"], [data-jury="dial-keypad"], [data-jury="open-keypad"]',
  "worker-settlement": '[data-jury="worker-settlement"]',
  "phone-chat": '[data-jury="chat"]',
  "owner-record": '[data-jury="owner-record"]',
  "phone-line": '[data-tour="phone-line"]',
  // The newest change from the call glows on the job page; before any change, the call bar itself.
  "call-live": '[data-tour="call-approve"], [data-glow="true"], [data-tour="call-bar"]',
  "call-approve": '[data-tour="call-approve"]',
};
type CallFeed = { status: string; live_feed?: { kind: string; tool?: string }[] };
const RING_LIMIT_MS = 45_000;
const keypadTab = '[data-jury="calls"]';

export function ImmersiveTour({ tour }: { tour: PracticeTour }) {
  const { lang, t } = useT();
  const words = TOUR_COPY[lang] ?? TOUR_COPY.en;
  const router = useRouter();
  const pathname = usePathname();
  const { data: me } = useMe();
  const { mutate } = useSWRConfig();
  const [restartBusy, setRestartBusy] = useState(false);
  const [checkingRestart, setCheckingRestart] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  const [slowHandoff, setSlowHandoff] = useState<number>();
  const [freshBusy, setFreshBusy] = useState(false);
  // Changes saved on this phone during a dropped connection are sent first; no step is judged before they arrive.
  const queued = useOutbox();
  const syncing = queued.length > 0;
  const heading = useRef<HTMLHeadingElement>(null);
  const lastRoute = useRef("");
  const isDemo = me?.demo === true && me.shop_id === tour.practice.shop_id;
  const active = isDemo && tour.mode === "active" && !tour.finished;
  const isWorkerScreen = pathname.startsWith("/phone/") || pathname.startsWith("/p/");
  const { data: job, error: jobError, mutate: refreshJob } = useSWR<JobDetail>(
    active && tour.job ? `/api/jobs/${tour.job}` : null,
    path => api<JobDetail>(path, { signal: AbortSignal.timeout(6000) }),
    { refreshInterval: isWorkerScreen || tour.stage === 4 ? 1700 : 3500, errorRetryInterval: 2000 });
  const calling = active && tour.stage === 3;
  const { data: line, mutate: refreshLine } = useSWR<TourLine>(calling ? "/api/demo/phone-line" : null, fetcher, {
    refreshInterval: latest => tour.dialedAt && latest?.status !== "ended" && latest?.status !== "failed" ? 2000 : 0,
  });
  const callId = calling && tour.dialedAt ? line?.call_id ?? null : null;
  const { data: callFeed } = useSWR<CallFeed>(callId ? `/api/calls/${callId}` : null, fetcher,
    { refreshInterval: value => value?.status === "in_progress" || !value ? 2000 : 0 });
  const { data: callJob, mutate: refreshCallJob } = useSWR<JobDetail>(
    callId && line?.job_id ? `/api/jobs/${line.job_id}` : null, fetcher, { refreshInterval: 2000 });
  const described = describeStep(tour, job, pathname, line, callJob);
  const step = syncing ? { ...described, ready: false } : described;
  const pathMatches = pathname === step.path.split("?")[0];
  const missingJob = tour.stage > 1 && tour.stage !== 3 && !job; // the call step works on the call's own job
  const openingWorker = tour.stage === 4 && step.anchor === "worker-settlement";
  const selector = step.anchor === "keypad"
    ? `${selectors.keypad}, ${keypadTab}:not([aria-selected="true"])`
    : selectors[step.anchor] ?? `[data-tour="${step.anchor}"]`;
  const pendingSelector = tour.stage === 2 && job ? `[data-tour-reply="${CSS.escape(`c:${job.id}:${job.state.version_seq}`)}"], ${selector}` : selector;
  const area = useSpotlight(active && pathMatches && !missingJob && tour.stage < MAX_STAGE ? pendingSelector : null, pathname);
  const waitingForWorker = tour.stage === 4 && !step.ready && (!openingWorker || !pathMatches || !area);
  const handoffStartedAt = waitingForWorker ? tour.settlementStartedAt : undefined;
  const showHandoffRecovery = handoffStartedAt !== undefined && slowHandoff === handoffStartedAt;

  async function freshDeduction() {
    if (freshBusy) return;
    setFreshBusy(true);
    setFailure(null);
    try {
      const fresh = await api<{ job_id: string }>("/api/demo/jury/fresh-deduction", { body: {} });
      updatePracticeTour(current => current.stage !== 4 ? current : {
        ...current, job: fresh.job_id, freshJob: fresh.job_id, sawWorkerPending: false, settlementStartedAt: Date.now(),
      });
      lastRoute.current = "";
    } catch (e) {
      setFailure(errorText(e));
    } finally {
      setFreshBusy(false);
    }
  }

  function move(next: number, record: boolean) {
    updatePracticeTour(current => current.stage !== tour.stage || current.mode !== "active" ? current : {
      ...current,
      stage: next,
      completed: record ? Array.from(new Set([...current.completed, current.stage])) : current.completed,
    });
  }

  useEffect(() => {
    if (!active || missingJob) return;
    const target = `${tour.stage}:${step.path}`;
    if (lastRoute.current === target) return;
    lastRoute.current = target;
    if (!pathMatches) router.push(step.path);
  }, [active, missingJob, step.path, tour.stage, pathMatches, router]);

  useEffect(() => {
    if (!active || missingJob || pathMatches) return;
    const controller = new AbortController();
    const destination = step.path.split("?")[0];
    const retry = window.setTimeout(() => {
      if (window.location.pathname === destination) return;
      if (!openingWorker) {
        window.location.assign(step.path);
        return;
      }
      // Probe a fresh document before replacing the current one. A pending
      // top-level navigation can prevent the judge from using the recovery control.
      const url = `${step.path}?guided=1`;
      void fetch(url, { redirect: "error", signal: AbortSignal.any([controller.signal, AbortSignal.timeout(3000)]) })
        .then(async response => {
          if (!response.ok) return;
          await response.text();
          if (!controller.signal.aborted && window.location.pathname !== destination) {
            window.location.assign(url);
          }
        })
        .catch(() => { /* The 10-second recovery control remains available. */ });
    }, openingWorker ? 3_000 : 5_000);
    return () => {
      window.clearTimeout(retry);
      controller.abort();
    };
  }, [active, missingJob, openingWorker, pathMatches, step.path]);

  useEffect(() => {
    if (!active || handoffStartedAt === undefined) return;
    const timer = window.setTimeout(
      () => setSlowHandoff(handoffStartedAt), Math.max(0, 10_000 - (Date.now() - handoffStartedAt)),
    );
    return () => window.clearTimeout(timer);
  }, [active, handoffStartedAt]);

  useEffect(() => {
    // No answer within 45 s of "Call me": explain, and offer to try again or skip.
    if (!calling || !tour.dialedAt || tour.callIssue || line?.status === "connected" || line?.status === "ended") return;
    const timer = window.setTimeout(() => updatePracticeTour(current => current.stage === 3 && !current.callIssue
      ? { ...current, callIssue: "not_answered" } : current), Math.max(0, tour.dialedAt + RING_LIMIT_MS - Date.now()));
    return () => window.clearTimeout(timer);
  }, [calling, tour.dialedAt, tour.callIssue, line?.status]);

  useEffect(() => {
    // Seeing the karigar's decision pending means a later "settled" was the judge approving it.
    if (active && tour.stage === 4 && described.anchor === "worker-settlement" && !tour.sawWorkerPending) {
      updatePracticeTour(current => current.stage === 4 ? { ...current, sawWorkerPending: true } : current);
    }
  }, [active, tour.stage, described.anchor, tour.sawWorkerPending]);

  const settlePhase = "phase" in described ? described.phase : undefined;
  useEffect(() => {
    // The judge approved instead of rejecting: open a fresh deduction to reject, once, automatically.
    if (!active || settlePhase !== "approvedInstead") return;
    const timer = window.setTimeout(() => void freshDeduction(), 1200); // long enough to read why
    return () => window.clearTimeout(timer);
  // eslint-disable-next-line react-hooks/exhaustive-deps -- freshDeduction guards itself
  }, [active, settlePhase]);

  useEffect(() => {
    // A dropped connection never fires "offline"; keep sending the saved changes while the tour waits on them.
    if (!active || !syncing) return;
    const timer = window.setInterval(() => void flush().then(r => {
      if (r.sent || r.failed.length) void mutate(k => typeof k === "string" && k.startsWith("/api/"));
    }), 4000);
    return () => window.clearInterval(timer);
  }, [active, syncing, mutate]);

  useEffect(() => { if (callFeed) void refreshCallJob(); }, [callFeed?.live_feed?.length, callFeed?.status, callFeed, refreshCallJob]);

  useEffect(() => {
    if (!active || !step.auto || !step.ready) return;
    updatePracticeTour(current => current.stage !== tour.stage || current.mode !== "active" ? current : {
      ...current, stage: current.stage + 1,
      completed: Array.from(new Set([...current.completed, current.stage])),
    });
  }, [active, step.auto, step.ready, tour.stage]);

  useEffect(() => {
    if (!active || tour.stage === MAX_STAGE) return;
    heading.current?.focus({ preventScroll: true });
    const close = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !document.querySelector('[role="dialog"][aria-modal="true"]')) {
        updatePracticeTour(tour => ({ ...tour, mode: "paused" }));
      }
    };
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [active, tour.stage]);

  async function restart() {
    if (restartBusy || !isDemo) return;
    setRestartBusy(true);
    setFailure(null);
    try {
      setCheckingRestart(true);
      await ensureReady();
      setCheckingRestart(false);
      const practice = await api<Practice>("/api/demo/jury/enter", { body: { language: lang } });
      try { sessionStorage.setItem("hgh-jury-session", JSON.stringify(practice)); } catch { /* The tour store handles this fallback. */ }
      await mutate(key => typeof key === "string" && key.startsWith("/api/"), undefined, { revalidate: false });
      startPracticeTour(practice);
      await mutate("/api/auth/me");
      router.push("/");
    } catch (e) {
      setFailure(errorText(e));
    } finally {
      setRestartBusy(false);
      setCheckingRestart(false);
    }
  }

  function returnToStep() {
    if (jobError) void refreshJob();
    else if (!pathMatches) window.location.assign(step.path);
    else {
      const el = document.querySelector(pendingSelector);
      el?.scrollIntoView({ block: "center", behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth" });
    }
  }

  if (!isDemo) return null;
  if (!active) return createPortal(
    <button type="button" className="tour-reopen" onClick={() => {
      lastRoute.current = "";
      updatePracticeTour(tour => ({ ...tour, mode: "active", finished: false }));
    }}><Sparkles size={15} aria-hidden /> {words.resume}</button>,
    document.body,
  );

  if (tour.stage === MAX_STAGE) {
    const full = Array.from({ length: MAX_STAGE }, (_, n) => n).every(n => tour.completed.includes(n));
    return createPortal(<div className="tour-finish-layer">
      <section className="tour-finish" aria-labelledby="tour-finish-title" data-testid="tour-finish" data-full={full}>
        <p className="tour-stamp" data-full={full || undefined}>{full ? <Check aria-hidden /> : <Sparkles aria-hidden />}</p>
        <p className="tour-kicker">{words.label} · {tour.completed.length} / {MAX_STAGE}</p>
        <h2 id="tour-finish-title" className="font-display text-3xl font-semibold">{full ? words.complete : words.partial}</h2>
        <p className="mt-2 text-sm text-muted">{words.impact}</p>
        <ul className="tour-achievements">
          {tour.completed.slice().sort((a,b) => a-b).map((n, i) => <li key={n} style={{ animationDelay: `${Math.min(i, 6) * 45}ms` }}><Check size={14} aria-hidden />{n === 4 ? words.blocked : (words.steps[n] ?? TOUR_COPY.en.steps[n])[0]}</li>)}
        </ul>
        {checkingRestart && <ServerWaking />}
        {failure && <p role="alert" className="text-sm text-bad">{failure}</p>}
        <div className="tour-actions">
          <button className="tour-primary" onClick={() => updatePracticeTour(tour => ({ ...tour, finished: true }))}>{words.continue}</button>
          <button disabled={restartBusy} onClick={() => void restart()}>{words.restart}</button>
          <a href="/why#evidence-title">{words.evidence}</a>
        </div>
      </section>
    </div>, document.body);
  }

  const [title, benefit, instructions] = words.steps[tour.stage] ?? TOUR_COPY.en.steps[tour.stage];
  const blocked = tour.stage === 4 && step.ready;
  const phase = "phase" in step ? step.phase : undefined;
  const issue = "issue" in step && typeof step.issue === "string" ? step.issue : undefined;
  const lastAction = callFeed?.live_feed?.findLast(e => e.kind === "action")?.tool;
  const callPrompt = phase === "fallback" ? words.call.issues[issue ?? ""] ?? words.call.issues.line_off
    : phase === "ringing" ? words.call.ringing
    : phase === "live" ? lastAction === "propose_due_date" ? words.call.time : lastAction === "log_note" ? words.call.onTrack
      : lastAction === "report_problem" ? words.call.objection : words.call.listen
    : phase === "approve" ? words.call.approve : phase === "approved" ? words.call.approved
    : phase === "nothing" ? words.call.nothing : undefined;
  const showPin = (phase === "ringing" || phase === "live") && line?.pin && !callFeed?.live_feed?.length;
  const settleWords = phase === "approvedInstead" ? words.settle.approvedInstead
    : phase === "alreadySettled" ? words.settle.alreadySettled : phase === "latestReceipt" ? words.settle.latestReceipt : undefined;
  const prompt = syncing ? words.settle.syncing : blocked ? words.blockedBody
    : freshBusy ? words.settle.preparing : settleWords ?? (!pathMatches || missingJob ? words.loading : callPrompt ?? instructions);
  const retry = phase === "fallback" && issue && RETRY_ISSUES.has(issue);
  return createPortal(<div className="tour-layer" data-testid="product-tour" data-stage={tour.stage + 1} data-path-ready={pathMatches}>
    {area && <div className="tour-spotlight" aria-hidden style={{ left: area.x, top: area.y, width: area.width, height: area.height }} />}
    <section className="tour-popover" key={tour.stage} style={placeTooltip(area)} aria-labelledby="tour-title">
      <div className="tour-top">
        <p className="tour-kicker">{words.label} · {tour.stage + 1} / {MAX_STAGE}</p>
        <button type="button" title={words.restart} aria-label={words.restart} disabled={restartBusy} onClick={() => void restart()}><RotateCcw size={15} aria-hidden /></button>
        <button type="button" aria-label={words.pause} onClick={() => updatePracticeTour(tour => ({ ...tour, mode: "paused" }))}><Pause size={15} aria-hidden /></button>
        <button type="button" aria-label={words.exit} onClick={() => updatePracticeTour(tour => ({ ...tour, mode: "exited" }))}><X size={17} aria-hidden /></button>
      </div>
      <div className="tour-progress" role="progressbar" aria-label={words.label} aria-valuenow={tour.stage + 1} aria-valuemin={1} aria-valuemax={MAX_STAGE}>
        {words.steps.slice(0, MAX_STAGE).map((_, n) => <span key={n} data-observed={tour.completed.includes(n) || undefined} data-current={tour.stage === n || undefined} />)}
      </div>
      <h2 ref={heading} id="tour-title" tabIndex={-1} className={blocked ? "text-bad" : ""}>{blocked ? words.blocked : title}</h2>
      <p className="tour-benefit">{benefit}</p>
      {tour.stage === 2 && <p className="tour-simulated">{words.simulated}</p>}
      <p className="tour-instruction" aria-live="polite" data-call-phase={phase}>{area && phase !== "fallback" && <ArrowDown size={14} aria-hidden />}{prompt}</p>
      {showPin && <p className="tour-instruction" data-testid="tour-call-pin">{words.call.pin}
        <strong className="block font-mono text-3xl tracking-[0.3em]">{line.pin}</strong></p>}
      {checkingRestart && <ServerWaking />}
      {(jobError || failure) && <p role="status" className="text-xs text-bad">{failure ?? errorText(jobError)}</p>}
      <div className="tour-actions">
        <button type="button" disabled={tour.stage === 0} onClick={() => move(tour.stage - 1, false)}><ChevronLeft size={14} aria-hidden /> {words.back}</button>
        <button type="button" className="tour-primary" disabled={!step.ready || !pathMatches || (tour.stage === 0 && !area)}
          onClick={() => move(tour.stage + 1, true)}>{words.next} <ArrowRight size={14} aria-hidden /></button>
        {retry && <button type="button" onClick={() => {
          updatePracticeTour(current => ({ ...current, callIssue: undefined, dialedAt: undefined }));
          void refreshLine();
        }}>{words.call.tryAgain}</button>}
        <button type="button" onClick={() => move(tour.stage + 1, false)}>{phase === "fallback" ? words.call.skipStep : words.skip}</button>
        {phase === "alreadySettled" && !freshBusy && <>
          <button type="button" className="tour-primary" onClick={() => void freshDeduction()}>{words.settle.fresh}</button>
          <button type="button" onClick={() => move(tour.stage + 1, false)}>{words.settle.continueOn}</button>
        </>}
        {showHandoffRecovery && (
          <button type="button" onClick={() => {
            // Always moves forward: open the karigar's view, or go on to the next step.
            if (openingWorker) window.location.assign(step.path);
            else move(tour.stage + 1, false);
          }}>{words.slowHandoff}</button>
        )}
        {!showHandoffRecovery && (jobError || !area || !pathMatches) && (
          <button type="button" onClick={returnToStep}>{jobError ? t("common.retry") : pathMatches ? words.locate : words.resumeHere}</button>
        )}
      </div>
    </section>
  </div>, document.body);
}
