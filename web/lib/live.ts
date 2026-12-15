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
 * EventSource retries ordinary disconnects. A proxy error can close the stream
 * permanently, so recreate closed sources with backoff and refresh after gaps.
 */
export function useLive(url: string | null, onMessage: (m: LiveMessage) => void, debounceMs = 120) {
  const handler = useRef(onMessage);
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    handler.current = onMessage;
  });

  useEffect(() => {
    if (!url || typeof EventSource === "undefined") return;
    let es: EventSource;
    let retry: ReturnType<typeof setTimeout> | undefined;
    let delay = 2000;
    let interrupted = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let pending: LiveMessage[] = [];
    const flush = () => {
      const batch = pending;
      pending = [];
      for (const m of batch) handler.current(m);
    };
    const update = (ev: MessageEvent) => {
      try {
        const msg = JSON.parse(ev.data) as LiveMessage;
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
    };
    const connect = () => {
      es = new EventSource(url);
      es.addEventListener("update", update);
      es.onerror = () => {
        setConnected(false);
        interrupted = true;
        if (es.readyState === EventSource.CLOSED) {
          retry = setTimeout(connect, delay);
          delay = Math.min(delay * 2, 30000);
        }
      };
      es.onopen = () => {
        setConnected(true);
        delay = 2000;
        if (interrupted) handler.current({ topic: url, kind: "reconnected" });
        interrupted = false;
      };
    };
    connect();
    return () => {
      clearTimeout(retry);
      clearTimeout(timer);
      es.close();
      setConnected(false);
    };
  }, [url, debounceMs]);

  return connected;
}
