"use client";

import { BrandMark } from "@/components/brand";
import { LangToggle } from "@/components/owner/shell";

export function PublicHeader({ title, sub }: { title: string; sub?: string }) {
  return (
    <header className="no-print sticky top-0 z-20 border-b border-line bg-paper/90 backdrop-blur">
      <div className="mx-auto flex max-w-2xl items-center justify-between gap-3 px-4 py-3">
        <div className="flex min-w-0 items-center gap-2.5">
          <BrandMark size={32} />
          <div className="min-w-0 leading-tight">
            <p className="truncate font-display text-[16px] font-semibold">{title}</p>
            {sub && <p className="truncate text-xs text-muted">{sub}</p>}
          </div>
        </div>
        <LangToggle />
      </div>
    </header>
  );
}
