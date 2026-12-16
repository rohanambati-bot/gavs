import type { Lang } from "./format";
/** Shapes returned by the backend. Weights are integer milligrams, money integer paise. */

export type Status = "issued" | "confirmed" | "disputed" | "returned" | "loss_checked" | "settled" | "paid";

export type Me = {
  shop_id: string;
  name: string;
  name_local: string | null;
  owner_name: string | null;
  staff_name?: string | null;
  language: Lang;
  loss_tolerance_mg: number;
  demo: boolean;
  live_phone?: boolean;
  gstin?: string | null;
  integrations: {
    whatsapp: string; telephony: string; speech: boolean; lyzr_dictation?: boolean; llm: boolean;
    ai?: Record<"extract" | "note" | "call" | "chat" | "photo", "lyzr" | "gemini" | null>;
    lyzr?: { configured: boolean; agents: Record<string, boolean>; model: string; runs_today: number; daily_cap: number;
             last_error: string | null; last_latency_ms: number | null };
  };
};

export type JobCard = {
  id: string;
  job_no: number;
  item: string;
  karat: number;
  fineness: number;
  status: Status;
  due_date: string;
  issued_mg: number;
  fine_mg: number;
  wastage_bp: number;
  labour_paise: number;
  gold_held_mg: number;
  returned_gold_mg: number;
  outstanding_gold_mg: number;
  owed_paise: number | null;
  verdict: "green" | "amber" | "red" | null;
  excess_mg: number | null;
  karigar: { id: string; name: string };
  flags: string[];
  occasion: { kind: string; date: string } | null;
  updated_at: string | null;
};

export type Loss = {
  basis: "gross" | "fine";
  job_fineness: number;
  issued_mg: number;
  piece_net_mg: number;
  scrap_mg: number;
  dust_mg: number;
  returned_mg: number;
  actual_loss_mg: number;
  wastage_bp: number;
  agreed_wastage_mg: number;
  excess_mg: number;
  excess_fine_mg: number;
  excess_value_paise: number;
  rate_paise_per_g: number;
  rate_karat: number;
  rate_date: string;
  rate_source: string;
  tolerance_mg: number;
  verdict: "green" | "amber" | "red";
  dust_unrefined: boolean;
  flags: string[];
  note?: string | null;
};

export type DueProposal = {
  seq: number;
  proposal_id: string;
  new_date: string;
  old_date: string;
  reason: string;
  by: string;
  call_id: string | null;
  status: "pending" | "approved" | "rejected";
  at: string;
  risk: { kind: string; date: string; message: string } | null;
};

export type Settlement = {
  seq: number;
  option: "absorb" | "gold_back" | "adjust_pay";
  adjust_paise: number;
  gold_back_mg: number;
  loss_seq: number;
  approvals: { owner: number | null; karigar: number | null };
  dispute: { seq: number; text: string; at: string; audio_id?: string } | null;
  at: string;
};

export type Payment = {
  seq: number;
  payment_no: number;
  amount_paise: number;
  date: string;
  method: "cash" | "upi" | "bank" | "other";
  reference: string | null;
  dispute: { text: string; at: string } | null;
  confirmed?: { seq: number; at: string };
  bank_match?: { seq: number; at: string; statement_reference: string };
  at: string;
};

export type TermChange = {
  seq: number;
  kind: "correction" | "top_up" | "due_date";
  payload: { target_seq?: number; changes?: Record<string, number | string | null>; gross_mg?: number; fineness?: number; new_date?: string; old_date?: string };
  status: "pending" | "approved" | "rejected";
  approvals: { owner: number | null; karigar: number | null };
  reason?: string;
  before?: Record<string, number | string | null>;
  basis?: { issues?: { seq: number; gross_mg: number; fineness: number }[]; returns?: ({ seq: number } & Record<string, number | string | null>)[]; labour_paise?: number; wastage_bp?: number; due_date?: string; item?: string };
};

export type JobState = {
  job_id: string;
  job_no: number;
  item: string;
  karat: number;
  fineness: number;
  wastage_bp: number;
  labour_paise: number;
  due_date: string;
  original_due_date: string;
  status: Status;
  occasion: { kind: string; date: string } | null;
  issues: { seq: number; kind: "issue" | "top_up"; gross_mg: number; fineness: number }[];
  version_seq: number;
  confirmed_seq: number | null;
  confirmations: { seq: number; version_seq: number; at: string; channel: string }[];
  disputes: { seq: number; text: string; at: string; channel: string; resolved_by_seq: number | null }[];
  returns: { seq: number; return_no: number; piece_mg: number; stones_mg: number; scrap_mg: number; dust_mg: number; fineness: number; at: string; dust_recovered_fine_mg: number | null; huid?: string | null }[];
  closed_seq: number | null;
  loss: Loss | null;
  loss_seq: number | null;
  settlement: Settlement | null;
  settlement_history?: Settlement[];
  term_changes?: TermChange[];
  payments: Payment[];
  due_proposals: DueProposal[];
  notes: { seq: number; text: string; by: string; at: string }[];
  problems: { seq: number; kind: string; text: string; at: string }[];
  callbacks: { seq: number; at: string }[];
  calls: { seq: number; call_id: string; outcome: string; summary: string; at: string }[];
  issued_at: string;
  confirmed_at: string | null;
  settled_at: string | null;
  paid_at: string | null;
};

export type TimelineEvent = {
  seq: number;
  type: string;
  actor: "owner" | "karigar" | "agent" | "system";
  channel: string;
  created_at: string;
  payload: Record<string, unknown>;
  receipt_code: string;
};

export type CallRecord = {
  id: string;
  direction: "outbound" | "inbound";
  purpose: string;
  transport: string;
  status: string;
  transcript: { role: "agent" | "karigar"; text: string; at: string }[];
  summary: string | null;
  outcome: { outcome: string; actions: unknown[]; policy: string; degraded: string | null } | null;
  created_at: string;
  started_at: string | null;
  ended_at: string | null;
};

export type JobDetail = JobCard & {
  karigar: { id: string; name: string; phone: string | null; language: string | null; upi_id?: string | null };
  state: JobState;
  timeline: TimelineEvent[];
  calls: CallRecord[];
  messages: { id: string; kind: string; status: string; direction: string; created_at: string; error: string | null; to_role: string; provider: string; event_seq: number | null }[];
  parchi_url: string;
  paid_paise: number;
  refiner?: RefinerRequest[];
  /** The parchi as the job-work delivery challan (CGST Rule 55), shown when printed. */
  challan?: { no: string; date: string; gstin: string | null; hsn: string; uqc: string; quantity_mg: number; description: string; value_paise: number | null };
};

export type RefinerRequest = {
  id: string;
  url: string;
  dust_mg: number;
  created_at: string;
  fine_mg: number | null;
  note: string | null;
  upload_id: string | null;
  reported_at: string | null;
  applied_at: string | null;
};

/** How long karigars wait for labour after both sides settle. */
export type PayDays = { avg_days: number | null; paid_jobs: number; longest_unpaid_days: number | null; unpaid_jobs: number };

/** One line on the agent desk. Which fields are set depends on the kind. */
export type DeskItem = {
  karigar_id?: string;
  kind: string;
  job_id: string | null;
  job_no: number | null;
  karigar: string;
  at?: string;
  days?: number;
  amount_paise?: number;
  date?: string;
  risk?: boolean;
  excess_mg?: number;
  text?: string;
  fine_mg?: number;
  direction?: "outbound" | "inbound";
  purpose?: string;
  outcome?: string;
  what?: string;
  failed?: string;
  next?: string;
};

export type AgentDesk = {
  paused: boolean;
  now: string;
  plan: DeskItem[];
  done: DeskItem[];
  waiting: DeskItem[];
  recovered: DeskItem[];
  counts: Record<"plan" | "done" | "waiting" | "recovered", number>;
};

export type TodayView = {
  today: string;
  local_hour: number;
  clock_offset_s: number;
  totals: { issued_this_month_mg: number; with_karigars_mg: number; with_karigars_value_paise: number; owed_to_karigars_paise: number };
  due_today: JobCard[];
  due_tomorrow: JobCard[];
  awaiting_confirmation: JobCard[];
  awaiting_settlement: JobCard[];
  date_changes: JobCard[];
  red_flags: JobCard[];
  open_jobs: JobCard[];
  recent: JobCard[];
  rates: { karat: number; paise_per_g: number; date: string; source: string }[];
  pay_days?: PayDays;
};

export type KarigarSummary = {
  id: string;
  name: string | null;
  name_local: string | null;
  phone: string | null;
  language: Lang;
  calls_consent: boolean;
  calls_consent_at: string | null;
  erased: boolean;
  created_at: string;
  owed_paise: number;
  gold_held_mg: number;
  open_jobs: number;
  portal_url: string | null;
  upi_id?: string | null;
};

export type KarigarDetail = KarigarSummary & { jobs: JobCard[]; dues: Dues; pin?: "unset" | "set" | "locked" };

export type Dues = {
  total_paise: number;
  lines: { job_id: string; job_no: number; owed_paise: number; since: string | null }[];
  gold_held_mg: number;
  labour_pending_settlement_paise: number;
};

export type ParchiView = {
  practice_workspace?: string | null;
  term_changes?: TermChange[];
  shop: { name: string; name_local: string | null };
  karigar: { name: string; name_local: string | null; language: Lang };
  job: {
    job_no: number; item: string; karat: number; fineness: number;
    issues: { kind: string; gross_mg: number; fineness: number }[];
    issued_mg: number; fine_mg: number; wastage_bp: number; labour_paise: number; due_date: string; status: Status;
    issued_at: string;
  };
  version_seq: number;
  receipt: { id: string; code: string | null };
  owner_side: { at: string | null };
  karigar_side: { confirmed: boolean; at: string | null; code: string | null; channel: string | null };
  disputes: { text: string; at: string; resolved: boolean }[];
  returns: { return_no: number; piece_mg: number; stones_mg: number; scrap_mg: number; dust_mg: number }[];
  loss: Omit<Loss, "tolerance_mg" | "flags" | "job_fineness" | "excess_fine_mg" | "wastage_bp"> | null;
  settlement: {
    seq: number; option: Settlement["option"]; adjust_paise: number; gold_back_mg: number;
    owner_approved: boolean; karigar_approved: boolean; disputed: boolean; owed_after_paise: number;
  } | null;
  payments: { seq: number; amount_paise: number; date: string; method: string; disputed: boolean; confirmed: boolean; bank_matched: boolean }[];
  owed_paise: number | null;
  total_owed_paise: number;
  can_confirm: boolean;
  can_settle: boolean;
  demo: boolean;
};

export type VerifyResult = {
  ok: boolean;
  checked: number;
  head_seq: number;
  fingerprint: string | null;
  head_hash: string;
  witnessed: number;
  verified_at: string;
  first_break?: {
    seq: number; reason: string; explanation: string; type?: string; job_id?: string; created_at?: string;
    recorded?: string; receipt_code?: string; current_code?: string; backup?: string; message: string;
  };
};

export type ParsedJob = {
  karigar_name: string | null;
  karigar_id: string | null;
  item: string | null;
  weight_g: string | null;
  karat: number | null;
  wastage_pct: string | null;
  due_date: string | null;
  labour_rupees: string | null;
  missing: string[];
  conflicts?: string[];
  check?: string[];
  source: string;
  readback: string;
};

export type WaMessage = {
  id: string;
  direction: "in" | "out";
  kind: string;
  body: string;
  buttons: { id: string; title: string }[] | null;
  link: string | null;
  receipt_code: string | null;
  status: string;
  created_at: string;
  error: string | null;
};

export type CallTurns = {
  lines: string[];
  ended: boolean;
  outcome: string | null;
  status: string;
  speech: boolean;
  lang: Lang;
  heard?: string;
};

export type DemoState = {
  now: string;
  local: string;
  offset_s: number;
  ramesh_phone_url: string;
  ramesh_portal_url: string;
  demo_job: { id: string; job_no: number; status: Status; due_date: string; parchi_url: string } | null;
  ringing?: { id: string; job_id: string | null; purpose: string } | null;
  tamper_target: number | null;
};

/** A plain-word question answered from the record (no model writes the numbers). */
export type AskResult = {
  intent: string | null;
  answer: string;
  rows: { label: string; value: string; karigar_id?: string; job_id?: string }[];
  via: "record";
};
