"use client";

import { useEffect } from "react";
import { ensureReady, useReadiness } from "@/lib/server-readiness";
import { useT } from "@/lib/i18n";
import { ServerWaking } from "@/components/public/server-waking";
import dynamic from "next/dynamic";
import { usePracticeTour } from "@/lib/practice-tour";

const Tour = dynamic(() => import("./tour").then(m => m.ImmersiveTour), { ssr: false });

export function TourMount() {
  const tour = usePracticeTour();
  const readiness = useReadiness();
  const { t } = useT();
  const topLevel = typeof window !== "undefined" && window.self === window.top;
  const atStart = topLevel && tour?.mode === "active" && tour.stage === 0 && !tour.finished;
  useEffect(() => { if (atStart) void ensureReady().catch(() => {}); }, [atStart]);
  if (!tour || !topLevel) return null;
  if (atStart && (readiness === "idle" || readiness === "checking" || readiness === "waking")) {
    return <ServerWaking floating />;
  }
  if (atStart && readiness === "failed") {
    return <div className="fixed inset-x-3 bottom-20 z-[74] mx-auto max-w-sm rounded-2xl border border-gold/35 bg-card p-4 shadow-lift">
      <p role="status" className="text-sm">{t("today.load_error")}</p>
      <button type="button" className="mt-2 rounded-lg bg-bahi px-4 py-2 text-white" onClick={() => void ensureReady(true).catch(() => {})}>
        {t("common.retry")}
      </button>
    </div>;
  }
  return <Tour key={tour.practice.shop_id} tour={tour} />;
}
