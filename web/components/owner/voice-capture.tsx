"use client";

import { Keyboard, Mic, Square, Wand2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/field";
import { toast } from "@/components/ui/toast";
import { api, errorText } from "@/lib/api";
import { LANG_NAMES } from "@/lib/format";
import { useT } from "@/lib/i18n";
import { dictationWav, speakInBrowser, startRecognition, startRecording, useSpeechSupport } from "@/lib/speech";

type Phase = "idle" | "starting" | "listening" | "transcribing";

/**
 * The owner speaks the job. Server dictation and browser recognition both use the selected language. Typing always works.
 */
export function VoiceCapture({ serverSpeech, lyzrDictation, onText, busy, ready }: {
  serverSpeech: boolean; lyzrDictation: boolean; onText: (text: string) => void; busy: boolean; ready: boolean;
}) {
  const { t, lang } = useT();
  const [phase, setPhase] = useState<Phase>("idle");
  const [live, setLive] = useState("");
  const [typing, setTyping] = useState(false);
  const [typed, setTyped] = useState("");
  const stopper = useRef<null | (() => void)>(null);
  const recordingLanguage = useRef(lang);
  const recordingUsesLyzr = useRef(false);
  const recorder = useRef<Awaited<ReturnType<typeof startRecording>> | null>(null);

  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const active = useRef(false);
  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
      clearTimeout(timer.current);
      recorder.current?.cancel();
      stopper.current?.();
    };
  }, []);
  const support = useSpeechSupport();
  const canServer = (lyzrDictation || serverSpeech) && support.recording;
  const canBrowser = support.recognition;
  const canSpeak = canServer || canBrowser;

  async function start() {
    setLive("");
    if (canServer) {
      try {
        setPhase("starting");
        recordingLanguage.current = lang;
        recordingUsesLyzr.current = lyzrDictation;
        recorder.current = await startRecording();
        if (!active.current) { recorder.current.cancel(); return; }
        if (lyzrDictation) timer.current = setTimeout(() => void stop(), 30_000);
        setPhase("listening");
      } catch {
        setPhase("idle");
        setTyping(true);
        toast(t("voice.blocked"), "bad");
      }
      return;
    }
    if (canBrowser) {
      setPhase("listening");
      let last = "";
      stopper.current = startRecognition(lang, (text) => { last = text; setLive(text); }, (err) => {
        setPhase("idle");
        stopper.current = null;
        if (!err && last.trim()) onText(last.trim());
        else if (err === "no-speech") toast(t("voice.missed"), "info");
        else if (err && err !== "aborted") {
          setTyping(true);
          toast(t(err === "not-allowed" || err === "service-not-allowed" ? "voice.blocked" : "voice.recognition_error"), "bad");
        }
      });
    }
  }

  async function stop() {
    clearTimeout(timer.current);
    if (recorder.current) {
      const rec = recorder.current;
      const useLyzr = recordingUsesLyzr.current;
      recorder.current = null;
      setPhase("transcribing");
      try {
        const blob = await rec.stop();
        const form = new FormData();
        form.append("audio", useLyzr ? await dictationWav(blob) : blob, useLyzr ? "job.wav" : "job.webm");
        form.append("language", recordingLanguage.current);
        const res = await api<{ text: string }>(useLyzr ? "/api/voice/dictate" : "/api/voice/transcribe", { form });
        if (!active.current) return;
        setLive(useLyzr ? "" : res.text);
        if (res.text && useLyzr) {
          setTyped(res.text);
          setTyping(true);
        } else if (res.text) onText(res.text);
        else { setTyping(true); toast(t("voice.missed"), "info"); }
      } catch (e) {
        setTyping(true);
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
          <button type="button" onClick={listening ? stop : start} disabled={!ready || phase === "transcribing" || phase === "starting" || busy}
            aria-pressed={listening} aria-label={listening ? t("job.new.listening") : t("job.new.mic")}
            className={`relative flex size-24 items-center justify-center rounded-full text-white shadow-lift transition active:scale-95 disabled:opacity-60 ${listening ? "bg-ok" : "bg-bahi hover:bg-bahi-deep"}`}>
            {listening && <span className="absolute inset-0 rounded-full animate-pulse-soft" aria-hidden />}
            {listening ? <Square className="size-8 fill-current" aria-hidden /> : <Mic className="size-10" aria-hidden />}
          </button>
          <p className="min-h-6 text-sm font-semibold text-ink-soft" aria-live="polite">
            {phase === "transcribing" || busy ? t("job.new.thinking") : listening ? t("job.new.listening") : t("job.new.mic")} · {LANG_NAMES[lang]}
          </p>
          {lyzrDictation && canServer && <p className="text-xs text-muted">{t("voice.lyzr")}</p>}
          {live && (
            <p className="max-w-md rounded-2xl bg-paper-deep/70 px-4 py-2.5 text-[15px] italic text-ink" lang={lang}>“{live}”</p>
          )}
        </>
      ) : (
        <p className="text-sm text-muted">{t("voice.needs")}</p>
      )}

      {!typing && canSpeak ? (
        <button type="button" onClick={() => setTyping(true)} className="inline-flex items-center gap-1.5 text-sm font-semibold text-muted hover:text-ink">
          <Keyboard className="size-4" aria-hidden /> {t("job.new.type_instead")}
        </button>
      ) : (
        <form className="w-full max-w-lg space-y-2 text-left"
          onSubmit={(e) => { e.preventDefault(); if (typed.trim()) onText(typed.trim()); }}>
          <Textarea value={typed} onChange={(e) => setTyped(e.target.value)} placeholder={t("job.new.example")}
            aria-label={t("job.new.type_instead")} rows={2} lang={lang} />
          {lyzrDictation && typed && <Button type="button" variant="secondary" size="sm" onClick={() => void speakInBrowser(typed, lang)}>{t("voice.listen")}</Button>}
          <div className="flex justify-between gap-2">
            <button type="button" className="text-xs font-semibold text-gold hover:underline" onClick={() => setTyped(t("job.new.example"))}>
              {t("voice.example")}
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
