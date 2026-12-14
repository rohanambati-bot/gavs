"use client";

import { CircleHelp, Play } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { Suspense, createContext, useContext, useEffect, useRef, useState } from "react";
import useSWR from "swr";
import { toast } from "@/components/ui/toast";
import { WhyDifferentLink } from "@/components/public/public-shell";
import { fetcher } from "@/lib/api";
import { LANG_NAMES, LANGS, type Lang } from "@/lib/format";
import { type Key, readStored, useT, writeStored } from "@/lib/i18n";
import { DEMO_PIN } from "@/lib/i18n-help";
import type { JobCard } from "@/lib/types";

/** The guided tour: six real screens, each step pointing at a real element. */
const TOUR_READY = true;
const SEEN = "hgh-welcome-seen";
const PENDING = "hgh-tour-pending";
const NOT_FOR_WELCOME = ["/p/", "/k/", "/r/", "/phone/", "/check", "/welcome", "/why"]; // the karigar's own pages: no welcome there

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
  const { t } = useT();
  const router = useRouter();
  const pathname = usePathname();
  const [tour, setTour] = useState(false);
  const loggedOut = pathname === "/login";
  const excluded = NOT_FOR_WELCOME.some((p) => pathname.startsWith(p));
  const { data: health } = useSWR<{ demo: boolean }>("/api/health", fetcher);
  const demo = health?.demo === true;

  useEffect(() => {
    if (!demo) return;
    const karigarPage = NOT_FOR_WELCOME.some((p) => pathname.startsWith(p));
    // Reading storage has to wait for the browser, so the overlay opens from an effect.
    /* eslint-disable react-hooks/set-state-in-effect */
    if (!karigarPage && !readStored(SEEN)) setWelcome(true);
    if (!loggedOut && !karigarPage && readStored(PENDING)) {
      writeStored(PENDING, "");
      setTour(true);
    }
    /* eslint-enable react-hooks/set-state-in-effect */
  }, [demo, pathname, loggedOut, setWelcome]);

  const closeWelcome = () => {
    writeStored(SEEN, "1");
    setWelcome(false);
  };
  const startTour = () => {
    closeWelcome();
    if (!TOUR_READY) {
      toast(t("welcome.tour_soon"));
      return;
    }
    if (loggedOut) writeStored(PENDING, "1"); // the tour needs the owner screens: it starts after the demo login
    else setTour(true);
  };

  return (
    <>
      {welcome && !excluded && <Welcome onClose={closeWelcome} onTour={demo ? startTour : undefined}
        onJury={demo ? () => {
          closeWelcome();
          writeStored(PENDING, "");
          router.push(loggedOut ? "/welcome" : "/jury");
        } : undefined} showDemoHint={demo && loggedOut} />}
      {demo && tour && !excluded && <Tour onExit={() => setTour(false)} />}
    </>
  );
}

export function HelpButton({ className = "" }: { className?: string }) {
  const { t } = useT();
  const { openWelcome } = useHelp();
  const { data: health } = useSWR<{ demo: boolean }>("/api/health", fetcher);
  const label = t(health?.demo ? "help.open" : "help.intro");
  return (
    <button type="button" onClick={openWelcome} aria-label={label} title={label}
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

/** Languages that have a Full story video yet (the Quick intro exists in all four). */
const FULL_LANGS: Lang[] = ["en", "hi"];

/** The first screen a judge sees. Phone first: language, video, tour button and skip all fit in 375x667 without scrolling. */
function Welcome({ onClose, onTour, onJury, showDemoHint }: { onClose: () => void; onTour?: () => void; onJury?: () => void; showDemoHint: boolean }) {
  const { t, lang, setLang } = useT();
  const [started, setStarted] = useState(false);
  const [failed, setFailed] = useState(false);
  const [kind, setKind] = useState<"quick" | "full">("quick");
  const [cue, setCue] = useState("");
  const player = useRef<HTMLVideoElement>(null);
  const first = useRef<HTMLButtonElement>(null);
  useEscape(onClose);
  useEffect(() => first.current?.focus(), []);

  function play() {
    setFailed(false);
    // The tap is the permission to play: nothing starts before it.
    const v = player.current;
    v?.play().catch(() => setFailed(true));
    // A source that 404s can fail before this page's handlers are attached: look again a moment after the tap.
    window.setTimeout(() => { if (v && v.readyState === 0 && (v.networkState === v.NETWORK_NO_SOURCE || v.error)) setFailed(true); }, 1200);
  }
  function pick(l: Lang) {
    setStarted(false);
    setCue("");
    setFailed(false);
    setLang(l);
  }
  const full = kind === "full" && FULL_LANGS.includes(lang);
  const src = `/intro/${full ? "full" : "quick"}-${lang}`;

  return (
    <div className="fixed inset-0 z-[80] flex items-end justify-center bg-ink/60 sm:items-center sm:p-6" role="presentation">
      <div role="dialog" aria-modal="true" aria-labelledby="welcome-title"
        className="max-h-dvh w-full max-w-md overflow-y-auto rounded-t-3xl border border-line bg-paper p-4 shadow-lift sm:rounded-3xl sm:p-6">
        <h2 id="welcome-title" className="sr-only">{t("welcome.title")}</h2>
        <div role="group" aria-label={t("welcome.choose")} className="grid grid-cols-4 gap-2">
          {LANGS.map((l: Lang, n) => (
            <button key={l} ref={n === 0 ? first : undefined} type="button" lang={l} aria-pressed={lang === l} onClick={() => pick(l)}
              className={`h-11 rounded-xl border text-[15px] font-semibold ${lang === l ? "border-bahi bg-bahi text-white" : "border-line-strong bg-card text-ink hover:border-ink/40"}`}>
              {LANG_NAMES[l]}
            </button>
          ))}
        </div>

        <div className="relative mt-3 aspect-square w-full overflow-hidden rounded-2xl bg-ink">
          <video ref={player} key={src} className="size-full object-cover" controls playsInline preload="metadata"
            poster={`${src}.jpg`} aria-label={t("welcome.play")} onPlay={() => setStarted(true)} onEnded={() => setStarted(false)}
            onError={() => setFailed(true)}>
            <source src={`${src}.mp4`} type="video/mp4" />
            <source src={`${src}.webm`} type="video/webm" onError={() => setFailed(true)} />
            <track kind="subtitles" src={`${src}.vtt`} srcLang={lang} label={LANG_NAMES[lang]} default
              onLoad={(e) => {
                // The page draws the subtitle itself, above the player's own controls, so the two never overlap.
                const tt = (e.currentTarget as HTMLTrackElement).track;
                tt.mode = "hidden";
                tt.oncuechange = () => setCue(Array.from(tt.activeCues ?? []).map((c) => (c as VTTCue).text).join(" "));
              }} />
          </video>
          {started && cue && (
            <p aria-live="polite" lang={lang}
              className="pointer-events-none absolute inset-x-3 bottom-14 rounded-lg bg-ink/75 px-3 py-1.5 text-center text-[15px] font-medium leading-snug text-white">
              {cue}
            </p>
          )}
          {!started && (
            <button type="button" onClick={play} aria-label={t("welcome.play")}
              className="absolute inset-0 flex items-center justify-center bg-ink/10 hover:bg-ink/20">
              <span className="flex size-20 items-center justify-center rounded-full bg-bahi text-white shadow-lift">
                <Play className="ml-1 size-9 fill-current" aria-hidden />
              </span>
            </button>
          )}
          {!started && onJury && <p className="pointer-events-none absolute inset-x-3 top-3 rounded-xl bg-paper/95 px-3 py-2 text-center text-xs font-semibold leading-relaxed text-ink">
            {t("jury.chat")} · {t("jury.keypad")}<br />{t("jury.trust")} · {t("jury.ledger")}
          </p>}
          {failed && <p role="status" className="absolute inset-x-3 bottom-3 rounded-xl bg-paper p-3 text-center text-sm">{t("welcome.no_video")}</p>}
        </div>

        <div role="group" aria-label={t("welcome.play")} className="mt-2 grid grid-cols-3 gap-2">
          {(["quick", "full"] as const).map((k) => {
            const off = k === "full" && !FULL_LANGS.includes(lang);
            return (
              <button key={k} type="button" disabled={off} aria-pressed={full ? k === "full" : k === "quick"}
                onClick={() => { setKind(k); setStarted(false); setFailed(false); }}
                className={`h-9 rounded-lg border text-sm font-semibold disabled:opacity-40 ${(full ? k === "full" : k === "quick") ? "border-bahi bg-bahi/10 text-bahi" : "border-line-strong bg-card text-ink"}`}>
                {t(k === "quick" ? "welcome.quick" : "welcome.full")}
              </button>
            );
          })}
          <WhyDifferentLink className="!min-h-9 !rounded-lg !px-1 !text-xs [&>svg]:hidden" />
        </div>

        <div className="mt-3 grid gap-1">
          {onTour && <button type="button" onClick={onTour} className="h-12 rounded-xl bg-bahi px-4 font-semibold text-white hover:bg-bahi-deep">{t("welcome.start_tour")}</button>}
          <div className={onJury ? "grid grid-cols-2 gap-1" : "grid"}>
            <button type="button" onClick={onClose} className="h-11 rounded-xl px-2 text-sm font-semibold text-muted hover:bg-paper-deep">{t("welcome.skip_app")}</button>
            {onJury && <button type="button" onClick={onJury} className="h-11 rounded-xl border border-bahi/30 px-2 text-sm font-semibold leading-tight text-bahi hover:bg-paper-deep">{t("jury.open")}</button>}
          </div>
        </div>
        {showDemoHint && <p className="mt-1 text-center text-sm text-muted">{t("login.demo_hint")}</p>}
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
