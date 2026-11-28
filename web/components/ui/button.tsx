"use client";

import { Loader2 } from "lucide-react";
import Link from "next/link";
import type { ComponentProps, ReactNode } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger" | "ok" | "gold";
type Size = "sm" | "md" | "lg" | "xl";

const VARIANTS: Record<Variant, string> = {
  primary:
    "bg-bahi text-white shadow-[inset_0_-2px_0_rgb(0_0_0/0.18)] hover:bg-bahi-deep active:translate-y-px disabled:bg-bahi/50",
  secondary: "bg-card text-ink border border-line-strong hover:border-ink/30 hover:bg-white active:translate-y-px",
  ghost: "text-ink-soft hover:bg-ink/5 active:bg-ink/10",
  danger: "bg-card text-bad border border-bad/30 hover:bg-bad-soft",
  ok: "bg-ok text-white shadow-[inset_0_-2px_0_rgb(0_0_0/0.18)] hover:brightness-110 active:translate-y-px",
  gold: "bg-gold-soft text-ink border border-gold/40 hover:bg-gold-soft/70",
};

const SIZES: Record<Size, string> = {
  sm: "h-9 px-3 text-sm gap-1.5 rounded-lg",
  md: "h-11 px-4 text-[15px] gap-2 rounded-xl",
  lg: "h-13 px-5 text-base gap-2 rounded-xl",
  xl: "h-16 px-6 text-lg gap-3 rounded-2xl",
};

const base =
  "inline-flex items-center justify-center font-semibold select-none whitespace-nowrap transition " +
  "disabled:cursor-not-allowed disabled:opacity-60";

type Common = { variant?: Variant; size?: Size; loading?: boolean; icon?: ReactNode; full?: boolean };

export function Button({
  variant = "primary",
  size = "md",
  loading,
  icon,
  full,
  className = "",
  children,
  disabled,
  ...rest
}: Common & ComponentProps<"button">) {
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={`${base} ${VARIANTS[variant]} ${SIZES[size]} ${full ? "w-full" : ""} ${className}`}
    >
      {loading ? <Loader2 className="size-4 animate-spin" aria-hidden /> : icon}
      {children}
    </button>
  );
}

export function ButtonLink({
  variant = "primary",
  size = "md",
  icon,
  full,
  className = "",
  children,
  ...rest
}: Common & ComponentProps<typeof Link>) {
  return (
    <Link {...rest} className={`${base} ${VARIANTS[variant]} ${SIZES[size]} ${full ? "w-full" : ""} ${className}`}>
      {icon}
      {children}
    </Link>
  );
}
