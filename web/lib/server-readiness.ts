"use client";

import { useSyncExternalStore } from "react";
import { api, ApiError } from "@/lib/api";

type Status = "idle" | "checking" | "waking" | "ready" | "failed";
let status: Status = "idle";
let readyAt = 0;
let pending: Promise<void> | null = null;
const listeners = new Set<() => void>();

function change(next: Status) {
  status = next;
  listeners.forEach(fn => fn());
}

function subscribe(fn: () => void) {
  listeners.add(fn);
  return () => { listeners.delete(fn); };
}

export function useReadiness() {
  return useSyncExternalStore(subscribe, () => status, () => "idle");
}

export function ensureReady(fresh = false): Promise<void> {
  if (pending) return pending;
  if (!fresh && status === "ready" && Date.now() - readyAt < 30_000) return Promise.resolve();
  const deadline = Date.now() + 90_000;
  change("checking");
  const waking = setTimeout(() => change("waking"), 3000);
  pending = (async () => {
    while (true) {
      try {
        const result = await api<{ ok: boolean }>("/api/ready", {
          signal: AbortSignal.timeout(Math.max(1, Math.min(deadline - Date.now(), 12_000))),
        });
        if (result?.ok === true) {
          readyAt = Date.now();
          change("ready");
          return;
        }
        throw new ApiError(503, "starting", "The demo server is still starting. Please try again.");
      } catch (error) {
        if (Date.now() + 2000 >= deadline || !(error instanceof ApiError) ||
            ![0, 429, 500, 502, 503, 504].includes(error.status)) {
          change("failed");
          throw error;
        }
        await new Promise(resolve => setTimeout(resolve, 2000));
      }
    }
  })().finally(() => {
    clearTimeout(waking);
    pending = null;
  });
  return pending;
}
