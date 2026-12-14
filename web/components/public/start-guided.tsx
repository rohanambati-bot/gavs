"use client";

import { ArrowRight, Compass, LoaderCircle } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useSWRConfig } from "swr";
import { api, errorText } from "@/lib/api";
import { useT, writeStored } from "@/lib/i18n";
import { SUBMISSION_COPY } from "@/lib/submission-copy";

type Mode = "guided" | "explore";

/** Only an explicit click creates demo data and grants the isolated demo session. */
export function StartGuidedExperience({ allowExplore = false }: { allowExplore?: boolean }) {
  const { lang, t } = useT();
  const router = useRouter();
  const { mutate } = useSWRConfig();
  const [busy, setBusy] = useState<Mode | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  async function start(mode: Mode) {
    setBusy(mode); setProblem(null);
    try {
      const practice = await api<Record<string, unknown>>("/api/demo/jury/enter", { body: { language: lang } });
      try { sessionStorage.setItem("hgh-jury-session", JSON.stringify(practice)); } catch { /* The demo session cookie still works. */ }
      writeStored("hgh-welcome-seen", "1");
      writeStored("hgh-tour-pending", "");
      await mutate((key) => typeof key === "string" && key.startsWith("/api/") && key !== "/api/health", undefined, { revalidate: false });
      await mutate("/api/auth/me");
      router.push(mode === "guided" ? "/jury?guided=1" : "/");
    } catch (e) { setProblem(errorText(e)); setBusy(null); }
  }
  return <div>
    <div className="flex flex-wrap gap-2">
      <button type="button" onClick={() => start("guided")} disabled={busy !== null} aria-busy={busy === "guided"} className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-xl bg-bahi px-5 py-3 text-center font-semibold text-white shadow-card hover:bg-bahi-deep disabled:opacity-70 sm:w-auto">
        {busy === "guided" ? <LoaderCircle className="size-5 shrink-0 motion-safe:animate-spin" aria-hidden /> : <ArrowRight className="size-5 shrink-0" aria-hidden />}
        {busy === "guided" ? t("common.loading") : SUBMISSION_COPY[lang].guided}
      </button>
      {allowExplore && <button type="button" onClick={() => start("explore")} disabled={busy !== null} aria-busy={busy === "explore"} className="inline-flex min-h-12 w-full items-center justify-center gap-2 rounded-xl border border-bahi/35 bg-card px-4 py-3 text-center font-semibold text-bahi hover:border-bahi hover:bg-gold-soft disabled:opacity-70 sm:w-auto">
        {busy === "explore" ? <LoaderCircle className="size-5 shrink-0 motion-safe:animate-spin" aria-hidden /> : <Compass className="size-5 shrink-0" aria-hidden />}
        {busy === "explore" ? t("common.loading") : SUBMISSION_COPY[lang].explore}
      </button>}
    </div>
    {problem && <p role="alert" className="mt-3 max-w-md rounded-xl border border-bad/20 bg-bad-soft p-3 text-sm text-bad">{problem}</p>}
  </div>;
}
