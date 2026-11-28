"use client";

import { Keyboard, Mic, Square, Wand2 } from "lucide-react";
import { useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/field";
import { toast } from "@/components/ui/toast";
import { api, ApiError, errorText } from "@/lib/api";
import { useT } from "@/lib/i18n";
import { startRecognition, startRecording, useSpeechSupport } from "@/lib/speech";

type Phase = "idle" | "listening" | "transcribing";

/**
 * The owner speaks the job. With Sarvam configured, the recording goes to the server (code-mixed
 * Hinglish). Without it, the browser's own Hindi recognition is used. Typing always works.
 */
export function VoiceCapture({ serverSpeech, onText, busy }: {
  serverSpeech: boolean; onText: (text: string) => void; busy: boolean;
}) {
  const { t } = useT();
  const [phase, setPhase] = useState<Phase>("idle");
  const [live, setLive] = useState("");
  const [typing, setTyping] = useState(false);
  const [typed, setTyped] = useState("");
  const stopper = useRef<null | (() => void)>(null);
  const recorder = useRef<Awaited<ReturnType<typeof startRecording>> | null>(null);

  const support = useSpeechSupport();
  const canServer = serverSpeech && support.recording;
  const canBrowser = support.recognition;
  const canSpeak = canServer || canBrowser;

  async function start() {
    setLive("");
    if (canServer) {
      try {
        recorder.current = await startRecording();
        setPhase("listening");
      } catch {
        toast("Microphone blocked. Allow it in the browser, or type instead.", "bad");
      }
      return;
    }
    if (canBrowser) {
      setPhase("listening");
      let last = "";
      stopper.current = startRecognition("hi", (text) => { last = text; setLive(text); }, (err) => {
        setPhase("idle");
        stopper.current = null;
        if (err && err !== "no-speech" && err !== "aborted") toast(`Couldn't hear that (${err}). Try again or type it.`, "bad");
        if (last.trim()) onText(last.trim());
      });
    }
  }

  async function stop() {
    if (recorder.current) {
      const rec = recorder.current;
      recorder.current = null;
      setPhase("transcribing");
      try {
        const blob = await rec.stop();
        const form = new FormData();
        form.append("audio", blob, "job.webm");
        form.append("language", "hi");
        const res = await api<{ text: string }>("/api/voice/transcribe", { form });
        setLive(res.text);
        if (res.text) onText(res.text);
        else toast("Didn't catch that. Try once more, close to the mic.", "info");
      } catch (e) {
        if (e instanceof ApiError && e.code === "speech_unavailable") setTyping(true);
        toast(errorText(e), "bad");
      } finally {
        setPhase("idle");
      }
      return;
    }
    stopper.current?.();
  }

  const listening = phase === "listening";
  return (
    <div className="flex flex-col items-center gap-4 text-center">
      {canSpeak ? (
        <>
          <button type="button" onClick={listening ? stop : start} disabled={phase === "transcribing" || busy}
            aria-pressed={listening} aria-label={listening ? t("job.new.listening") : t("job.new.mic")}
            className={`relative flex size-24 items-center justify-center rounded-full text-white shadow-lift transition active:scale-95 disabled:opacity-60 ${listening ? "bg-ok" : "bg-bahi hover:bg-bahi-deep"}`}>
            {listening && <span className="absolute inset-0 rounded-full animate-pulse-soft" aria-hidden />}
            {listening ? <Square className="size-8 fill-current" aria-hidden /> : <Mic className="size-10" aria-hidden />}
          </button>
          <p className="min-h-6 text-sm font-semibold text-ink-soft" aria-live="polite">
            {phase === "transcribing" || busy ? t("job.new.thinking") : listening ? t("job.new.listening") : t("job.new.mic")}
          </p>
          {live && (
            <p className="max-w-md rounded-2xl bg-paper-deep/70 px-4 py-2.5 text-[15px] italic text-ink" lang="hi">“{live}”</p>
          )}
        </>
      ) : (
        <p className="text-sm text-muted">Voice needs Chrome or a speech key. Type it the same way you would say it.</p>
      )}

      {!typing && canSpeak ? (
        <button type="button" onClick={() => setTyping(true)} className="inline-flex items-center gap-1.5 text-sm font-semibold text-muted hover:text-ink">
          <Keyboard className="size-4" aria-hidden /> {t("job.new.type_instead")}
        </button>
      ) : (
        <form className="w-full max-w-lg space-y-2 text-left"
          onSubmit={(e) => { e.preventDefault(); if (typed.trim()) onText(typed.trim()); }}>
          <Textarea value={typed} onChange={(e) => setTyped(e.target.value)} placeholder={t("job.new.example")}
            aria-label={t("job.new.type_instead")} rows={2} lang="hi" />
          <div className="flex justify-between gap-2">
            <button type="button" className="text-xs font-semibold text-gold hover:underline" onClick={() => setTyped(t("job.new.example"))}>
              Use the example
            </button>
            <Button type="submit" size="sm" variant="gold" icon={<Wand2 className="size-4" />} loading={busy} disabled={!typed.trim()}>
              {t("job.new.fill")}
            </Button>
          </div>
        </form>
      )}
    </div>
  );
}
