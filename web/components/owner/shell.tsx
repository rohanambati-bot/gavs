"use client";

import { RoleSwitch } from "@/components/role-switch";
import { BookOpenCheck, ChevronDown, Clock3, FlaskConical, Home, Layers, Plus, Settings, Users } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { Suspense, useState } from "react";
import { useSWRConfig } from "swr";
import { BrandMark } from "@/components/brand";
import { WhyDifferentLink } from "@/components/public/public-shell";
import { HelpButton } from "@/components/help/help";
import { LANG_NAMES, LANGS, type Lang } from "@/lib/format";
import { DemoRibbon, Skeleton } from "@/components/ui/primitives";
import { OfflineBanner } from "@/components/owner/offline-banner";
import { api } from "@/lib/api";
import { useOwnerLive, useRequireLogin, useToday } from "@/lib/hooks";
import type { Key } from "@/lib/i18n";
import { useT } from "@/lib/i18n";

const NAV: { href: string; tkey: Key; icon: typeof Home; exact?: boolean }[] = [
  { href: "/", tkey: "nav.today", icon: Home, exact: true },
  { href: "/jobs", tkey: "nav.jobs", icon: Layers },
  { href: "/karigars", tkey: "nav.karigars", icon: Users },
  { href: "/ledger", tkey: "nav.ledger", icon: BookOpenCheck },
];

function active(path: string, href: string, exact?: boolean) {
  if (exact) return path === href;
  return path === href || (path.startsWith(href + "/") && !path.startsWith("/jobs/new"));
}

const SHORT: Record<Lang, string> = { en: "EN", hi: "हि", kn: "ಕ", te: "తె" };

export function LangToggle({ className = "", compact = false }: { className?: string; compact?: boolean }) {
  const { t, lang, setLang } = useT();
  if (compact) {
    // On a phone the shop name needs the room: a round button with the language's first letter, same native picker.
    return (
      <label className={`relative inline-flex size-11 items-center justify-center rounded-full border border-line-strong bg-card text-sm font-bold text-ink-soft ${className}`}>
        <span aria-hidden lang={lang}>{SHORT[lang]}</span>
        <span className="sr-only">{t("lang.label")}</span>
        <select value={lang} onChange={(e) => setLang(e.target.value as Lang)} className="absolute inset-0 cursor-pointer opacity-0">
          {LANGS.map((l) => <option key={l} value={l} lang={l}>{LANG_NAMES[l]}</option>)}
        </select>
      </label>
    );
  }
  return (
    <label className={`relative inline-flex ${className}`}>
      <span className="sr-only">{t("lang.label")}</span>
      <select value={lang} onChange={(e) => setLang(e.target.value as Lang)}
        className="h-11 cursor-pointer appearance-none rounded-full border border-line-strong bg-card pl-4 pr-9 text-sm font-semibold text-ink-soft hover:bg-white">
        {LANGS.map((l) => <option key={l} value={l} lang={l}>{LANG_NAMES[l]}</option>)}
      </select>
      <ChevronDown className="pointer-events-none absolute right-3 top-1/2 size-4 -translate-y-1/2 text-muted" aria-hidden />
    </label>
  );
}

/** Language switcher plus the "?" that reopens the welcome screen. */
export function HeaderTools({ compact = false }: { compact?: boolean }) {
  return <div className="flex items-center gap-2"><WhyDifferentLink compact={compact} className={compact ? "" : "[&>span]:hidden sm:[&>span]:inline"} /><LangToggle compact={compact} /><HelpButton /></div>;
}

/** When the demo clock has been moved, every screen says so, with a way back to real time. */
function DemoClockChip() {
  const { t } = useT();
  const { data } = useToday();
  const { mutate } = useSWRConfig();
  const [busy, setBusy] = useState(false);
  const off = data?.clock_offset_s ?? 0;
  if (Math.abs(off) < 60) return null;
  const abs = Math.abs(off);
  const amount = abs >= 86_400 ? t("time.days", { n: Math.round((abs / 86_400) * 10) / 10 }) : t("time.hours", { n: Math.max(Math.round(abs / 3600), 1) });
  async function reset() {
    setBusy(true);
    try {
      await api("/api/demo/clock/reset", { method: "POST" });
      await mutate(() => true);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="no-print mb-4 flex justify-end">
      <p role="status" className="inline-flex items-center gap-2 rounded-full border border-gold/40 bg-gold-soft px-3 py-1 text-xs font-semibold text-ink">
        <Clock3 className="size-3.5 text-gold" aria-hidden /> {t("demo.clock_ahead", { offset: amount })}
        <button type="button" onClick={reset} disabled={busy} className="rounded-full px-1.5 font-bold text-bahi underline-offset-2 hover:underline disabled:opacity-60">
          {t("demo.clock_reset")}
        </button>
      </p>
    </div>
  );
}

function LiveDot({ connected }: { connected: boolean }) {
  const { t } = useT();
  return (
    <span className="hidden items-center gap-1.5 text-xs font-semibold text-muted sm:inline-flex" aria-live="polite">
      <span className={`size-2 rounded-full ${connected ? "bg-ok animate-pulse-soft" : "bg-faint"}`} aria-hidden />
      {connected ? t("common.live") : t("common.offline")}
    </span>
  );
}

export function OwnerShell({ children }: { children: ReactNode }) {
  const me = useRequireLogin();
  const connected = useOwnerLive(Boolean(me.data));
  const { t, lang } = useT();

  // The page renders alongside the shell while the session loads, so its own data fetches start at once.
  const shopName = !me.data ? <Skeleton className="inline-block h-4 w-28 align-middle" />
    : lang === "hi" && me.data.name_local ? me.data.name_local : me.data.name;
  const demo = Boolean(me.data?.demo);

  return (
    <div className="min-h-dvh md:flex">
      {/* Desktop rail */}
      <aside className="no-print sticky top-0 hidden h-dvh w-60 shrink-0 flex-col border-r border-line bg-paper-deep/40 px-4 py-5 md:flex">
        <Link href="/" className="mb-7 flex items-center gap-2.5 px-2">
          <BrandMark />
          <div className="leading-tight">
            <div className="font-display text-[16px] font-semibold">Har Gram Hisab</div>
            <div className="text-xs text-muted">{shopName}</div>
            {me.data?.staff_name && <div className="text-xs text-muted">{me.data.staff_name}</div>}
          </div>
        </Link>
        <Link href="/jobs/new"
          className="mb-5 flex h-12 items-center justify-center gap-2 rounded-xl bg-bahi font-semibold text-white shadow-[inset_0_-2px_0_rgb(0_0_0/0.18)] hover:bg-bahi-deep">
          <Plus className="size-5" aria-hidden /> {t("nav.new")}
        </Link>
        {/* The active link depends on the URL, so it renders in the browser (inside Suspense). */}
        <Suspense fallback={<RailNav demo={demo} path={null} />}><LiveRailNav demo={demo} /></Suspense>
        <div className="mt-auto space-y-3 px-1">
          <WhyDifferentLink className="w-full" />
          {demo && <DemoRibbon label={t("common.simulated")} />}
          <div className="flex items-center justify-between">
            <LiveDot connected={connected} />
            <LangToggle compact /><HelpButton />
          </div>
        </div>
      </aside>

      <div className="min-w-0 flex-1">
        {/* Phone header */}
        <header className="no-print sticky top-0 z-30 flex items-center justify-between gap-3 border-b border-line bg-paper/90 px-4 py-3 backdrop-blur md:hidden">
          <Link href="/" className="flex min-w-0 items-center gap-2.5">
            <BrandMark size={30} />
            <span className="truncate font-display text-[16px] font-semibold">{me.data ? shopName : "Har Gram Hisab"}</span>
          </Link>
          <div className="flex items-center gap-2">
            {demo && (
              <Link href="/demo" aria-label={t("nav.demo")} className="rounded-full p-2 text-gold hover:bg-gold-soft">
                <FlaskConical className="size-5" />
              </Link>
            )}
            <HeaderTools compact />
          </div>
        </header>
        {demo && <RoleSwitch current="owner" />}
        <OfflineBanner />
        <main className="mx-auto w-full max-w-6xl px-4 pb-32 pt-5 sm:px-6 md:pb-12 md:pt-8">
          {demo && <DemoClockChip />}
          {children}
        </main>
      </div>

      {/* Phone tab bar */}
      <nav aria-label={t("nav.main")}
        data-tour-owner-nav className="no-print fixed inset-x-0 bottom-0 z-40 border-t border-line bg-card/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden">
        <Suspense fallback={<TabBar path={null} />}><LiveTabBar /></Suspense>
      </nav>
    </div>
  );
}

function RailNav({ demo, path }: { demo: boolean; path: string | null }) {
  const { t } = useT();
  const items = [...NAV, { href: "/settings", tkey: "nav.settings" as Key, icon: Settings },
    ...(demo ? [{ href: "/jury", tkey: "jury.label" as Key, icon: BookOpenCheck }, { href: "/demo", tkey: "nav.demo" as Key, icon: FlaskConical }] : [])];
  return (
    <nav className="flex flex-col gap-1" aria-label={t("nav.main")}>
      {items.map((n) => {
        const on = path !== null && active(path, n.href, "exact" in n ? n.exact : false);
        return (
          <Link key={n.href} href={n.href} aria-current={on ? "page" : undefined}
            className={`flex h-11 items-center gap-3 rounded-xl px-3 text-[15px] font-semibold transition ${on ? "bg-card text-bahi shadow-card" : "text-ink-soft hover:bg-card/70"}`}>
            <n.icon className="size-[18px]" aria-hidden /> {t(n.tkey)}
          </Link>
        );
      })}
    </nav>
  );
}

function LiveRailNav({ demo }: { demo: boolean }) {
  return <RailNav demo={demo} path={usePathname()} />;
}

function TabBar({ path }: { path: string | null }) {
  const { t } = useT();
  const on = (n: (typeof NAV)[number]) => path !== null && active(path, n.href, n.exact);
  return (
    <div className="relative mx-auto grid max-w-md grid-cols-5 items-end">
      {NAV.slice(0, 2).map((n) => <Tab key={n.href} href={n.href} icon={n.icon} on={on(n)} label={t(n.tkey)} />)}
      <div className="flex justify-center">
        <Link href="/jobs/new" aria-label={t("nav.new")}
          className="-mt-6 flex size-15 items-center justify-center rounded-2xl bg-bahi text-white shadow-lift ring-4 ring-paper">
          <Plus className="size-7" aria-hidden />
        </Link>
      </div>
      {NAV.slice(2).map((n) => <Tab key={n.href} href={n.href} icon={n.icon} on={on(n)} label={t(n.tkey)} />)}
    </div>
  );
}

function LiveTabBar() {
  return <TabBar path={usePathname()} />;
}

function Tab({ href, icon: Icon, on, label }: { href: string; icon: typeof Home; on: boolean; label: string }) {
  return (
    <Link href={href} aria-current={on ? "page" : undefined}
      className={`flex flex-col items-center gap-0.5 py-2.5 text-[11px] font-semibold ${on ? "text-bahi" : "text-muted"}`}>
      <Icon className="size-[22px]" aria-hidden />
      {label}
    </Link>
  );
}
