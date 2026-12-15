import type { JobDetail } from "@/lib/types";
import { localPracticePath, type PracticeTour } from "@/lib/practice-tour";

export const TOUR_STEPS = 6;

export function describeStep(tour: PracticeTour, job: JobDetail | undefined, pathname: string) {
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
  switch (tour.stage) {
    case 0: return { path: "/", anchor: "gold-book", ready: true };
    case 1: return { path: pathname === "/jobs/new" ? pathname : "/", anchor: pathname === "/jobs/new" ? "practice-draft" : "create-parchi", ready: validJob, auto: true };
    case 2: return { path: phone, anchor: "phone-chat", ready: Boolean(confirmed), auto: true };
    case 3: return { path: phone, anchor: "keypad", ready: Boolean(tour.firstCall && tour.returningCall), auto: true };
    case 4: {
      if (!state?.closed_seq) {
        const returnPath = `${record}/return`;
        return { path: pathname === returnPath ? returnPath : record,
          anchor: pathname === returnPath ? "practice-return" : "begin-return", ready: false };
      }
      if (disputed) return { path: record, anchor: "settlement-blocked", ready: true };
      return { path: awaitingWorker ? parchi : record, anchor: awaitingWorker ? "worker-settlement" : "settlement-owner", ready: false };
    }
    case 5: return { path: receipt ? `/check?prefill=${encodeURIComponent(receipt)}` : record,
      anchor: receipt ? tour.receipt === receipt ? "receipt-result" : "receipt-check" : "transaction-history",
      ready: Boolean(receipt && tour.receipt === receipt) };
    default: return { path: record, anchor: "owner-record", ready: false };
  }
}
