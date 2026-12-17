"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import useSWR, { useSWRConfig } from "swr";
import { api, fetcher, isAuthError } from "./api";
import { useLive } from "./live";
import type { AgentDesk, JobCard, JobDetail, KarigarSummary, Me, TodayView } from "./types";

const opts = { revalidateOnFocus: true, shouldRetryOnError: (e: unknown) => !isAuthError(e) };

export function useMe() {
  return useSWR<Me>("/api/auth/me", fetcher, opts);
}

export function useToday() {
  return useSWR<TodayView>("/api/today", fetcher, opts);
}

export function useJobs(status?: string) {
  return useSWR<JobCard[]>(status ? `/api/jobs?status=${status}` : "/api/jobs", fetcher, opts);
}

export function useJob(id: string | undefined) {
  return useSWR<JobDetail>(id ? `/api/jobs/${id}` : null, fetcher, {
    ...opts,
    refreshInterval: (job) => job?.messages.some((m) => ["queued", "sending", "accepted"].includes(m.status)) ||
      job?.calls.some((c) => ["ringing", "in_progress"].includes(c.status)) ? 2000 : 0,
  });
}

export function useDesk(jobId?: string) {
  return useSWR<AgentDesk>(jobId ? `/api/agent/desk?job_id=${jobId}` : "/api/agent/desk", fetcher, opts);
}

export function useKarigars(enabled = true) {
  return useSWR<KarigarSummary[]>(enabled ? "/api/karigars" : null, fetcher, opts);
}

/** Send the owner to the login screen when the session is missing or expired. */
export function useRequireLogin() {
  const me = useMe();
  const router = useRouter();
  useEffect(() => {
    if (me.error && isAuthError(me.error)) {
      const path = window.location.pathname;
      router.replace(path === "/jury" ? "/welcome" : `/login?next=${encodeURIComponent(path)}`);
    }
  }, [me.error, router]);
  return me;
}

/**
 * One live connection for the whole owner app. Any change in the shop revalidates what is on
 * screen, so a karigar's tap on WhatsApp turns the owner's screen green without a refresh.
 */
const streamTicket = () => api<{ url: string }>("/api/stream/ticket").then((t) => t.url);

const lastSeq = (job?: JobDetail) => Math.max(0, ...(job?.timeline ?? []).map((e) => e.seq));

export function useOwnerLive(enabled: boolean) {
  const { mutate } = useSWRConfig();
  const connected = useLive(enabled ? "/api/stream" : null, (m) => {
    if (m.kind === "phone_line") {
      void mutate(key => Array.isArray(key) && key[0] === "/api/demo/phone-line");
      return;
    }
    // The job came with the message: show it now, without another trip through the proxy.
    const pushed = m.job && m.job_id ? `/api/jobs/${m.job_id}` : null;
    // Two quick changes can publish out of order: never let an older snapshot replace a newer one.
    if (pushed) void mutate(pushed, (cur?: JobDetail) => lastSeq(m.job as JobDetail) >= lastSeq(cur) ? m.job as JobDetail : cur,
      { revalidate: false });
    mutate((key) => typeof key === "string" && key !== pushed && (
      key === "/api/today" || key.startsWith("/api/agent/desk") || key.startsWith("/api/jobs") || key.startsWith("/api/karigars") ||
      key === "/api/sim/owner" || (m.job_id ? key.includes(m.job_id) : false) ||
      (key.startsWith("/api/calls/") && m.kind === "call")
    ));
  }, 120, streamTicket);
  // Not connected: ask for what is on screen every 3 s, so a change still shows without a reload.
  useEffect(() => {
    if (!enabled || connected) return;
    const poll = setInterval(() => void mutate((key) => typeof key === "string" && (
      key === "/api/today" || key.startsWith("/api/jobs") || key.startsWith("/api/karigars") || key.startsWith("/api/calls/")
    )), 3000);
    return () => clearInterval(poll);
  }, [enabled, connected, mutate]);
  return connected;
}
