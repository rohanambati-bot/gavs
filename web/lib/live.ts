"use client";

import { useEffect, useRef, useState } from "react";

export type LiveMessage = {
  topic: string;
  kind: string;
  job_id?: string;
  call_id?: string;
  type?: string;
  status?: string;
  seq?: number;
  token?: string;
  purpose?: string;
  outcome?: string;
  karigar_id?: string;
  language?: import("./format").Lang;
};

/**
 * Subscribe to server-sent events. EventSource reconnects by itself; we only add a short
 * debounce so a burst of events (issue + message + dispatch) triggers one refresh.
 */
export function useLive(url: string | null, onMessage: (m: LiveMessage) => void, debounceMs = 120) {
  const handler = useRef(onMessage);
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    handler.current = onMessage;
  });

  useEffect(() => {
    if (!url || typeof EventSource === "undefined") return;
    const es = new EventSource(url);
    let timer: ReturnType<typeof setTimeout> | undefined;
    let pending: LiveMessage[] = [];
    const flush = () => {
      const batch = pending;
      pending = [];
      for (const m of batch) handler.current(m);
    };
    es.addEventListener("hello", () => setConnected(true));
    es.addEventListener("update", (ev) => {
      try {
        const msg = JSON.parse((ev as MessageEvent).data) as LiveMessage;
        if (["call_ringing", "call_ended", "call", "language"].includes(msg.kind)) {
          handler.current(msg); // a ringing phone must not wait
          return;
        }
        pending.push(msg);
        clearTimeout(timer);
        timer = setTimeout(flush, debounceMs);
      } catch {
        /* ignore malformed events */
      }
    });
    es.onerror = () => setConnected(false);
    es.onopen = () => setConnected(true);
    return () => {
      clearTimeout(timer);
      es.close();
      setConnected(false);
    };
  }, [url, debounceMs]);

  return connected;
}
