"use client";

import { ArrowDownToLine, Check, ShieldCheck } from "lucide-react";
import { PublicShell } from "@/components/public/public-shell";
import { StartGuidedExperience } from "@/components/public/start-guided";
import { useT } from "@/lib/i18n";
import { SUBMISSION_COPY } from "@/lib/submission-copy";
import evidence from "@/public/evidence/submission.json";

export function WhyScreen() {
  const { lang } = useT();
  const c = SUBMISSION_COPY[lang];
  const verified = evidence.verification;
  return <PublicShell why>
    <header className="max-w-3xl"><p className="text-xs font-bold uppercase tracking-[0.16em] text-bahi">{c.why}</p><h1 className="mt-4 font-display text-4xl font-semibold leading-tight tracking-tight sm:text-5xl">{c.whyTitle}</h1><p className="mt-5 text-lg leading-relaxed text-ink-soft">{c.whyIntro}</p></header>
    <section aria-label={c.evidence} className="mt-10 grid gap-4 md:grid-cols-2">
      {c.cards.map(([title, description], i) => <article key={evidence.features[i].id} className="rounded-2xl border border-gold/30 bg-card p-5 sm:p-6">
        <div className="flex items-start gap-3"><span aria-hidden className="flex size-8 shrink-0 items-center justify-center rounded-full bg-gold-soft text-sm font-semibold text-bahi">{i + 1}</span><h2 className="font-display text-xl font-semibold leading-snug">{title}</h2></div>
        <p className="mt-3 text-sm leading-relaxed text-ink-soft">{description}</p>
        <details className="mt-4 border-t border-line pt-2"><summary className="min-h-11 cursor-pointer py-2 text-sm font-semibold text-bahi">{c.evidence}</summary><div lang="en" className="space-y-3 pb-2 font-mono text-xs leading-relaxed text-muted"><p className="break-words">{evidence.features[i].implementation}</p><p className="break-words">{evidence.features[i].tests}</p></div></details>
      </article>)}
    </section>
    <section className="mt-10 rounded-3xl border border-gold/40 bg-gold-soft/40 p-5 sm:p-7" aria-labelledby="verified-title">
      <div className="flex items-center gap-2"><ShieldCheck className="size-6 text-bahi" aria-hidden /><h2 id="verified-title" className="font-display text-2xl font-semibold">{c.proof}</h2></div>
      <p className="mt-3 max-w-3xl text-sm leading-relaxed text-ink-soft">{c.proofNote}</p>
      <dl className="mt-5 grid grid-cols-3 gap-3">{([[verified.backend, c.backend], [verified.frontendUnit, c.unit], [verified.browser, c.browser]] as const).map(([number, label]) => <div key={label} className="min-w-0 border-l-2 border-gold/60 pl-3"><dt className="text-xs leading-relaxed text-muted">{label}</dt><dd className="mt-1 font-display text-3xl font-semibold">{number}</dd></div>)}</dl>
      <p className="mt-5 text-xs text-muted">{c.facts}</p>
      <a href="/evidence/submission.json" download className="mt-3 inline-flex min-h-11 items-center gap-2 rounded-xl border border-bahi/30 bg-card px-4 py-2 text-sm font-semibold text-bahi"><ArrowDownToLine className="size-4" aria-hidden />{c.source}</a>
    </section>
    <section className="mt-10" aria-labelledby="boundary-title"><h2 id="boundary-title" className="font-display text-2xl font-semibold">{c.limits}</h2><div className="mt-4 space-y-5">
      {[[c.privacy, c.privacyBody], [c.ai, c.aiBody], [c.simulation, c.simulationBody]].map(([title, body]) => <article key={title} className="border-l-2 border-gold/40 pl-4"><h3 className="flex items-center gap-2 font-semibold"><Check className="size-4 shrink-0 text-bahi" aria-hidden />{title}</h3><p className="mt-2 max-w-4xl text-sm leading-relaxed text-ink-soft">{body}</p></article>)}
    </div></section>
    <div className="mt-10 border-t border-line pt-7"><StartGuidedExperience /></div>
  </PublicShell>;
}
