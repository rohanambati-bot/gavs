"use client";

import { BookOpenCheck, Fingerprint, Handshake } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { PublicShell } from "@/components/public/public-shell";
import { StartGuidedExperience } from "@/components/public/start-guided";
import { LANG_NAMES } from "@/lib/format";
import { useT } from "@/lib/i18n";
import evidence from "@/public/evidence/submission.json";
import { INTRO_MEDIA } from "@/lib/intro-media";
import { SUBMISSION_COPY } from "@/lib/submission-copy";
import { SUBMISSION_MEDIA } from "@/lib/submission-media";
import { useWindowLoaded } from "@/lib/window-load";

export function formatDuration(seconds: number) {
  const rounded = Math.round(seconds);
  return `${Math.floor(rounded / 60)}:${String(rounded % 60).padStart(2, "0")}`;
}

const SMALLER_VIDEO = {
  en: "Smaller video for slow connections",
  hi: "धीमे इंटरनेट के लिए छोटा वीडियो",
  kn: "ನಿಧಾನ ಇಂಟರ್ನೆಟ್‌ಗೆ ಚಿಕ್ಕ ವೀಡಿಯೊ",
  te: "నెమ్మది ఇంటర్నెట్ కోసం చిన్న వీడియో",
};

const FIRST_IMPRESSION = {
  en: ["WhatsApp simulator", "Keypad calls remember your language", "Both parties approve settlement"],
  hi: ["WhatsApp सिम्युलेटर", "कीपैड कॉल आपकी भाषा याद रखती है", "निपटारे के लिए दोनों की मंज़ूरी"],
  kn: ["WhatsApp ಸಿಮ್ಯುಲೇಟರ್", "ಕೀಪ್ಯಾಡ್ ಕರೆ ನಿಮ್ಮ ಭಾಷೆ ನೆನಪಿಡುತ್ತದೆ", "ಇತ್ಯರ್ಥಕ್ಕೆ ಇಬ್ಬರ ಒಪ್ಪಿಗೆ"],
  te: ["WhatsApp సిమ్యులేటర్", "కీప్యాడ్ కాల్ మీ భాషను గుర్తుంచుకుంటుంది", "సెటిల్‌మెంట్‌కు ఇద్దరి ఆమోదం"],
};

export function WelcomeScreen() {
  const { lang } = useT();
  const loaded = useWindowLoaded();
  const c = SUBMISSION_COPY[lang];
  const [kind, setKind] = useState("impact");
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  const fresh = SUBMISSION_MEDIA.filter((item) => item.lang === lang);
  const media = fresh.length ? fresh : INTRO_MEDIA.filter((item) => item.lang === lang);
  const selected = media.find((item) => item.id === kind) ?? media[0];
  const smaller = "lowBandwidthSrc" in selected ? selected.lowBandwidthSrc : undefined;
  return <PublicShell>
    <div className="grid items-start gap-8 lg:grid-cols-[1fr_1.1fr] lg:gap-12">
      <section className="pt-1 lg:pt-8">
        <p className="max-w-sm text-xs font-bold uppercase tracking-[0.16em] text-bahi">{c.eyebrow}</p>
        <h1 className="mt-4 max-w-xl font-display text-4xl font-semibold leading-[1.12] tracking-tight sm:text-5xl lg:text-6xl">{c.title}</h1>
        <p className="mt-5 max-w-xl border-l-2 border-gold/55 pl-4 text-lg leading-relaxed text-ink-soft motion-safe:animate-rise">{c.intro}</p>
        <p className="mt-4 max-w-xl font-display text-xl font-semibold leading-snug text-bahi">{c.principle}</p>
        <p className="mt-1 max-w-xl text-sm leading-relaxed text-ink-soft">{c.keypad}</p>
        <ul className="mt-4 flex flex-wrap gap-x-4 gap-y-2 text-sm font-semibold text-bahi">
          {FIRST_IMPRESSION[lang].map((item) => <li key={item} className="flex items-baseline gap-2">
            <span aria-hidden className="inline-block size-1.5 shrink-0 rounded-full bg-gold" />{item}
          </li>)}
        </ul>
        <div className="mt-6"><StartGuidedExperience allowExplore /></div>
        <p className="mt-3 max-w-md text-xs leading-relaxed text-muted">{c.access}</p>
        <Link href="/login" className="inline-flex min-h-11 items-center rounded-xl text-sm font-semibold text-muted underline underline-offset-4 hover:text-bahi">{c.skip}</Link>
      </section>
      <section aria-labelledby="intro-choice" className="min-w-0 rounded-3xl border border-gold/30 bg-card p-3 shadow-card sm:p-5">
        <h2 id="intro-choice" className="font-display text-xl font-semibold">{c.watch}</h2>
        <div role="group" aria-label={c.watch} className="mt-3 flex flex-wrap gap-2">
          {media.map((item, index) => <button key={item.id} type="button" aria-pressed={item.src === selected.src} onClick={() => setKind(item.id)} className={`min-h-12 flex-1 rounded-xl border px-3 py-2 text-sm font-semibold ${selected.src === item.src ? "border-bahi bg-bahi text-white" : "border-line-strong bg-paper text-ink"}`}>
            {index === 0 ? c.quick : c.full}<span className="mt-0.5 block text-xs font-normal">{formatDuration(item.durationSeconds)} · {c.ready}</span>
          </button>)}
        </div>
        {media.length === 1 && <p className="mt-2 text-xs text-muted">{c.unavailable}</p>}
        <div className="mt-3 overflow-hidden rounded-2xl bg-ink">
          <video key={selected.src} className={`w-full ${fresh.length ? "aspect-video" : "aspect-square max-h-[480px]"}`} controls playsInline preload="none" poster={loaded ? selected.poster : undefined} aria-label={`${c.watch} · ${formatDuration(selected.durationSeconds)}`} onError={() => setFailedSrc(selected.src)}>
            <source src={selected.src} type="video/mp4" />
            {loaded && <track kind="captions" src={selected.captions} srcLang={lang} label={LANG_NAMES[lang]} default />}
          </video>
        </div>
        <p className="mt-2 text-xs leading-relaxed text-muted">{c.captions}</p>
        {lang === "en" && kind === "walkthrough" && <p className="mt-2 text-sm text-ink-soft">
          The film cites the earlier 732-test run.{" "}
          <Link href="/why#evidence-title" className="font-semibold text-bahi underline">View evidence for {evidence.verification.total} passing tests.</Link>
        </p>}
        {smaller && <a className="mt-2 inline-flex min-h-11 items-center text-sm font-semibold text-bahi underline underline-offset-4" href={smaller} target="_blank" rel="noreferrer">{SMALLER_VIDEO[lang]}</a>}
        {failedSrc === selected.src && <p role="status" className="mt-2 rounded-xl bg-gold-soft p-3 text-sm">{c.error}</p>}
        <details key={`${selected.src}-transcript`} className="mt-3 border-t border-line pt-3"><summary className="min-h-11 cursor-pointer py-2 text-sm font-semibold text-bahi">{c.transcript}</summary><p className="max-h-64 overflow-y-auto whitespace-pre-line pb-3 text-sm leading-relaxed text-ink-soft" lang={lang}>{selected.transcript}</p></details>
        <p className="mt-1 border-t border-line pt-3 text-xs leading-relaxed text-muted">{c.simulationBody}</p>
      </section>
    </div>
    <section className="mt-12 grid gap-6 border-y border-gold/30 py-7 sm:grid-cols-3">
      {([[Handshake, c.human, c.humanBody], [BookOpenCheck, c.worker, c.workerBody], [Fingerprint, c.inspect, c.inspectBody]] as const).map(([Icon, title, body]) => <article key={title}><Icon className="size-6 text-gold" aria-hidden /><h2 className="mt-3 font-display text-lg font-semibold">{title}</h2><p className="mt-2 text-sm leading-relaxed text-ink-soft">{body}</p></article>)}
    </section>
  </PublicShell>;
}
