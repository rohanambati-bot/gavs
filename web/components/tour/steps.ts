import type { JobDetail } from "@/lib/types";
import { localPracticePath, type PracticeTour } from "@/lib/practice-tour";

export const TOUR_STEPS = 6;

/** The demo phone line as the tour sees it (GET /api/demo/phone-line). */
export type TourLine = {
  status: "idle" | "ringing" | "connected" | "ended" | "failed"; reason: string | null; pin?: string;
  call_id?: string | null; job_id?: string | null; phase?: "language" | "pin" | null; calls_left?: number;
};
/** Stage 3: the real AI call. dial -> ringing -> live -> approve; fallback when the live line cannot be used. */
export type CallPhase = "dial" | "ringing" | "live" | "approve" | "approved" | "nothing" | "fallback";
// A retry can work after these; the others last the day (cap, balance) or need the owner (line off, test mode).
/** Steps 5–6 when the judge did not reject: approved instead, already settled, or no objection receipt. */
export type SettlePhase = "approvedInstead" | "alreadySettled" | "latestReceipt";
export const RETRY_ISSUES = new Set(["failed", "not_answered", "rate_limited", "balance_unavailable"]);

export function callStep(tour: PracticeTour, line: TourLine | undefined, callJob: JobDetail | undefined) {
  const live = line?.status === "ringing" || line?.status === "connected";
  const issue = tour.callIssue ?? (line?.status === "failed" && tour.dialedAt ? "failed" : undefined)
    ?? (!live && !tour.dialedAt ? line?.reason ?? undefined : undefined);
  const home = { path: "/", anchor: "phone-line" };
  if (issue) return { ...home, ready: false, phase: "fallback" as CallPhase, issue };
  if (!tour.dialedAt || !line?.call_id || !line.job_id) return { ...home, ready: false, phase: "dial" as CallPhase };
  const path = `/jobs/${line.job_id}`;
  if (live) return { path, anchor: "call-live", ready: false, phase: (line.status === "ringing" ? "ringing" : "live") as CallPhase };
  const proposal = callJob?.id === line.job_id ? callJob.state.due_proposals.findLast(p => p.call_id === line.call_id) : undefined;
  if (proposal?.status === "pending") return { path, anchor: "call-approve", ready: false, phase: "approve" as CallPhase };
  if (proposal?.status === "approved") return { path, anchor: "call-live", ready: true, auto: true, phase: "approved" as CallPhase };
  return { path, anchor: "call-live", ready: Boolean(callJob), phase: "nothing" as CallPhase };
}

export function describeStep(tour: PracticeTour, job: JobDetail | undefined, pathname: string,
  line?: TourLine, callJob?: JobDetail) {
  const phone = localPracticePath(tour.practice.phone_url, "/phone/") ?? "/";
  const id = tour.job && /^[\w-]+$/.test(tour.job) ? tour.job : null;
  const record = id ? `/jobs/${id}` : "/";
  const parchi = job ? localPracticePath(job.parchi_url, "/p/") ?? record : record;
  const state = job?.state;
  const settlement = state?.settlement;
  const confirmed = state?.confirmations.some(c => c.channel === "whatsapp" && c.version_seq === state.version_seq);
  const disputed = Boolean(settlement?.dispute && settlement.option === "adjust_pay" && job?.status === "loss_checked");
  const receipt = job?.timeline.find(e => e.seq === settlement?.dispute?.seq)?.receipt_code;
  const validJob = Boolean(job && id === job.id && id !== tour.practice.job_id && job.karigar.id === tour.practice.karigar_id);
  const awaitingWorker = Boolean(settlement?.approvals.owner && !settlement.approvals.karigar && !settlement.dispute);
  const settled = job?.status === "settled" || job?.status === "paid";
  // Step 6 checks the objection's receipt; without an objection, the record's latest receipt instead.
  const latest = job?.timeline.reduce<{ seq: number; code?: string | null } | undefined>(
    (best, e) => e.receipt_code && (!best || e.seq > best.seq) ? { seq: e.seq, code: e.receipt_code } : best, undefined)?.code;
  // With an objection, wait for its own receipt (the job can lag a moment behind the dispute); never bounce to another.
  const checkCode = settlement?.dispute ? receipt ?? undefined : latest ?? undefined;
  switch (tour.stage) {
    case 0: return { path: "/", anchor: "gold-book", ready: true };
    case 1: return { path: pathname === "/jobs/new" ? pathname : "/", anchor: pathname === "/jobs/new" ? "practice-draft" : "create-parchi", ready: validJob, auto: true };
    case 2: return { path: phone, anchor: "phone-chat", ready: Boolean(confirmed), auto: true };
    case 3: return callStep(tour, line, callJob);
    case 4: {
      if (!state?.closed_seq) {
        const returnPath = `${record}/return`;
        return { path: pathname === returnPath ? returnPath : record,
          anchor: pathname === returnPath ? "practice-return" : "begin-return", ready: false };
      }
      if (disputed) return { path: record, anchor: "settlement-blocked", ready: true };
      // Both sides approved: a settled record never reopens, so the tour offers a fresh deduction to reject.
      if (settled) return { path: record, anchor: "transaction-history", ready: false,
        phase: (tour.sawWorkerPending && !tour.freshJob ? "approvedInstead" : "alreadySettled") as SettlePhase };
      return { path: awaitingWorker ? parchi : record, anchor: awaitingWorker ? "worker-settlement" : "settlement-owner", ready: false };
    }
    case 5: return { path: checkCode ? `/check?prefill=${encodeURIComponent(checkCode)}` : record,
      anchor: checkCode ? tour.receipt === checkCode ? "receipt-result" : "receipt-check" : "transaction-history",
      ready: Boolean(checkCode && tour.receipt === checkCode),
      ...(checkCode && !receipt ? { phase: "latestReceipt" as SettlePhase } : {}) };
    default: return { path: record, anchor: "owner-record", ready: false };
  }
}
