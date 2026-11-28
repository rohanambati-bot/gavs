"use client";

import { Camera, Loader2 } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "@/components/ui/toast";
import { api, errorText } from "@/lib/api";
import { useT } from "@/lib/i18n";

type Reading = { grams: string | null; confidence: string; error?: string };

/** Take a photo of the scale display: the photo is kept as evidence, and Gemini reads the weight. */
export function ScalePhotoButton({ onRead, compact }: { onRead: (grams: string | null, photoId: string) => void; compact?: boolean }) {
  const { t } = useT();
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);

  async function upload(file: File) {
    setBusy(true);
    try {
      const form = new FormData();
      form.append("photo", file);
      form.append("read", "true");
      const res = await api<{ id: string; reading: Reading | null }>("/api/uploads/scale-photo", { form });
      const g = res.reading?.grams ?? null;
      onRead(g, res.id);
      if (g) toast(`Read ${g} g from the scale (${res.reading?.confidence} confidence). Check it.`, "info");
      else toast("Photo kept as evidence. Type the weight shown on the scale.", "info");
    } catch (e) {
      toast(errorText(e), "bad");
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  }

  return (
    <>
      <input ref={input} type="file" accept="image/jpeg,image/png,image/webp" capture="environment" className="sr-only"
        tabIndex={-1} aria-hidden onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
      <button type="button" onClick={() => input.current?.click()} disabled={busy}
        aria-label={t("job.new.scale")}
        className={`inline-flex shrink-0 items-center justify-center gap-1.5 rounded-xl border border-line-strong bg-white font-semibold text-ink-soft transition hover:border-gold hover:text-ink disabled:opacity-60 ${compact ? "size-12" : "h-12 px-3 text-sm"}`}>
        {busy ? <Loader2 className="size-5 animate-spin" aria-hidden /> : <Camera className="size-5" aria-hidden />}
        {!compact && <span>{t("return.photo")}</span>}
      </button>
    </>
  );
}
