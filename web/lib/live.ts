"use client";

import { useEffect, useRef, useState } from "react";
import { afterWindowLoad } from "./window-load";

export type LiveMessage = {
  topic: string;
  kind: string;
  job_id?: string;
  /** The owner's stream only: the job as GET /api/jobs/{id} returns it, after this change. */
  job?: unknown;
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
/** No event, not even the server's 15 s ping, for this long: the stream is dead even if the socket looks open. */
export const SILENT_MS = 35000;

export function useLive(url: string | null, onMessage: (m: LiveMessage) => void, debounceMs = 120,
  resolve?: () => Promise<string>) {
  const handler = useRef(onMessage);
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    handler.current = onMessage;
  });

  useEffect(() => {
    if (!url || typeof EventSource === "undefined") return;
    let es: EventSource | undefined;
    let retry: ReturnType<typeof setTimeout> | undefined;
    let delay = 2000;
    let interrupted = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let pending: LiveMessage[] = [];
    let seen = Date.now();
    let closed = false;
    const flush = () => {
      const batch = pending;
      pending = [];
      for (const m of batch) handler.current(m);
    };
    const update = (ev: MessageEvent) => {
      seen = Date.now();
      try {
        const msg = JSON.parse(ev.data) as LiveMessage;
        if (["call_ringing", "call_ended", "call", "language"].includes(msg.kind) || msg.job) {
          handler.current(msg); // a ringing phone must not wait; nor a change that already carries the new job
          return;
        }
        pending.push(msg);
        clearTimeout(timer);
        timer = setTimeout(flush, debounceMs);
      } catch {
        /* ignore malformed events */
      }
    };
    const reopen = () => {
      if (closed) return;
      retry = setTimeout(() => void connect(), delay);
      delay = Math.min(delay * 2, 30000);
    };
    const connect = async () => {
      // A fresh ticket on every (re)connect; without one the proxied URL still works.
      const target = resolve ? await resolve().catch(() => url) : url;
      if (closed) return;
      const source = new EventSource(target);
      es = source;
      seen = Date.now();
      source.addEventListener("update", update);
      source.addEventListener("ping", () => { seen = Date.now(); });
      source.addEventListener("hello", () => { seen = Date.now(); });
      source.onerror = () => {
        setConnected(false);
        interrupted = true;
        // A ticket stream cannot retry itself (its ticket expires): open a new one.
        if (source.readyState === EventSource.CLOSED || resolve) {
          if (resolve) source.close();
          reopen();
        }
      };
      source.onopen = () => {
        seen = Date.now();
        setConnected(true);
        delay = 2000;
        if (interrupted) handler.current({ topic: url, kind: "reconnected" });
        interrupted = false;
      };
    };
    const cancelStart = afterWindowLoad(() => void connect());
    const watchdog = setInterval(() => {
      if (es && es.readyState !== EventSource.CLOSED && Date.now() - seen > SILENT_MS) {
        es.close(); // silent: a proxy dropped it without telling the page
        setConnected(false);
        interrupted = true;
        reopen();
      }
    }, 5000);
    return () => {
      closed = true;
      clearInterval(watchdog);
      cancelStart();
      clearTimeout(retry);
      clearTimeout(timer);
      es?.close();
      setConnected(false);
    };
  }, [url, debounceMs, resolve]);

  return connected;
}
