"use client";

import { CloudOff, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { useSWRConfig } from "swr";
import { toast } from "@/components/ui/toast";
import { useMe } from "@/lib/hooks";
import { useT } from "@/lib/i18n";
import { flush, useOnline, useOutbox } from "@/lib/offline";

/** Registers the service worker, says when the phone is offline, and sends the outbox when the network is back. */
export function OfflineBanner() {
  const { t } = useT();
  const { data: me } = useMe();
  const online = useOnline();
  const queued = useOutbox();
  const { mutate } = useSWRConfig();
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (process.env.NODE_ENV !== "production" || !("serviceWorker" in navigator)) return;
    navigator.serviceWorker.register("/sw.js", { scope: "/", updateViaCache: "none" }).catch(() => {});
  }, []);

  const send = useCallback(async () => {
    setBusy(true);
    try {
      const { sent, failed } = await flush();
      if (sent) toast(t("offline.sent", { n: sent }));
      for (const f of failed) toast(`${f.item.label}: ${t("offline.failed", { reason: f.reason })}`, "bad");
      if (sent || failed.length) await mutate((k) => typeof k === "string" && k.startsWith("/api/"));
    } finally {
      setBusy(false);
    }
  }, [mutate, t]);

  useEffect(() => {
    // Back online with something waiting: send it, oldest first.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (me?.demo && online && queued.length) void send();
  }, [me?.demo, online, queued.length, send]);

  useEffect(() => {
    // A dropped connection may never fire "offline"/"online": keep trying while something waits.
    if (!me?.demo || !online || !queued.length) return;
    const timer = window.setInterval(() => void send(), 5000);
    return () => window.clearInterval(timer);
  }, [me?.demo, online, queued.length, send]);

  if (!me?.demo || (online && !queued.length)) return null;
  return (
    <div role="status" className="no-print sticky top-0 z-40 flex flex-wrap items-center justify-center gap-x-3 gap-y-1 border-b border-warn/30 bg-warn-soft px-4 py-2 text-sm font-semibold text-warn md:top-0">
      <CloudOff className="size-4" aria-hidden />
      <span>{online ? t("offline.waiting", { n: queued.length }) : queued.length ? t("offline.banner", { n: queued.length }) : t("offline.banner_none")}</span>
      {online && queued.length > 0 && (
        <button type="button" onClick={send} disabled={busy} className="inline-flex items-center gap-1 rounded-full bg-card px-2.5 py-0.5 text-xs font-bold text-ink hover:bg-white disabled:opacity-60">
          <RefreshCw className={`size-3.5 ${busy ? "animate-spin" : ""}`} aria-hidden /> {t("offline.send_now")}
        </button>
      )}
    </div>
  );
}
