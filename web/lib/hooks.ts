"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import useSWR, { useSWRConfig } from "swr";
import { fetcher, isAuthError } from "./api";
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

export function useKarigars() {
  return useSWR<KarigarSummary[]>("/api/karigars", fetcher, opts);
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
export function useOwnerLive(enabled: boolean) {
  const { mutate } = useSWRConfig();
  return useLive(enabled ? "/api/stream" : null, (m) => {
    if (m.kind === "phone_line") {
      void mutate(key => Array.isArray(key) && key[0] === "/api/demo/phone-line");
      return;
    }
    mutate((key) => typeof key === "string" && (
      key === "/api/today" || key.startsWith("/api/agent/desk") || key.startsWith("/api/jobs") || key.startsWith("/api/karigars") ||
      key === "/api/sim/owner" || (m.job_id ? key.includes(m.job_id) : false) ||
      (key.startsWith("/api/calls/") && m.kind === "call")
    ));
  });
}
