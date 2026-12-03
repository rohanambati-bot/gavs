"use client";

import type { ComponentProps, ReactNode } from "react";
import { useId } from "react";

const control =
  "w-full rounded-xl border border-line-strong bg-white px-3.5 text-[16px] text-ink placeholder:text-faint " +
  "transition focus:border-gold focus:outline-none focus:ring-4 focus:ring-gold/15 disabled:bg-paper-deep/40 " +
  "aria-[invalid=true]:border-bad aria-[invalid=true]:ring-bad/10";

export function Field({ label, hint, error, children, htmlFor, optional }: {
  label: ReactNode; hint?: ReactNode; error?: string | null; children: ReactNode; htmlFor?: string; optional?: string;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={htmlFor} className="flex items-baseline justify-between text-sm font-semibold text-ink-soft">
        <span>{label}</span>
        {optional && <span className="text-xs font-normal text-faint">{optional}</span>}
      </label>
      {children}
      {error ? (
        <p role="alert" className="text-sm font-medium text-bad">{error}</p>
      ) : hint ? (
        <p className="text-xs text-muted">{hint}</p>
      ) : null}
    </div>
  );
}

export function Input({ className = "", invalid, ...rest }: ComponentProps<"input"> & { invalid?: boolean }) {
  return <input {...rest} aria-invalid={invalid || undefined} className={`${control} h-12 ${className}`} />;
}

export function Textarea({ className = "", ...rest }: ComponentProps<"textarea">) {
  return <textarea {...rest} className={`${control} min-h-24 py-3 ${className}`} />;
}

export function Select({ className = "", children, ...rest }: ComponentProps<"select">) {
  return (
    <select {...rest} className={`${control} h-12 appearance-none bg-[url('data:image/svg+xml;utf8,<svg xmlns=%22http://www.w3.org/2000/svg%22 width=%2212%22 height=%2212%22 viewBox=%220 0 24 24%22 fill=%22none%22 stroke=%22%236f6257%22 stroke-width=%222.5%22><path d=%22m6 9 6 6 6-6%22/></svg>')] bg-[right_14px_center] bg-no-repeat pr-10 ${className}`}>
      {children}
    </select>
  );
}

/** A weight input: decimal keypad, at most 3 decimals, a quiet "g" suffix. */
export function GramsInput({ value, onChange, invalid, id, placeholder = "0.000", ...rest }: {
  value: string; onChange: (v: string) => void; invalid?: boolean; id?: string; placeholder?: string;
} & Omit<ComponentProps<"input">, "value" | "onChange">) {
  const auto = useId();
  return (
    <div className="relative">
      <input
        {...rest}
        id={id ?? auto}
        inputMode="decimal"
        autoComplete="off"
        value={value}
        placeholder={placeholder}
        aria-invalid={invalid || undefined}
        onChange={(e) => {
          const v = e.target.value.replace(/[^\d.]/g, "");
          if (/^\d{0,5}(\.\d{0,3})?$/.test(v)) onChange(v);
        }}
        className={`${control} num h-12 pr-10 text-lg font-semibold`}
      />
      <span className="pointer-events-none absolute right-3.5 top-1/2 -translate-y-1/2 text-sm font-semibold text-muted">g</span>
    </div>
  );
}

export function RupeesInput({ value, onChange, id, ...rest }: {
  value: string; onChange: (v: string) => void; id?: string;
} & Omit<ComponentProps<"input">, "value" | "onChange">) {
  return (
    <div className="relative">
      <span className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-muted">₹</span>
      <input
        {...rest}
        id={id}
        inputMode="decimal"
        autoComplete="off"
        value={value}
        onChange={(e) => {
          const v = e.target.value.replace(/[^\d.]/g, "");
          if (/^\d{0,8}(\.\d{0,2})?$/.test(v)) onChange(v);
        }}
        className={`${control} num h-12 pl-8 text-lg font-semibold`}
      />
    </div>
  );
}

export function Segmented<T extends string | number>({ value, onChange, options, label }: {
  value: T; onChange: (v: T) => void; options: { value: T; label: ReactNode; hint?: string }[]; label: string;
}) {
  return (
    <div role="radiogroup" aria-label={label} className="flex flex-wrap gap-1.5">
      {options.map((o) => {
        const on = o.value === value;
        return (
          <button key={String(o.value)} type="button" role="radio" aria-checked={on} onClick={() => onChange(o.value)}
            className={`min-h-11 rounded-xl border px-3.5 text-sm font-semibold transition ${on
              ? "border-bahi bg-bahi text-white shadow-[inset_0_-2px_0_rgb(0_0_0/0.18)]"
              : "border-line-strong bg-white text-ink-soft hover:border-ink/30"}`}>
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

export function Checkbox({ checked, onChange, children, id }: { checked: boolean; onChange: (v: boolean) => void; children: ReactNode; id?: string }) {
  const auto = useId();
  const cid = id ?? auto;
  return (
    <label htmlFor={cid} className="flex cursor-pointer items-start gap-3 rounded-xl border border-line bg-white/60 p-3 text-sm text-ink-soft has-[:checked]:border-ok/40 has-[:checked]:bg-ok-soft/40">
      <input id={cid} type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)}
        className="mt-0.5 size-5 shrink-0 accent-[var(--color-ok)]" />
      <span>{children}</span>
    </label>
  );
}
