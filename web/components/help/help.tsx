"use client";

import { CircleHelp, X } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { Suspense, createContext, useContext, useEffect, useRef, useState } from "react";
import useSWR from "swr";
import { fetcher } from "@/lib/api";
import { LANG_NAMES, LANGS, type Lang } from "@/lib/format";
import { type Key, readStored, useT, writeStored } from "@/lib/i18n";
import { DEMO_PIN } from "@/lib/i18n-help";
import type { JobCard } from "@/lib/types";

const SEEN = "hgh-welcome-seen";
const PENDING = "hgh-tour-pending";
const NOT_FOR_WELCOME = ["/p/", "/k/", "/r/", "/phone/", "/check"]; // the karigar's own pages: no welcome there

type StepId = "new" | "parchi" | "helpline" | "return" | "pay" | "verify";
type Step = { id: StepId; target: string; href: (jobId?: string) => string; jobIn?: string[] };

/** Each step sends the judge to a real screen and points at a real element (marked data-tour in the page). */
export const STEPS: Step[] = [
  { id: "new", target: '[data-tour="new-job"]', href: () => "/jobs/new" },
  { id: "parchi", target: '[data-tour="parchi-link"]', href: (j) => (j ? `/jobs/${j}` : "/jobs"), jobIn: ["issued", "confirmed"] },
  { id: "helpline", target: '[data-tour="helpline"]', href: () => "/demo" },
  { id: "return", target: '[data-tour="return-form"]', href: (j) => (j ? `/jobs/${j}/return` : "/jobs"), jobIn: ["confirmed", "issued"] },
  { id: "pay", target: '[data-tour="payments"]', href: (j) => (j ? `/jobs/${j}` : "/jobs"), jobIn: ["loss_checked", "settled", "paid"] },
  { id: "verify", target: '[data-tour="verify"]', href: () => "/ledger" },
];

const Ctx = createContext<{ openWelcome: () => void } | null>(null);

function useHelp() {
  const c = useContext(Ctx);
  if (!c) throw new Error("HelpButton must be used inside HelpProvider");
  return c;
}

export function HelpProvider({ children }: { children: React.ReactNode }) {
  const [welcome, setWelcome] = useState(false);
  return (
    <Ctx.Provider value={{ openWelcome: () => setWelcome(true) }}>
      {children}
      {/* The path is only known in the browser, so everything that reads it renders inside Suspense. */}
      <Suspense fallback={null}><HelpLayer welcome={welcome} setWelcome={setWelcome} /></Suspense>
    </Ctx.Provider>
  );
}

function HelpLayer({ welcome, setWelcome }: { welcome: boolean; setWelcome: (v: boolean) => void }) {
  const pathname = usePathname();
  const [tour, setTour] = useState(false);
  const loggedOut = pathname === "/login";

  useEffect(() => {
    const karigarPage = NOT_FOR_WELCOME.some((p) => pathname.startsWith(p));
    // Reading storage has to wait for the browser, so the overlay opens from an effect.
    /* eslint-disable react-hooks/set-state-in-effect */
    if (!karigarPage && !readStored(SEEN)) setWelcome(true);
    if (!loggedOut && !karigarPage && readStored(PENDING)) {
      writeStored(PENDING, "");
      setTour(true);
    }
    /* eslint-enable react-hooks/set-state-in-effect */
  }, [pathname, loggedOut, setWelcome]);

  const closeWelcome = () => {
    writeStored(SEEN, "1");
    setWelcome(false);
  };
  const startTour = () => {
    closeWelcome();
    if (loggedOut) writeStored(PENDING, "1"); // the tour needs the owner screens: it starts after the demo login
    else setTour(true);
  };

  return (
    <>
      {welcome && <Welcome onClose={closeWelcome} onTour={startTour} loggedOut={loggedOut} />}
      {tour && <Tour onExit={() => setTour(false)} />}
    </>
  );
}

export function HelpButton({ className = "" }: { className?: string }) {
  const { t } = useT();
  const { openWelcome } = useHelp();
  return (
    <button type="button" onClick={openWelcome} aria-label={t("help.open")} title={t("help.open")}
      className={`inline-flex size-11 items-center justify-center rounded-full border border-line-strong bg-card text-ink-soft hover:bg-white ${className}`}>
      <CircleHelp className="size-5" aria-hidden />
    </button>
  );
}

function useEscape(onEscape: () => void) {
  useEffect(() => {
    const h = (e: KeyboardEvent) => e.key === "Escape" && onEscape();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [onEscape]);
}

function Welcome({ onClose, onTour, loggedOut }: { onClose: () => void; onTour: () => void; loggedOut: boolean }) {
  const { t, lang, setLang } = useT();
  const [video, setVideo] = useState(false);
  const [failed, setFailed] = useState(false);
  const player = useRef<HTMLVideoElement>(null);
  const first = useRef<HTMLButtonElement>(null);
  useEscape(onClose);
  useEffect(() => first.current?.focus(), []);

  function watch() {
    setFailed(false);
    setVideo(true);
    // The click is the permission to play: nothing starts before it.
    requestAnimationFrame(() => player.current?.play().catch(() => {}));
  }

  return (
    <div className="fixed inset-0 z-[80] flex items-end justify-center bg-ink/60 p-0 sm:items-center sm:p-6" role="presentation">
      <div role="dialog" aria-modal="true" aria-labelledby="welcome-title"
        className="max-h-dvh w-full max-w-xl overflow-y-auto rounded-t-3xl border border-line bg-paper p-6 shadow-lift sm:rounded-3xl sm:p-8">
        <div className="flex items-start justify-between gap-4">
          <h2 id="welcome-title" className="font-display text-[1.5rem] font-semibold leading-tight">{t("welcome.title")}</h2>
          <button type="button" onClick={onClose} aria-label={t("common.close")}
            className="-m-2 inline-flex size-11 shrink-0 items-center justify-center rounded-full text-muted hover:bg-paper-deep">
            <X className="size-5" aria-hidden />
          </button>
        </div>
        <p className="mt-2 text-pretty text-[15px] leading-relaxed text-ink-soft">{t("welcome.sub")}</p>

        <fieldset className="mt-6">
          <legend className="text-sm font-semibold text-muted">{t("welcome.choose")}</legend>
          <div className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-4">
            {LANGS.map((l: Lang) => (
              <button key={l} type="button" lang={l} aria-pressed={lang === l} onClick={() => setLang(l)}
                className={`h-12 rounded-xl border text-base font-semibold ${lang === l ? "border-bahi bg-bahi text-white" : "border-line-strong bg-card text-ink hover:border-ink/40"}`}>
                {LANG_NAMES[l]}
              </button>
            ))}
          </div>
        </fieldset>

        {video ? (
          <div className="mt-6">
            {failed ? (
              <p className="rounded-xl bg-gold-soft p-4 text-[15px]" role="status">{t("welcome.no_video")}</p>
            ) : (
              <video ref={player} key={lang} className="aspect-video w-full rounded-xl bg-ink" controls playsInline preload="none"
                src={`/intro/intro-${lang}.mp4`} onError={() => setFailed(true)} />
            )}
            <div className="mt-4 flex flex-wrap gap-2">
              <button type="button" onClick={() => setVideo(false)} className="h-12 rounded-xl border border-line-strong bg-card px-4 font-semibold">{t("welcome.back")}</button>
              <button type="button" onClick={onTour} className="h-12 rounded-xl bg-bahi px-4 font-semibold text-white hover:bg-bahi-deep">{t("welcome.tour")}</button>
            </div>
          </div>
        ) : (
          <div className="mt-6 grid gap-2">
            <button ref={first} type="button" onClick={watch} className="h-12 rounded-xl bg-bahi px-4 font-semibold text-white hover:bg-bahi-deep">{t("welcome.watch")}</button>
            <button type="button" onClick={onTour} className="h-12 rounded-xl border border-line-strong bg-card px-4 font-semibold hover:border-ink/40">{t("welcome.tour")}</button>
            <button type="button" onClick={onClose} className="h-12 rounded-xl px-4 font-semibold text-muted hover:bg-paper-deep">{t("welcome.skip")}</button>
            <p className="mt-1 text-sm text-muted">{t("welcome.note")}</p>
            {loggedOut && <p className="text-sm text-muted">{t("login.demo_hint")}</p>}
          </div>
        )}
      </div>
    </div>
  );
}

type Box = { top: number; left: number; width: number; height: number };

function Tour({ onExit }: { onExit: () => void }) {
  const { t } = useT();
  const router = useRouter();
  const pathname = usePathname();
  const { data: jobs } = useSWR<JobCard[]>("/api/jobs", fetcher);
  const [i, setI] = useState(0);
  const [box, setBox] = useState<Box | null>(null);
  const next = useRef<HTMLButtonElement>(null);
  useEscape(onExit);

  const step = STEPS[i];
  const jobId = step.jobIn ? (jobs?.find((j) => step.jobIn!.includes(j.status)) ?? jobs?.[0])?.id : undefined;
  const wait = step.jobIn !== undefined && jobs === undefined; // the job list decides where this step goes
  const href = step.href(jobId);

  useEffect(() => {
    if (wait) return;
    if (pathname !== href) router.push(href);
  }, [wait, href, pathname, router]);

  // Follow the real element: it may appear after the page loads and moves when the page scrolls or resizes.
  useEffect(() => {
    if (wait || pathname !== href) return;
    let raf = 0;
    let scrolled = false;
    const started = performance.now();
    const loop = () => {
      const el = document.querySelector(step.target);
      if (el) {
        if (!scrolled) {
          scrolled = true;
          // On a phone the card takes the lower half, so the highlighted part goes to the top; on a wide screen it is centred.
          const behavior = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
          if (window.innerWidth < 768) window.scrollTo({ top: window.scrollY + el.getBoundingClientRect().top - 72, behavior });
          else el.scrollIntoView({ block: "center", behavior });
        }
        const r = el.getBoundingClientRect();
        setBox((b) => (b && Math.abs(b.top - r.top) < 1 && Math.abs(b.left - r.left) < 1 && Math.abs(b.width - r.width) < 1 && Math.abs(b.height - r.height) < 1
          ? b : { top: r.top, left: r.left, width: r.width, height: r.height }));
      } else if (performance.now() - started > 3000) {
        setBox(null); // the screen has no such part right now; the card still explains it
      }
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, [wait, href, pathname, step.target]);

  function go(n: number) {
    setBox(null);
    setI(n);
  }
  useEffect(() => next.current?.focus(), [i]);

  const key = (part: string) => `tour.${step.id}.${part}` as Key;
  const onTop = box ? box.top > window.innerHeight * 0.5 : false;
  const last = i === STEPS.length - 1;
  return (
    <>
      {box && (
        <div aria-hidden className="pointer-events-none fixed z-[70] rounded-2xl ring-2 ring-gold transition-all duration-200 ease-out"
          style={{ top: box.top - 8, left: box.left - 8, width: box.width + 16, height: box.height + 16, boxShadow: "0 0 0 9999px rgb(33 25 21 / 0.55)" }} />
      )}
      <div role="dialog" aria-label={t(key("title"))}
        className={`fixed inset-x-3 z-[75] mx-auto max-w-md rounded-2xl border border-line bg-paper p-5 shadow-lift ${onTop ? "top-3" : "bottom-3"}`}>
        <p className="text-sm font-semibold text-muted">{t("tour.step", { n: i + 1, total: STEPS.length })}</p>
        <h2 className="mt-1 font-display text-[1.25rem] font-semibold leading-tight">{t(key("title"))}</h2>
        <p className="mt-2 text-[15px] leading-relaxed">{t(key("what"))}</p>
        <p className="text-[15px] leading-relaxed text-ink-soft">{t(key("why"))}</p>
        <p className="mt-3 rounded-xl bg-gold-soft px-3 py-2 text-[15px]">
          <span className="font-semibold">{t("tour.try")}: </span>{t(key("try"), { pin: DEMO_PIN })}
        </p>
        {!box && !wait && <p className="mt-2 text-sm text-muted" role="status">{t("tour.missing")}</p>}
        <div className="mt-4 flex items-center justify-between gap-2">
          <button type="button" onClick={onExit} className="h-11 rounded-xl px-3 text-sm font-semibold text-muted hover:bg-paper-deep">{t("tour.exit")}</button>
          <div className="flex gap-2">
            <button type="button" onClick={() => go(i - 1)} disabled={i === 0}
              className="h-11 rounded-xl border border-line-strong bg-card px-4 font-semibold disabled:opacity-40">{t("tour.back")}</button>
            <button ref={next} type="button" onClick={() => (last ? onExit() : go(i + 1))}
              className="h-11 rounded-xl bg-bahi px-5 font-semibold text-white hover:bg-bahi-deep">{last ? t("tour.finish") : t("tour.next")}</button>
          </div>
        </div>
      </div>
    </>
  );
}
