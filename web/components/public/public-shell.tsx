"use client";

import Link from "next/link";
import { ArrowLeft, Sparkles } from "lucide-react";
import type { ReactNode } from "react";
import { BrandMark } from "@/components/brand";
import { LANG_NAMES, LANGS, type Lang } from "@/lib/format";
import { useT } from "@/lib/i18n";
import { SUBMISSION_COPY } from "@/lib/submission-copy";
import { useWindowLoaded } from "@/lib/window-load";

export function WhyDifferentLink({ compact = false, className = "" }: { compact?: boolean; className?: string }) {
  const { lang } = useT();
  const label = SUBMISSION_COPY[lang].why;
  return <Link href="/why" aria-label={label} title={label} className={`inline-flex min-h-11 shrink-0 items-center justify-center gap-2 rounded-full border border-gold/50 bg-gold-soft/50 px-3 text-sm font-semibold text-bahi hover:bg-gold-soft ${className}`}>
    <Sparkles className="size-4 shrink-0" aria-hidden />
    <span className={compact ? "sr-only" : ""}>{label}</span>
  </Link>;
}

export function PublicShell({ children, why = false }: { children: ReactNode; why?: boolean }) {
  const { lang, setLang } = useT();
  const loaded = useWindowLoaded();
  const c = SUBMISSION_COPY[lang];
  return <div className="min-h-dvh bg-paper">
    <a href="#public-main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-xl focus:bg-card focus:p-3">{c.home}</a>
    <header className="border-b border-gold/25 bg-paper/95">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-4 sm:px-6">
        <Link href="/welcome" className="flex items-center gap-2.5" aria-label="Har Gram Hisab">
          <BrandMark size={40} /><span className="font-display text-sm font-semibold tracking-widest sm:text-base">HAR GRAM HISAB</span>
        </Link>
        <nav aria-label={c.home} className="flex flex-wrap items-center gap-2">
          {why ? <Link href="/welcome" className="inline-flex min-h-11 items-center gap-2 rounded-full border border-line-strong px-3 text-sm font-semibold"><ArrowLeft className="size-4" aria-hidden />{c.home}</Link> : <WhyDifferentLink />}
          <label><span className="sr-only">{c.language}</span><select value={lang} onChange={(e) => setLang(e.target.value as Lang)} className="h-11 max-w-36 rounded-full border border-line-strong bg-card px-3 text-sm font-semibold"
            style={loaded ? undefined : { fontFamily: "system-ui, sans-serif" }}>
            {LANGS.map((l) => <option key={l} value={l} lang={l}>{LANG_NAMES[l]}</option>)}
          </select></label>
        </nav>
      </div>
    </header>
    <main id="public-main" className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-12">{children}</main>
    <footer className="border-t border-gold/25 px-4 py-6"><div className="mx-auto max-w-6xl text-sm text-muted sm:px-2">Har Gram Hisab</div></footer>
  </div>;
}
