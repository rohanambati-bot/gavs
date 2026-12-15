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
  firstCall?: string;
  returningCall?: string;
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

export function observeKeypad(token: string, connection: string, key: string, telugu: boolean, recalled: boolean) {
  updatePracticeTour(tour => {
    if (tour.mode !== "active" || localPracticePath(tour.practice.phone_url, "/phone/") !== `/phone/${token}`) return tour;
    if (tour.stage === 3 && key === "job_line" && telugu && !recalled) return { ...tour, firstCall: connection };
    if (tour.stage === 3 && key === "menu" && recalled && telugu && tour.firstCall && tour.firstCall !== connection) {
      return { ...tour, returningCall: connection };
    }
    return tour;
  });
}
