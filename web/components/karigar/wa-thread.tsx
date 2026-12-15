"use client";

import { CheckCheck, ExternalLink, Mic, Send, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api, ApiError, errorText } from "@/lib/api";
import { fmtTime, type Lang } from "@/lib/format";
import { translate } from "@/lib/i18n";
import { newIdempotencyKey } from "@/lib/offline";
import { browserRecognitionAvailable, recordingAvailable, startRecognition, startRecording } from "@/lib/speech";
import type { WaMessage } from "@/lib/types";

type Reply = { text?: string; button_id?: string; button_title?: string };

async function sendConfirmation(path: string, body: Reply, key: string) {
  for (let attempt = 0; attempt < 2; attempt++) {
    const signal = AbortSignal.timeout(6000);
    try {
      await api(path, { body, signal, headers: { "Idempotency-Key": key } });
      return true;
    } catch (error) {
      const transient = signal.aborted || (error instanceof ApiError &&
        [0, 408, 500, 502, 503, 504].includes(error.status));
      if (!transient) throw error;
    }
  }
  return false;
}

/** Linkify the parchi/record links inside a message body, keeping everything else as text. */
function Body({ text }: { text: string }) {
  const parts = text.split(/(https?:\/\/\S+)/g);
  return (
    <p className="whitespace-pre-wrap break-words text-[14.5px] leading-snug">
      {parts.map((p, i) => /^https?:\/\//.test(p) ? (
        <a key={i} href={p.replace(/^https?:\/\/[^/]+/, "")} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 font-semibold text-info underline">
          {p.replace(/^https?:\/\/[^/]+/, "").slice(0, 24)}…<ExternalLink className="size-3" aria-hidden />
        </a>
      ) : <span key={i}>{p}</span>)}
    </p>
  );
}

/**
 * The karigar's WhatsApp, simulated for the demo. Taps and replies go through the same inbound
 * handler as the real Cloud API webhook.
 */
export function WaThread({ token, messages, onSent, shopName, language, uiLanguage }: {
  token: string; messages: WaMessage[]; onSent: () => void; shopName: string; language: string; uiLanguage: Lang;
}) {
  const word = (key: Parameters<typeof translate>[1]) => translate(uiLanguage, key);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [retry, setRetry] = useState<{ body: Reply; key: string } | null>(null);
  const sending = useRef(false);
  const [recording, setRecording] = useState(false);
  const rec = useRef<Awaited<ReturnType<typeof startRecording>> | null>(null);
  const heard = useRef("");
  const stopRecog = useRef<null | (() => void)>(null);
  const bottom = useRef<HTMLDivElement>(null);
  // A button message counts as answered once a later reply from him matches one of its buttons.
  const answered = new Set(messages.filter((m, i) => m.buttons?.length && messages.slice(i + 1)
    .some((r) => r.direction === "in" && m.buttons!.some((b) => b.id === r.buttons?.[0]?.id))).map((m) => m.id));

  useEffect(() => { bottom.current?.scrollIntoView({ block: "end" }); }, [messages.length]);

  async function send(body: Reply) {
    if (sending.current || busy) return;
    const confirmation = /^c:job_[a-f0-9]{12}:[0-9]{1,19}$/.test(body.button_id ?? "");
    const previousKey = retry?.body.button_id === body.button_id ? retry?.key : undefined;
    const key = confirmation ? previousKey ?? newIdempotencyKey() : null;
    sending.current = true;
    setBusy(true);
    setError(null);
    try {
      const path = `/api/sim/whatsapp/${token}/send`;
      if (key) {
        if (!await sendConfirmation(path, body, key)) {
          setRetry({ body, key });
          onSent();
          return;
        }
        setRetry(null);
      } else {
        await api(path, { body });
      }
      setText("");
      onSent();
    } catch (e) {
      if (key) setRetry(null);
      setError(errorText(e));
    } finally {
      sending.current = false;
      setBusy(false);
    }
  }

  async function voiceNote() {
    if (recording) {
      setRecording(false);
      stopRecog.current?.();
      const r = rec.current;
      rec.current = null;
      if (!r) return;
      const blob = await r.stop();
      const form = new FormData();
      form.append("audio", blob, "note.webm");
      form.append("text", heard.current);
      setBusy(true);
      try {
        await api(`/api/sim/whatsapp/${token}/voice-note`, { form });
        onSent();
      } catch (e) {
        setError(errorText(e));
      } finally {
        setBusy(false);
      }
      return;
    }
    if (!recordingAvailable()) return setError(word("voice.blocked"));
    try {
      heard.current = "";
      rec.current = await startRecording();
      setRecording(true);
      if (browserRecognitionAvailable()) stopRecog.current = startRecognition(language, (t) => { heard.current = t; }, () => {});
    } catch {
      setError("Microphone blocked.");
    }
  }

  return (
    <div data-jury="chat" className="flex h-full min-h-0 flex-col bg-[#efe7da]">
      <div className="min-h-0 flex-1 space-y-2 overflow-y-auto px-3 py-4 [background-image:radial-gradient(rgb(33_25_21/0.05)_1px,transparent_1px)] [background-size:14px_14px]" lang={language}>
        <p className="mx-auto w-fit rounded-lg bg-white/80 px-3 py-1 text-center text-[11px] font-semibold text-muted">
          {word("wa.simulated")} · {shopName}
        </p>
        {messages.map((m) => {
          const mine = m.direction === "in";
          return (
            <div key={m.id} className={`flex flex-col ${mine ? "items-end" : "items-start"}`}>
              <div className={`max-w-[86%] rounded-2xl px-3 py-2 shadow-sm ${mine ? "rounded-tr-sm bg-[#d8ecd9]" : "rounded-tl-sm bg-white"}`}>
                <Body text={m.body} />
                <p className="mt-1 flex items-center justify-end gap-1 text-[10.5px] text-muted">
                  {fmtTime(m.created_at)}
                  {!mine && m.status === "failed" && <span className="font-semibold text-bad">· {word("wa.failed")}</span>}
                  {mine && <CheckCheck className="size-3.5 text-info" aria-hidden />}
                </p>
              </div>
              {!mine && m.buttons && m.buttons.length > 0 && (
                <div className="mt-1 flex w-full max-w-[86%] flex-col gap-1">
                  {m.buttons.map((b) => (
                    <button key={b.id} data-tour-reply={b.id} type="button" disabled={busy || answered.has(m.id)} onClick={() => send({ button_id: b.id, button_title: b.title })}
                      className="rounded-xl bg-white px-3 py-2 text-center text-[14.5px] font-semibold text-info shadow-sm hover:bg-white/80 disabled:opacity-50">
                      {b.title}
                    </button>
                  ))}
                </div>
              )}
            </div>
          );
        })}
        <div ref={bottom} />
      </div>
      {error && <p role="alert" className="bg-bad-soft px-3 py-1.5 text-sm text-bad">{error}</p>}
      {retry && (
        <div role="alert" className="flex items-center justify-between gap-2 bg-bad-soft px-3 py-1.5 text-sm text-bad">
          <span>{word("wa.confirm_retry")}</span>
          <button type="button" disabled={busy} onClick={() => send(retry.body)}
            className="shrink-0 rounded-lg px-2 py-1 font-semibold underline disabled:opacity-50">
            {word("common.retry")}
          </button>
        </div>
      )}
      <form className="flex items-center gap-2 border-t border-line bg-[#f6f1e8] px-2.5 py-2 pb-[max(0.5rem,env(safe-area-inset-bottom))]"
        onSubmit={(e) => { e.preventDefault(); if (text.trim()) send({ text: text.trim() }); }}>
        <input value={text} onChange={(e) => setText(e.target.value)} placeholder={word("phone.message_hint")}
          aria-label={word("phone.message")} className="h-11 min-w-0 flex-1 rounded-full border border-line bg-white px-4 text-[16px] focus:border-gold focus:outline-none" />
        {text.trim() ? (
          <button type="submit" disabled={busy} aria-label={word("phone.send")} className="flex size-11 items-center justify-center rounded-full bg-ok text-white"><Send className="size-5" aria-hidden /></button>
        ) : (
          <button type="button" onClick={voiceNote} aria-label={word(recording ? "phone.send_voice" : "phone.record_voice")}
            className={`flex size-11 items-center justify-center rounded-full text-white ${recording ? "bg-bad animate-pulse-soft" : "bg-ok"}`}>
            {recording ? <Square className="size-4 fill-current" aria-hidden /> : <Mic className="size-5" aria-hidden />}
          </button>
        )}
      </form>
    </div>
  );
}
