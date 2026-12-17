"use client";

import { ArrowRight, Compass, LoaderCircle } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useSWRConfig } from "swr";
import { api, errorText } from "@/lib/api";
import { useT, writeStored } from "@/lib/i18n";
import { savePracticeTour, startPracticeTour, type Practice } from "@/lib/practice-tour";
import { ensureReady } from "@/lib/server-readiness";
import { forgetSessionCache } from "@/lib/swr-session";
import { ServerWaking } from "./server-waking";
import { SUBMISSION_COPY } from "@/lib/submission-copy";

type Mode = "guided" | "explore";
type Bootstrap = { me: unknown; today: unknown };
type Entered = Practice & { bootstrap?: Bootstrap };
type Held = { reservation: string; language: string; bootstrap?: Bootstrap } | null;

/** The welcome page sets a fresh workspace aside while the visitor reads; only a click grants its session. */
export function StartGuidedExperience({ allowExplore = false }: { allowExplore?: boolean }) {
  const { lang, t, setLang } = useT();
  const router = useRouter();
  const { mutate } = useSWRConfig();
  const [busy, setBusy] = useState<Mode | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const pending = useRef<AbortController | null>(null);
  // One workspace set aside while the visitor reads; redeemed (once) by the click.
  const reserved = useRef<Promise<Held> | null>(null);
  const reserve = (language: string) => reserved.current ??= ensureReady(true)
    .then(() => api<NonNullable<Held>>("/api/demo/jury/reserve", { body: { language } }))
    .catch(() => null); // the click still builds one on its own
  useEffect(() => () => pending.current?.abort(), []);
  useEffect(() => {
    if (!allowExplore) return;
    router.prefetch("/");
    void reserve(lang);
    void import("@/components/tour/tour"); // the guide's code, ready before the click
  // eslint-disable-next-line react-hooks/exhaustive-deps -- reserve once, in the language shown first
  }, [allowExplore]);
  async function start(mode: Mode) {
    if (pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    const { signal } = controller;
    setBusy(mode); setProblem(null);
    try {
      const held = allowExplore ? await reserve(lang) : null;
      reserved.current = null; // a reservation is used once; a later click reserves again
      if (!held) await ensureReady();
      signal.throwIfAborted();
      const reservation = held?.language === lang ? held.reservation : undefined;
      const practice = await api<Entered>("/api/demo/jury/enter", { body: { language: lang, reservation }, signal });
      if (!practice.shop_id || !practice.job_id) throw new Error("Invalid demo session");
      const { bootstrap: fresh, ...session } = practice;
      const bootstrap = fresh ?? (reservation ? held?.bootstrap : undefined);
      try { sessionStorage.setItem("hgh-jury-session", JSON.stringify(session)); } catch { /* The demo session cookie still works. */ }
      writeStored("hgh-welcome-seen", "1");
      writeStored("hgh-tour-pending", "");
      forgetSessionCache();
      await mutate((key) => typeof key === "string" && key.startsWith("/api/") && key !== "/api/health", undefined, { revalidate: false });
      if (bootstrap) { // the first dashboard screen came with the workspace: no second round trip
        await mutate("/api/auth/me", bootstrap.me, { revalidate: false });
        await mutate("/api/today", bootstrap.today, { revalidate: false });
      } else await mutate("/api/auth/me");
      if (mode === "guided") {
        // The caller’s saved language is separate from the reviewer’s UI language.
        setLang(lang);
        startPracticeTour(session);
      } else savePracticeTour(null);
      router.push("/");
    } catch (e) {
      if (!signal.aborted) { setProblem(errorText(e)); setBusy(null); }
    } finally {
      if (!signal.aborted) pending.current = null;
    }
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
    <ServerWaking />
    {problem && <p role="alert" className="mt-3 max-w-md rounded-xl border border-bad/20 bg-bad-soft p-3 text-sm text-bad">{problem}</p>}
  </div>;
}
