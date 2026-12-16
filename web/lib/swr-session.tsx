"use client";

import { useEffect } from "react";
import { useSWRConfig } from "swr";

// The owner's last screens survive a reload in this tab: restored after hydration (no mismatch), then refetched.
const KEY = "hgh-swr";
const KEEP = /^\/api\/(auth\/me|today|jobs(\/[\w-]+)?|karigars(\/[\w-]+)?|agent\/desk)$/;

export function forgetSessionCache() {
  try { sessionStorage.removeItem(KEY); } catch { /* storage blocked: nothing was kept */ }
}

export function SwrSessionCache() {
  const { cache, mutate } = useSWRConfig();
  useEffect(() => {
    try {
      const saved: [string, unknown][] = JSON.parse(sessionStorage.getItem(KEY) ?? "[]");
      for (const [key, data] of saved) if (KEEP.test(key) && cache.get(key)?.data === undefined) void mutate(key, data);
    } catch { /* a corrupt entry only means a normal first load */ }
    const save = () => {
      try {
        const rows = [...cache.keys()].filter(k => KEEP.test(k)).map(k => [k, cache.get(k)?.data]).filter(([, d]) => d !== undefined);
        sessionStorage.setItem(KEY, JSON.stringify(rows.slice(0, 40)));
      } catch { /* quota or blocked storage: skip */ }
    };
    addEventListener("pagehide", save);
    return () => removeEventListener("pagehide", save);
  }, [cache, mutate]);
  return null;
}
