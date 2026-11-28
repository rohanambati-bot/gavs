"use client";

import { Check, Copy } from "lucide-react";
import type { ComponentProps, ReactNode } from "react";
import { useState } from "react";
import { formatMg, formatPaise, initials } from "@/lib/format";

export function Card({ className = "", children, ...rest }: ComponentProps<"section">) {
  return (
    <section {...rest} className={`rounded-[var(--radius-card)] border border-line bg-card shadow-card ${className}`}>
      {children}
    </section>
  );
}

export function SectionTitle({ children, action, count }: { children: ReactNode; action?: ReactNode; count?: number }) {
  return (
    <div className="mb-3 flex items-end justify-between gap-3">
      <h2 className="font-display text-[19px] font-semibold tracking-tight text-ink">
        {children}
        {count !== undefined && count > 0 && (
          <span className="ml-2 align-middle text-sm font-sans font-semibold text-muted num">{count}</span>
        )}
      </h2>
      {action}
    </div>
  );
}

/** A weight the way the scale shows it: big digits, small unit. */
export function Weight({ mg, size = "md", signed, className = "" }: {
  mg: number | null | undefined; size?: "sm" | "md" | "lg" | "xl"; signed?: boolean; className?: string;
}) {
  const s = formatMg(mg, { unit: false, signed });
  const sizes = { sm: "text-sm", md: "text-base", lg: "text-2xl", xl: "text-[2.6rem] leading-none" };
  return (
    <span className={`num whitespace-nowrap font-semibold ${sizes[size]} ${className}`}>
      {s}
      {s !== "—" && <span className="ml-0.5 text-[0.62em] font-medium text-muted"> g</span>}
    </span>
  );
}

export function Money({ paise, exact, className = "" }: { paise: number | null | undefined; exact?: boolean; className?: string }) {
  return <span className={`num font-semibold ${className}`}>{formatPaise(paise, { exact })}</span>;
}

export function ReceiptCode({ code, size = "md", label }: { code: string | null | undefined; size?: "sm" | "md" | "lg"; label?: string }) {
  if (!code) return null;
  const sizes = { sm: "text-xs px-1.5 py-0.5", md: "text-sm px-2 py-1", lg: "text-lg px-3 py-1.5 tracking-[0.12em]" };
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-md border border-dashed border-gold/60 bg-gold-soft/50 font-mono font-medium text-ink ${sizes[size]}`}
      title="Receipt code: the first 8 characters of this entry's fingerprint">
      {label && <span className="font-sans text-[0.8em] font-semibold text-muted">{label}</span>}
      {code}
    </span>
  );
}

export function Avatar({ name, size = 40, tone = "bahi" }: { name: string | null | undefined; size?: number; tone?: "bahi" | "gold" | "ink" }) {
  const tones = { bahi: "bg-bahi-soft text-bahi", gold: "bg-gold-soft text-gold", ink: "bg-ink/5 text-ink" };
  return (
    <span aria-hidden className={`inline-flex shrink-0 items-center justify-center rounded-full font-display font-semibold ${tones[tone]}`}
      style={{ width: size, height: size, fontSize: size * 0.38 }}>
      {initials(name)}
    </span>
  );
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div className={`animate-pulse rounded-lg bg-paper-deep/80 ${className}`} />;
}

export function Empty({ icon, title, children }: { icon?: ReactNode; title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-2xl border border-dashed border-line-strong px-6 py-8 text-center">
      {icon && <div className="text-faint">{icon}</div>}
      <p className="font-medium text-ink-soft">{title}</p>
      {children && <div className="text-sm text-muted">{children}</div>}
    </div>
  );
}

export function CopyButton({ text, label = "Copy", done = "Copied" }: { text: string; label?: string; done?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button type="button"
      onClick={async () => {
        await navigator.clipboard?.writeText(text).catch(() => {});
        setCopied(true);
        setTimeout(() => setCopied(false), 1600);
      }}
      className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-line-strong bg-card px-3 text-sm font-semibold text-ink-soft hover:bg-white">
      {copied ? <Check className="size-4 text-ok" aria-hidden /> : <Copy className="size-4" aria-hidden />}
      {copied ? done : label}
    </button>
  );
}

export function KeyValue({ label, children, strong }: { label: ReactNode; children: ReactNode; strong?: boolean }) {
  return (
    <div className="flex items-baseline justify-between gap-4 py-1.5">
      <dt className="text-sm text-muted">{label}</dt>
      <dd className={`text-right ${strong ? "font-semibold text-ink" : "text-ink-soft"}`}>{children}</dd>
    </div>
  );
}

export function DemoRibbon({ label }: { label: string }) {
  return (
    <div className="pointer-events-none inline-flex items-center gap-1.5 rounded-full border border-gold/40 bg-gold-soft/70 px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider text-gold">
      <span className="size-1.5 rounded-full bg-gold" aria-hidden />
      {label}
    </div>
  );
}
