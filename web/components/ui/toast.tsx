"use client";

import { AlertCircle, CheckCircle2, Info } from "lucide-react";
import { useSyncExternalStore } from "react";

type Toast = { id: number; tone: "ok" | "bad" | "info"; text: string };

let items: Toast[] = [];
let nextId = 1;
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());

export function toast(text: string, tone: Toast["tone"] = "ok", ms = 3600) {
  const t = { id: nextId++, tone, text };
  items = [...items, t].slice(-3);
  emit();
  setTimeout(() => {
    items = items.filter((x) => x.id !== t.id);
    emit();
  }, ms);
}

const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => listeners.delete(l);
};

export function Toaster() {
  const list = useSyncExternalStore(subscribe, () => items, () => items);
  return (
    <div aria-live="polite" className="pointer-events-none fixed inset-x-0 bottom-[calc(5.5rem+env(safe-area-inset-bottom))] z-[60] flex flex-col items-center gap-2 px-4 md:bottom-6">
      {list.map((t) => {
        const Icon = t.tone === "ok" ? CheckCircle2 : t.tone === "bad" ? AlertCircle : Info;
        return (
          <div key={t.id} role={t.tone === "bad" ? "alert" : "status"}
            className="pointer-events-auto flex max-w-md items-start gap-2.5 rounded-2xl bg-ink px-4 py-3 text-sm font-medium text-white shadow-lift animate-rise">
            <Icon className={`mt-0.5 size-4 shrink-0 ${t.tone === "ok" ? "text-[#8fd3a9]" : t.tone === "bad" ? "text-[#ff9b8f]" : "text-[#9cc6e4]"}`} aria-hidden />
            <span>{t.text}</span>
          </div>
        );
      })}
    </div>
  );
}
