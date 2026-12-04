"use client";

import { MoreHorizontal } from "lucide-react";
import { type ReactNode, useEffect, useId, useRef, useState } from "react";

export type MenuItem = { label: string; icon?: ReactNode; onSelect: () => void };

/** The rest of a screen's actions behind one button, so a phone shows the next step first. */
export function MoreMenu({ label, items, className = "" }: { label: string; items: MenuItem[]; className?: string }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const away = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("pointerdown", away);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("pointerdown", away);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);
  if (!items.length) return null;
  return (
    <div ref={box} className={`relative ${className}`}>
      <button type="button" aria-haspopup="menu" aria-expanded={open} aria-controls={id} onClick={() => setOpen((o) => !o)}
        className="inline-flex h-11 items-center gap-2 rounded-xl border border-line-strong bg-card px-4 text-[15px] font-semibold text-ink transition hover:border-ink/30 hover:bg-white">
        <MoreHorizontal className="size-4" aria-hidden /> {label}
      </button>
      {open && (
        <ul id={id} role="menu" className="absolute right-0 z-30 mt-1.5 min-w-56 overflow-hidden rounded-xl border border-line bg-card py-1 shadow-lift">
          {items.map((it) => (
            <li key={it.label} role="none">
              <button type="button" role="menuitem" onClick={() => { setOpen(false); it.onSelect(); }}
                className="flex w-full items-center gap-2.5 px-4 py-3 text-left text-[15px] font-semibold text-ink hover:bg-paper-deep">
                {it.icon}{it.label}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
