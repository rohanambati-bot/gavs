"use client";

import {
  ArrowDown, ArrowDownToLine, ArrowLeft, ArrowRight, AudioLines, BookOpenCheck,
  ChevronDown, ExternalLink, KeyRound, Languages, MessageCircle, Scale, ShieldCheck, Store,
  UserRound, XCircle,
} from "lucide-react";
import Image from "next/image";
import Link from "next/link";
import { useRef, useState } from "react";
import { PublicShell } from "@/components/public/public-shell";
import { StartGuidedExperience } from "@/components/public/start-guided";
import { useT } from "@/lib/i18n";
import { SUBMISSION_COPY } from "@/lib/submission-copy";
import { WHY_STORY } from "@/lib/why-story-copy";
import evidence from "@/public/evidence/submission.json";

const CHAPTERS = [
  { icon: MessageCircle, frames: [["whatsapp", 434, 546]] },
  { icon: KeyRound, frames: [["keypad", 422, 940]] },
  { icon: Languages, frames: [["telugu", 422, 940]] },
  { icon: XCircle, frames: [["blocked", 560, 66], ["revised", 637, 235], ["approved", 455, 47]] },
  { icon: AudioLines, frames: [["readback", 422, 364], ["date-pending", 902, 165]] },
  { icon: Scale, frames: [["gold", 902, 302]] },
  { icon: BookOpenCheck, frames: [["receipt", 586, 318], ["verified", 432, 67]] },
] as const;

export function WhyScreen() {
  const { lang } = useT();
  const c = SUBMISSION_COPY[lang];
  const story = WHY_STORY[lang];
  const [chapter, setChapter] = useState(0);
  const [frame, setFrame] = useState(0);
  const chapterHeading = useRef<HTMLHeadingElement>(null);
  const scene = story.scenes[chapter];
  const [image, width, height] = CHAPTERS[chapter].frames[frame];
  const src = `/evidence/story/${image}.webp`;
  const verified = evidence.verification;

  function goToChapter(index: number, focusHeading = false) {
    setChapter(index);
    setFrame(0);
    if (focusHeading) window.requestAnimationFrame(() => chapterHeading.current?.focus());
  }

  return <PublicShell why>
    <header className="relative isolate overflow-hidden rounded-[1.75rem] bg-bahi-deep text-paper shadow-lift sm:rounded-[2rem]">
      <div aria-hidden className="pointer-events-none absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_top_right,#9b2b22,transparent_62%),linear-gradient(120deg,#5e100d_22%,#6a120f)]" />
      <div aria-hidden className="pointer-events-none absolute inset-2 -z-10 rounded-[1.4rem] border border-[#d5a857]/30 sm:inset-3 sm:rounded-[1.55rem]" />
      <div className="grid items-center gap-8 p-6 sm:p-10 lg:grid-cols-[1.3fr_0.7fr] lg:gap-12 lg:p-14">
        <div>
          <p className="text-xs font-bold uppercase text-[#f1cc81]">{c.why}</p>
          <h1 className="mt-3 max-w-2xl text-balance font-display text-4xl font-semibold leading-[1.09] sm:text-5xl lg:text-6xl">{story.title}</h1>
          <p className="mt-5 max-w-xl text-pretty text-base leading-relaxed text-paper/90 sm:text-lg">{story.intro}</p>
          <p className="mt-4 max-w-xl font-display text-xl font-semibold leading-snug text-[#ffe8b4]">{c.principle}</p>
          <p className="mt-1 max-w-xl text-sm leading-relaxed text-paper/90">{c.keypad}</p>
          <a href="#story-chapters" className="mt-6 inline-flex min-h-11 items-center gap-2 rounded-full border border-[#f1cc81]/55 px-4 py-2 text-sm font-semibold text-[#ffe8b4] hover:bg-white/10">
            {story.explore}<ArrowDown className="size-4 shrink-0" aria-hidden />
          </a>
        </div>
        <dl className="grid gap-px overflow-hidden rounded-2xl border border-[#f1cc81]/35 bg-[#f1cc81]/30 sm:grid-cols-2 lg:grid-cols-1">
          {([[Store, story.jeweller, story.jewellerView], [UserRound, story.karigar, story.karigarView]] as const).map(([Icon, title, body]) => (
            <div key={title} className="flex gap-3 bg-[#711610] p-4 sm:p-5">
              <Icon aria-hidden className="mt-0.5 size-5 shrink-0 text-[#f1cc81]" />
              <div><dt className="font-display text-lg font-semibold">{title}</dt><dd className="mt-1 text-sm leading-relaxed text-paper/90">{body}</dd></div>
            </div>
          ))}
        </dl>
      </div>
    </header>

    <section id="story-chapters" aria-labelledby="story-chapters-title" className="mt-8 scroll-mt-4 sm:mt-12">
      <div className="grid gap-4 lg:grid-cols-[14rem_minmax(0,1fr)] lg:items-start lg:gap-6 xl:grid-cols-[16rem_minmax(0,1fr)]">
        <div className="min-w-0 lg:sticky lg:top-4">
          <h2 id="story-chapters-title" className="mb-3 font-display text-xl font-semibold text-bahi">{story.chapters}</h2>
          <select
            aria-labelledby="story-chapters-title"
            value={chapter}
            onChange={(event) => goToChapter(Number(event.target.value))}
            className="min-h-12 w-full rounded-xl border border-line-strong bg-card px-3 py-2 text-sm font-semibold lg:hidden"
          >
            {story.scenes.map(({ label }, index) => <option key={label} value={index}>{index + 1}. {label}</option>)}
          </select>
          <nav aria-labelledby="story-chapters-title" className="hidden lg:block">
            <ol className="space-y-1">
              {story.scenes.map(({ label }, index) => {
                const Icon = CHAPTERS[index].icon;
                const active = index === chapter;
                return <li key={label}><button
                  type="button"
                  onClick={() => goToChapter(index)}
                  aria-current={active ? "step" : undefined}
                  aria-controls="story-chapter"
                  className={`flex min-h-12 w-full items-center gap-3 rounded-xl border px-3 py-2 text-left text-sm font-semibold transition-colors motion-reduce:transition-none ${active ? "border-bahi bg-bahi text-white shadow-card" : "border-transparent text-ink-soft hover:border-gold/35 hover:bg-gold-soft/50"}`}
                >
                  <Icon className={`size-4 shrink-0 ${active ? "text-[#f1cc81]" : "text-gold"}`} aria-hidden />
                  {label}
                </button></li>;
              })}
            </ol>
          </nav>
        </div>

        <article id="story-chapter" aria-labelledby="chapter-title" className="min-w-0 overflow-hidden rounded-2xl border border-line-strong bg-card shadow-card sm:rounded-3xl">
          <div className="flex flex-col gap-5 p-4 sm:p-6 md:grid md:grid-cols-[1fr_1.06fr] md:items-start lg:grid-cols-[1fr_1.05fr] xl:gap-6 xl:p-7">
            <div className="min-w-0">
              <p className="flex items-center gap-2 text-xs font-bold text-bahi">
                <span className="num rounded-full border border-gold/35 bg-gold-soft px-2 py-1" aria-label={`${chapter + 1} / ${CHAPTERS.length}`}>{chapter + 1} / {CHAPTERS.length}</span>
                {scene.label}
              </p>
              <div aria-live="polite">
                <h3 id="chapter-title" tabIndex={-1} ref={chapterHeading} className="mt-3 scroll-mt-6 text-balance font-display text-2xl font-semibold leading-tight sm:text-3xl">{scene.title}</h3>
                <p className="mt-3 text-pretty text-sm leading-relaxed text-ink-soft sm:text-base">{scene.body}</p>
              </div>
              <div className="mt-5 space-y-3 border-t border-line pt-4">
                <p className="max-w-sm text-sm leading-relaxed text-muted">{story.tryNote}</p>
                <StartGuidedExperience />
                {chapter === 6 && <Link href="/check?code=3DEF-33F7" className="inline-flex min-h-11 items-center gap-2 text-sm font-semibold text-bahi underline underline-offset-4">
                  {story.sample}<ArrowRight className="size-4 shrink-0" aria-hidden />
                </Link>}
              </div>
            </div>

            <figure className="min-w-0 overflow-hidden rounded-xl border border-gold/30 bg-paper">
              <div className="flex flex-wrap items-center justify-between gap-x-3 border-b border-gold/25 bg-gold-soft/45 px-3 py-1">
                <span className="text-xs font-semibold text-ink-soft">{story.captured}</span>
                <a href={src} target="_blank" rel="noreferrer" className="inline-flex min-h-11 items-center gap-1.5 text-xs font-semibold text-bahi underline-offset-4 hover:underline">
                  {story.openCapture}<ExternalLink aria-hidden className="size-3 shrink-0" />
                </a>
              </div>
              <div className="ruled flex min-h-36 items-center justify-center bg-paper-deep/55 px-3 py-4 sm:min-h-52">
                <Image key={src} src={src} alt="" width={width} height={height} unoptimized loading="eager" className="h-auto max-h-80 w-auto max-w-full rounded-lg border border-line-strong bg-card object-contain shadow-card motion-safe:animate-rise" />
              </div>
              {scene.frames.length > 1 && <div role="group" aria-label={story.captured} className="flex flex-wrap gap-1.5 border-t border-line px-3 pt-3">
                {scene.frames.map(([label], index) => <button key={label} type="button" aria-pressed={frame === index} onClick={() => setFrame(index)} className={`min-h-11 rounded-lg border px-2.5 py-1 text-left text-xs font-semibold ${frame === index ? "border-bahi bg-bahi text-white" : "border-line-strong bg-card text-ink-soft hover:border-gold"}`}>{label}</button>)}
              </div>}
              <figcaption aria-live="polite" className="min-h-16 px-3 py-3 text-xs leading-relaxed text-ink-soft">{scene.frames[frame][1]}</figcaption>
            </figure>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-x-4 border-t border-line bg-paper/65 px-4 py-2 sm:px-6">
            <button type="button" onClick={() => goToChapter(chapter - 1, true)} disabled={chapter === 0} className="inline-flex min-h-11 items-center gap-2 rounded-lg px-2 text-sm font-semibold text-bahi hover:bg-gold-soft disabled:cursor-default disabled:text-muted disabled:hover:bg-transparent">
              <ArrowLeft className="size-4 shrink-0" aria-hidden />{story.back}
            </button>
            <button type="button" onClick={() => goToChapter(chapter + 1, true)} disabled={chapter === CHAPTERS.length - 1} className="inline-flex min-h-11 items-center gap-2 rounded-lg px-2 text-sm font-semibold text-bahi hover:bg-gold-soft disabled:cursor-default disabled:text-muted disabled:hover:bg-transparent">
              {story.next}<ArrowRight className="size-4 shrink-0" aria-hidden />
            </button>
          </div>
        </article>
      </div>
    </section>

    <section aria-labelledby="evidence-title" className="mt-10 grid gap-6 rounded-2xl border border-gold/35 bg-card p-5 sm:p-7 lg:mt-12 lg:grid-cols-[1.1fr_0.9fr] lg:gap-9">
      <div>
        <h2 id="evidence-title" className="font-display text-2xl font-semibold">{c.evidence}</h2>
        <p className="mt-2 text-sm leading-relaxed text-muted">{c.facts}</p>
        <div className="mt-4 divide-y divide-line border-y border-line">
          {c.cards.map(([title, description], index) => <details key={evidence.features[index].id} className="group">
            <summary className="flex min-h-12 cursor-pointer list-none items-center justify-between gap-3 py-2 text-sm font-semibold text-bahi">
              {title}<ChevronDown aria-hidden className="size-4 shrink-0 transition-transform group-open:rotate-180 motion-reduce:transition-none" />
            </summary>
            <p className="pb-2 text-sm leading-relaxed text-ink-soft">{description}</p>
            <div lang="en" className="space-y-2 pb-3 font-mono text-xs leading-relaxed break-all text-muted">
              <p>{evidence.features[index].implementation}</p><p>{evidence.features[index].tests}</p>
            </div>
          </details>)}
        </div>
      </div>
      <div className="min-w-0 rounded-xl border border-gold/30 bg-gold-soft/45 p-4 sm:p-5">
        <div className="flex items-center gap-2"><ShieldCheck className="size-5 shrink-0 text-bahi" aria-hidden /><h3 className="font-display text-xl font-semibold">{c.proof}</h3></div>
        <p className="mt-3 text-sm leading-relaxed text-ink-soft">{c.proofNote}</p>
        <dl className="mt-5 grid grid-cols-3 gap-2 sm:gap-3">
          {([[verified.backend, c.backend], [verified.frontendUnit, c.unit], [verified.browser, c.browser]] as const).map(([number, label]) => <div key={label} className="flex min-w-0 flex-col-reverse justify-end gap-1 border-l-2 border-gold/55 pl-2 sm:pl-3">
            <dt className="text-xs leading-relaxed break-words text-muted">{label}</dt><dd className="num font-display text-2xl font-semibold sm:text-3xl">{number}</dd>
          </div>)}
        </dl>
        <a href="/evidence/submission.json" download className="mt-5 inline-flex min-h-11 items-center gap-2 rounded-xl border border-bahi/30 bg-card px-3 py-2 text-sm font-semibold text-bahi hover:border-bahi">
          <ArrowDownToLine className="size-4 shrink-0" aria-hidden />{c.source}
        </a>
      </div>
    </section>

    <section className="mt-9 border-t border-gold/30 pt-6" aria-labelledby="boundary-title">
      <h2 id="boundary-title" className="font-display text-2xl font-semibold">{c.limits}</h2>
      <div className="mt-4 grid gap-5 sm:grid-cols-3">
        {[[c.privacy, c.privacyBody], [c.ai, c.aiBody], [c.simulation, c.simulationBody]].map(([title, body]) => <article key={title} className="border-l-2 border-gold/40 pl-3">
          <h3 className="font-semibold">{title}</h3><p className="mt-2 text-sm leading-relaxed text-ink-soft">{body}</p>
        </article>)}
      </div>
    </section>
  </PublicShell>;
}
