"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import { ApiError, api } from "./api";

/**
 * The owner's outbox. "Issue job" and "log return" made with no network are kept on this phone, each with its own
 * Idempotency-Key, and sent in order when the network is back, through the same server checks. If a send reached
 * the server but the answer was lost, the retry gets the saved answer instead of a second record.
 */
export type Outgoing = { id: string; kind: "issue" | "return"; path: string; body: unknown; label: string; at: string };

const STORE = "hgh-outbox";
const EVENT = "hgh-outbox";

function load(): Outgoing[] {
  try {
    const v = JSON.parse(window.localStorage.getItem(STORE) ?? "[]");
    return Array.isArray(v) ? v : [];
  } catch {
    return [];
  }
}

function save(q: Outgoing[]) {
  window.localStorage.setItem(STORE, JSON.stringify(q));
  window.dispatchEvent(new Event(EVENT));
}

export function outbox(): Outgoing[] {
  return typeof window === "undefined" ? [] : load();
}

export function newIdempotencyKey(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(12));
  return `off-${Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("")}`;
}

/** The network is down, or the server could not answer: worth trying again later. */
function transient(e: unknown) {
  return e instanceof ApiError && (e.status === 0 || e.status === 401 || e.status >= 500);
}

export async function sendOrQueue<T>(
  kind: Outgoing["kind"], path: string, body: unknown, label: string, allowOffline = false, retryTimeoutMs?: number,
): Promise<{ queued: true } | { queued: false; result: T }> {
  const id = newIdempotencyKey();
  const send = async () => {
    const signal = retryTimeoutMs ? AbortSignal.timeout(retryTimeoutMs) : undefined;
    try {
      return await api<T>(path, { body, signal, headers: { "Idempotency-Key": id } });
    } catch (e) {
      if (signal?.aborted) throw new ApiError(0, "timeout", "The server took too long to reply. Try again.");
      throw e;
    }
  };
  try {
    try {
      return { queued: false, result: await send() };
    } catch (e) {
      if (!retryTimeoutMs || !(e instanceof ApiError) || ![0, 408, 500, 502, 503, 504].includes(e.status)) throw e;
      return { queued: false, result: await send() };
    }
  } catch (e) {
    if (allowOffline && e instanceof ApiError && e.status === 0) {
      save([...load(), { id, kind, path, body, label, at: new Date().toISOString() }]);
      return { queued: true };
    }
    throw e;
  }
}

let flushing = false;

/** Send what is queued, oldest first. A network error stops the run; a refusal drops that item and says why. */
export async function flush(): Promise<{ sent: number; failed: { item: Outgoing; reason: string }[] }> {
  const failed: { item: Outgoing; reason: string }[] = [];
  let sent = 0;
  if (flushing) return { sent, failed };
  flushing = true;
  try {
    for (const item of load()) {
      try {
        await api(item.path, { body: item.body, headers: { "Idempotency-Key": item.id } });
        sent += 1;
      } catch (e) {
        if (transient(e)) break;
        failed.push({ item, reason: e instanceof Error ? e.message : String(e) });
      }
      save(load().filter((x) => x.id !== item.id));
    }
  } finally {
    flushing = false;
  }
  return { sent, failed };
}

export function useOutbox(): Outgoing[] {
  const [items, setItems] = useState<Outgoing[]>([]);
  useEffect(() => {
    const read = () => setItems(load());
    read();
    window.addEventListener(EVENT, read);
    window.addEventListener("storage", read);
    return () => {
      window.removeEventListener(EVENT, read);
      window.removeEventListener("storage", read);
    };
  }, []);
  return items;
}

function subscribeOnline(cb: () => void) {
  window.addEventListener("online", cb);
  window.addEventListener("offline", cb);
  return () => {
    window.removeEventListener("online", cb);
    window.removeEventListener("offline", cb);
  };
}

export function useOnline(): boolean {
  return useSyncExternalStore(subscribeOnline, () => navigator.onLine, () => true);
}
