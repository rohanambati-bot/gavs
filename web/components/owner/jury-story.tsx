"use client";

import { Fragment, useEffect, useRef, useState } from "react";
import useSWR from "swr";
import { Button, ButtonLink } from "@/components/ui/button";
import { api, ApiError, errorText, fetcher } from "@/lib/api";
import { useT, type Key } from "@/lib/i18n";
import type { JobDetail, Me } from "@/lib/types";

export type JuryPractice = { shop_id: string; job_id: string; phone_url: string; parchi_url: string; portal_url: string; pin_hint: string };
const local = (url: string) => url.replace(/^https?:\/\/[^/]+/, "");
const TITLES: Key[] = Array.from({ length: 10 }, (_, n) => `jury.story.${n}.title` as Key);
const BODIES: Key[] = Array.from({ length: 10 }, (_, n) => `jury.story.${n}.body` as Key);
const ANCHORS = ["phone", "phone", "draft", "date", "return", "settle", "revise", "verify", "perspectives", "evidence"];

/** Completion follows server state. Exploration and skipping never manufacture an approval. */
export function juryMilestones(job: JobDetail, proof: { keypad: boolean; recalled: boolean; issued: boolean; blocked: boolean; verified: boolean }): boolean[] {
  const state = job.state;
  const objection = Boolean(state.settlement?.dispute || state.settlement_history?.some((p) => p.dispute));
  return [state.confirmed_seq != null, proof.keypad && proof.recalled, proof.issued,
    state.due_proposals.some((p) => p.status === "approved"), state.closed_seq != null,
    objection && proof.blocked, (job.status === "settled" || job.status === "paid") && objection,
    proof.verified, false, false];
}

export function JuryStory({ practice, job, me, verified, actions, restart }: { actions?: Record<string, React.ReactNode>; restart?: () => void; practice: JuryPractice; job: JobDetail; me: Me; verified: boolean }) {
  const { t, lang } = useT();
  const storageKey = `hgh-jury-guide:${practice.job_id}`;
  const [stage, setStage] = useState(0);
  const [guided, setGuided] = useState(false);
  const [finished, setFinished] = useState(false);
  const [exited, setExited] = useState(false);
  const [frameVersion, setFrameVersion] = useState(0);
  const [persona, setPersona] = useState<"worker" | "owner">("worker");
  const [keypad, setKeypad] = useState(false);
  const [recalled, setRecalled] = useState(false);
  const [issued, setIssued] = useState(false);
  const [blocked, setBlocked] = useState(false);
  const [testing, setTesting] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [recover, setRecover] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [speechUnavailable, setSpeechUnavailable] = useState(false);
  const frame = useRef<HTMLIFrameElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const parsed = useRef(false);
  const recallRequested = useRef(false);
  const draftCheck = useRef("");
  const phoneToken = local(practice.phone_url).split("/").pop();
  const { data: thread } = useSWR<{ language: string }>(
    stage === 3 && !recalled ? `/api/sim/whatsapp/${phoneToken}` : null, fetcher);
  const { data: ledgerProof } = useSWR(stage === 9 && !exited ? "/api/ledger/verify" : null, fetcher);

  useEffect(() => {
    try {
      // Restore browser-only navigation state after hydration.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setGuided(new URLSearchParams(window.location.search).get("guided") === "1");
      const saved = JSON.parse(sessionStorage.getItem(storageKey) ?? "null");
      if (Number.isInteger(saved?.stage) && saved.stage >= 0 && saved.stage < 10) {
        // Only navigation is restored. All business milestones are read again from the backend.
        setStage(saved.stage);
        setExited(saved.exited === true);
        setFinished(saved.finished === true);
      }
    } catch { /* A blocked store does not prevent a guided visit. */ }
  }, [storageKey]);
  useEffect(() => {
    try {
      const saved = JSON.parse(sessionStorage.getItem(`${storageKey}:blocked`) ?? "null");
      const disputes = [job.state.settlement, ...(job.state.settlement_history ?? [])].filter(Boolean);
      if (saved?.code === "not_settled" && disputes.some((p) => p?.dispute?.seq === saved.dispute_seq)) {
        // eslint-disable-next-line react-hooks/set-state-in-effect
        setBlocked(true);
      }
    } catch { /* Ignore stale or unavailable local evidence. */ }
  }, [storageKey, job.state.settlement, job.state.settlement_history]);
  useEffect(() => () => { window.speechSynthesis?.cancel(); }, []);

  function navigate(next: number, exit = false, complete = false) {
    window.speechSynthesis?.cancel(); setSpeaking(false);
    setStage(next); setExited(exit); setFinished(complete); setProblem(null);
    if (!exit) window.requestAnimationFrame(() => {
      heading.current?.focus({ preventScroll: true });
      document.getElementById("jury-guided-story")?.scrollIntoView?.({ behavior: window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches ? "instant" : "smooth", block: "start" });
    });
    try { sessionStorage.setItem(storageKey, JSON.stringify({ stage: next, exited: exit, finished: complete })); } catch { /* optional */ }
  }

  const code = job.timeline.findLast((event) => event.actor === "karigar")?.receipt_code ?? job.timeline[0]?.receipt_code;
  const frameUrl = stage === 2 ? "/jobs/new" : stage === 5 || stage === 6 || (stage === 8 && persona === "worker")
    ? local(practice.parchi_url) : stage === 7 && code ? `/check?code=${encodeURIComponent(code)}`
    : stage === 8 ? `/jobs/${job.id}` : local(practice.phone_url);
  const showFrame = [0, 1, 2, 3, 5, 6, 7, 8].includes(stage);
  const selector = stage === 0 ? '[data-jury="chat"]' : stage === 1 ? '[data-jury="calls"]'
    : stage === 2 ? '[data-tour="new-job"]' : stage === 3 ? '[data-jury="phone"]'
    : stage === 5 || stage === 6 ? '[data-jury="worker-settlement"]' : stage === 8 ? '[data-jury="worker-record"], [data-jury="owner-record"]' : "form, h1";

  // Re-resolve targets as routes and server-driven cards arrive. No fixed-delay action clicks.
  useEffect(() => {
    if (exited) return;
    let highlighted: HTMLElement | null = null;
    let previousOutline = "";
    let startedAt = 0;
    let stopped = false;
    let watched: Document | null = null;
    let visibleDialog: Element | null = null;
    let observer: MutationObserver | null = null;
    const restore = () => { if (highlighted) { highlighted.style.outline = previousOutline; highlighted.style.outlineOffset = ""; } highlighted = null; };
    const inspect = () => {
      if (!startedAt) startedAt = Date.now();
      let target: HTMLElement | null = null;
      try {
        const doc = frame.current?.contentDocument;
        if (showFrame && doc) {
          if (watched !== doc && doc.documentElement) {
            observer?.disconnect(); watched = doc;
            observer = new MutationObserver(inspect);
            observer.observe(doc.documentElement, { subtree: true, childList: true, attributes: true, attributeFilter: ["data-jury-parsed"] });
          }
          // A fixed dialog is positioned inside the frame. Bring its frame into
          // view when the worker opens it so the parent page cannot clip the actions.
          const dialog = doc.querySelector('[role="dialog"]');
          if (dialog && dialog !== visibleDialog) {
            frame.current?.scrollIntoView({ block: "center", behavior: "instant" });
          }
          visibleDialog = dialog;
          target = (stage === 1 ? doc.querySelector<HTMLElement>('[data-testid="keypad-lines"]') : null) ?? doc.querySelector<HTMLElement>(selector);
          if (doc.querySelector('[data-jury-parsed="true"]')) parsed.current = true;
          if (doc.querySelector('[data-testid="keypad-lines"] [data-key="job_line"]')) setKeypad(true);
          const path = frame.current?.contentWindow?.location.pathname ?? "";
          const match = path.match(/^\/jobs\/(job_[^/]+)$/);
          if (stage === 2 && parsed.current && match && match[1] !== practice.job_id && draftCheck.current !== match[1]) {
            draftCheck.current = match[1];
            void api<JobDetail>(`/api/jobs/${encodeURIComponent(match[1])}`).then((created) => {
              if (!stopped && created.id === match[1]) setIssued(true);
            }).catch(() => { draftCheck.current = ""; });
          }
          // The server sends lang_hint at entry only for a saved language.
          // Verify that the returning call also reaches the PIN-protected menu.
          const returningGreeting = doc.querySelector('[data-testid="keypad-lines"] [data-key="lang_hint"]');
          const authenticatedMenu = doc.querySelector('[data-testid="keypad-lines"] [data-key="menu"]');
          if (stage === 1 && recallRequested.current && authenticatedMenu && /[\u0C00-\u0C7F]/.test(returningGreeting?.textContent ?? "")) {
            setRecalled(true);
            recallRequested.current = false;
          }
        } else if (!showFrame) target = document.querySelector<HTMLElement>(`[data-jury-anchor="${ANCHORS[stage]}"]`);
      } catch { /* A navigating frame is retried; the direct link remains available. */ }
      if (target !== highlighted) {
        restore();
        if (target) { highlighted = target; previousOutline = target.style.outline; target.style.outline = "3px solid #b68a36"; target.style.outlineOffset = "4px"; }
      }
      setRecover(!target && Date.now() - startedAt >= 8000);
    };
    const timer = window.setInterval(inspect, 500);
    return () => { stopped = true; window.clearInterval(timer); observer?.disconnect(); restore(); };
  }, [stage, exited, showFrame, selector, frameVersion, practice.job_id]);

  const done = juryMilestones(job, { keypad, recalled, issued, blocked, verified });
  const exploring = stage >= 8;
  async function testPaymentBlock() {
    if (!job.state.settlement?.dispute || job.status === "settled" || job.status === "paid") return;
    setTesting(true); setProblem(null);
    try {
      const today = await api<{ today: string }>("/api/today");
      await api(`/api/jobs/${job.id}/payments`, { body: { amount_rupees: "1", date: today.today, method: "cash" } });
      setProblem(t("jury.story.unexpected_payment"));
    } catch (e) {
      if (e instanceof ApiError && e.code === "not_settled") {
        setBlocked(true);
        try { sessionStorage.setItem(`${storageKey}:blocked`, JSON.stringify({ code: e.code, dispute_seq: job.state.settlement?.dispute?.seq })); } catch { /* The live result is still shown. */ }
      }
      else setProblem(errorText(e));
    } finally { setTesting(false); }
  }
  function narrate() {
    if (!("speechSynthesis" in window) || typeof SpeechSynthesisUtterance === "undefined") { setSpeechUnavailable(true); return; }
    window.speechSynthesis.cancel();
    if (speaking) { setSpeaking(false); return; }
    const utterance = new SpeechSynthesisUtterance(`${t(TITLES[stage])}. ${t(BODIES[stage])}`);
    utterance.lang = { en: "en-IN", hi: "hi-IN", kn: "kn-IN", te: "te-IN" }[lang];
    utterance.onend = utterance.onerror = () => setSpeaking(false);
    setSpeaking(true); window.speechSynthesis.speak(utterance);
  }

  const manual = <ol className="divide-y divide-line">{Object.entries(actions ?? {}).filter(([key]) => exited || key !== ANCHORS[stage]).map(([key, node]) => <Fragment key={key}>{node}</Fragment>)}</ol>;
  if (finished) return <div className="space-y-4 rounded-xl border border-gold/40 bg-card p-6">
    <h2 className="font-display text-2xl text-bahi" role="status">{t("jury.story.complete")}</h2>
    <Button onClick={restart ?? (() => navigate(0))}>{t("jury.story.restart")}</Button>
    <ButtonLink variant="ghost" href={`/jobs/${job.id}`}>{t("jury.open_owner")}</ButtonLink>
  </div>;
  if (exited) return <><Button variant="gold" onClick={() => navigate(stage)}>{t("jury.story.resume")}</Button>{manual}</>;
  return <><section id="jury-guided-story" aria-label={t("jury.story.title")} className="scroll-mt-24 space-y-4 rounded-2xl border border-gold/50 bg-card p-4 sm:p-6" data-testid="jury-story">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <p className="text-xs font-bold uppercase tracking-wider text-bahi">{t("jury.story.progress", { n: stage + 1 })}</p>
      <div className="flex gap-2"><Button size="sm" variant="ghost" onClick={restart ?? (() => navigate(0))}>{t("jury.story.restart")}</Button><Button size="sm" variant="ghost" onClick={() => navigate(stage, true)}>{t("jury.story.exit")}</Button></div>
    </div>
    <div role="progressbar" aria-label={t("jury.story.title")} aria-valuemin={1} aria-valuemax={10} aria-valuenow={stage + 1} className="flex gap-1">
      {ANCHORS.map((anchor, n) => <span key={`${anchor}-${n}`} className={`h-1.5 flex-1 rounded-full ${done[n] ? "bg-ok" : n === stage ? "bg-gold" : "bg-line"}`} />)}
    </div>
    <h2 ref={heading} className="font-display text-2xl font-semibold" tabIndex={-1}>{t(TITLES[stage])}</h2>
    <p className="max-w-3xl text-sm leading-relaxed text-ink-soft" aria-live="polite">{t(BODIES[stage])}</p>
    <Button size="sm" variant="ghost" onClick={narrate}>{t(speaking ? "jury.story.stop" : "jury.story.listen")}</Button>
    {speechUnavailable && <p role="status" className="text-sm text-muted">{t("jury.story.speech_unavailable")}</p>}
    {actions?.[ANCHORS[stage]] && <ol className="rounded-xl border-l-4 border-gold bg-paper px-4 pt-4 [&_a[href='#jury-guided-story']]:hidden [&_h2]:hidden [&_li>div>p:first-child]:hidden">
      {actions[ANCHORS[stage]]}
    </ol>}
    {stage === 3 && (recalled || thread?.language === "te") && <p lang="te" className="rounded-lg bg-gold-soft px-3 py-2 font-semibold text-bahi">ఎత్తండి → 1 → {practice.pin_hint}# → ఇంకా రెండు రోజులు కావాలి → అవును సరైనదే</p>}
    {stage === 2 && <p className="rounded-xl border border-gold/40 bg-gold-soft/50 p-3 text-sm font-semibold text-bahi">{t("jury.story.draft_context", { no: job.job_no })}</p>}
    {stage === 1 && <Button size="sm" variant="secondary" disabled={!keypad} onClick={() => { recallRequested.current = true; setFrameVersion((v) => v + 1); }}>{t("jury.story.recall")}</Button>}
    {stage === 8 && <div className="flex flex-wrap gap-2" data-jury-anchor="perspectives">
      <Button size="sm" variant={persona === "worker" ? "primary" : "secondary"} onClick={() => setPersona("worker")}>{t("jury.story.worker")}</Button>
      <Button size="sm" variant={persona === "owner" ? "primary" : "secondary"} onClick={() => setPersona("owner")}>{t("jury.story.owner")}</Button>
    </div>}
    {showFrame && <div className="space-y-2" data-jury-anchor={stage === 2 ? "draft" : "phone"}>
      <iframe key={`${frameUrl}-${frameVersion}-${stage === 5 || stage === 6 ? job.state.settlement?.seq : ""}`} ref={frame} src={frameUrl} title={t(TITLES[stage])} className={`w-full rounded-xl border border-line bg-paper ${[0, 1, 3].includes(stage) ? "h-[680px] sm:h-[780px]" : stage === 5 || stage === 6 ? "h-[min(680px,85dvh)]" : "h-[680px]"}`} />
      <div className="flex flex-wrap gap-2"><Button size="sm" variant="secondary" onClick={() => setFrameVersion((v) => v + 1)}>{t("jury.story.reload")}</Button><ButtonLink size="sm" variant="ghost" href={frameUrl} target="_blank">{t("jury.story.direct")} ↗</ButtonLink></div>
    </div>}
    {recover && <p role="status" className="rounded-xl bg-warn-soft p-3 text-sm text-warn">{t("jury.story.recover")}</p>}
    {stage === 5 && <div className="space-y-2"><Button size="sm" loading={testing} disabled={!job.state.settlement?.dispute || testing || job.status === "settled" || job.status === "paid"} onClick={testPaymentBlock}>{t("jury.story.payment_test")}</Button>{blocked && <p role="status" className="text-sm font-semibold text-bad">{t("jury.story.payment_blocked")}</p>}</div>}
    {stage === 9 && <div className="space-y-3" data-jury-anchor="evidence"><h3 className="font-semibold">{t("jury.story.evidence")}</h3>
      <div className="flex flex-wrap gap-2"><ButtonLink size="sm" variant="secondary" href={`/api/jobs/${job.id}`} target="_blank">GET /api/jobs/{job.id} ↗</ButtonLink><ButtonLink size="sm" variant="secondary" href="/api/ledger/verify" target="_blank">GET /api/ledger/verify ↗</ButtonLink><ButtonLink size="sm" variant="secondary" href="/why" target="_blank">{t("jury.ai")} ↗</ButtonLink></div>
      <pre className="max-h-80 overflow-auto whitespace-pre-wrap rounded-xl bg-paper p-3 text-xs">{JSON.stringify({ integrations: me.integrations, job_id: job.id, status: job.status, confirmed_seq: job.state.confirmed_seq, due_proposals: job.state.due_proposals, settlement: job.state.settlement, settlement_history: job.state.settlement_history, ledger: ledgerProof ?? null }, null, 2)}</pre>
    </div>}
    {problem && <p role="alert" className="text-sm text-bad">{problem}</p>}
    <p className={`text-sm ${done[stage] ? "font-semibold text-ok" : "text-muted"}`} role="status">{t(done[stage] ? "jury.story.observed" : exploring ? "jury.story.explore" : "jury.story.wait")}</p>
    <div className="flex flex-wrap gap-2 border-t border-line pt-4">
      <Button size="sm" variant="secondary" disabled={stage === 0} onClick={() => navigate(stage - 1)}>{t("jury.story.back")}</Button>
      <Button size="sm" disabled={!done[stage] && !exploring} onClick={() => stage === 9 ? navigate(stage, true, true) : navigate(stage + 1)}>{t(stage === 9 ? "jury.story.finish" : "jury.story.next")}</Button>
      {stage < 9 && <Button size="sm" variant="ghost" onClick={() => navigate(stage + 1)}>{t("jury.story.skip")}</Button>}
    </div>
  </section>{!guided && manual}</>;
}
