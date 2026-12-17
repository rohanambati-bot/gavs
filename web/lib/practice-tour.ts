"use client";

import { useSyncExternalStore } from "react";

export type Practice = {
  shop_id: string;
  karigar_id: string;
  job_id: string;
  phone_url: string;
  pin_hint: string;
};

export type PracticeTour = {
  practice: Practice;
  stage: number;
  completed: number[];
  mode: "active" | "paused" | "exited";
  job?: string;
  /** Stage 3, the real call: why the live line could not be used, and when the call was requested. */
  callIssue?: string;
  dialedAt?: number;
  /** Step 5: the karigar's decision was pending at some point (so a settled job means the judge approved). */
  sawWorkerPending?: boolean;
  /** Step 5: the job the tour opened for a second try after an approval. */
  freshJob?: string;
  settlementStartedAt?: number;
  receipt?: string;
  finished?: boolean;
};

const KEY = "hgh-immersive-practice";
const CHANGE = "hgh:practice-tour";
let fallback: string | null = null;

function snapshot() {
  try { return sessionStorage.getItem(KEY); } catch { return fallback; }
}

function decode(raw: string | null): PracticeTour | null {
  try { return raw ? JSON.parse(raw) as PracticeTour : null; } catch { return null; }
}

export function practiceTour() {
  return decode(snapshot());
}

export function savePracticeTour(state: PracticeTour | null) {
  const raw = state ? JSON.stringify(state) : null;
  if (snapshot() === raw) return;
  fallback = raw;
  try { if (raw) sessionStorage.setItem(KEY, raw); else sessionStorage.removeItem(KEY); } catch { /* Keep the current tab usable. */ }
  window.dispatchEvent(new Event(CHANGE));
}

export function startPracticeTour(practice: Practice) {
  savePracticeTour({ practice, stage: 0, completed: [], mode: "active" });
}

export function updatePracticeTour(change: (tour: PracticeTour) => PracticeTour) {
  const tour = practiceTour();
  if (tour) savePracticeTour(change(tour));
}

function subscribe(change: () => void) {
  window.addEventListener(CHANGE, change);
  return () => window.removeEventListener(CHANGE, change);
}

export function usePracticeTour() {
  return decode(useSyncExternalStore(subscribe, snapshot, () => null));
}

export function localPracticePath(url: string, root: string) {
  try {
    const { pathname } = new URL(url, window.location.origin);
    const token = pathname.slice(root.length);
    return pathname.startsWith(root) && /^[\w-]+$/.test(token) ? pathname : null;
  } catch { return null; }
}

/** The tour's call step: "Call me" was accepted now (the 45 s answer timer starts here). */
export function markDialed() {
  updatePracticeTour(current => current.stage === 3 && current.mode === "active"
    ? { ...current, dialedAt: Date.now(), callIssue: undefined } : current);
}
