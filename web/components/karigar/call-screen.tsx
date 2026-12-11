"use client";

import { Bot, Mic, PhoneOff, Send, Square } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { type Key, translate } from "@/lib/i18n";
import { api, errorText } from "@/lib/api";
import type { Lang } from "@/lib/format";
import { browserRecognitionAvailable, recordingAvailable, say, startRecognition, startRecording, stopSpeaking } from "@/lib/speech";
import type { CallTurns } from "@/lib/types";

type Line = { role: "agent" | "karigar"; text: string };

/** Tap-to-say replies in the language he chose on the call. Each uses words the backup script also understands. */
const QUICK: Record<string, Record<string, string[]>> = {
  hi: {
    due_tomorrow: ["हाँ जी", "दो दिन और लगेंगे", "हाँ सही है", "एक दिक्कत है", "सेठ जी से बात करनी है"],
    overdue: ["हाँ जी", "तीन दिन और", "हाँ सही है", "सेठ जी से बात करनी है"],
    unconfirmed: ["हाँ जी", "हाँ मिल गया, सही है", "नहीं, वज़न कम है"],
    manual: ["हाँ जी", "हाँ हो जाएगा", "दो दिन और लगेंगे", "हाँ सही है"],
    inbound: ["मेरा कितना पैसा बाकी है?", "मेरे पास कितना सोना है?", "अगली तारीख कब है?", "सेठ जी को बोल दो कल आ जाऊँगा", "बस, धन्यवाद"],
  },
  en: {
    due_tomorrow: ["Yes, speaking", "Two more days", "Yes, that's right", "There's a problem with a stone", "I want the owner to call back"],
    overdue: ["Yes", "Three more days", "Yes, that's right", "I want the owner to call back"],
    unconfirmed: ["Yes", "Yes, I got it, it's right", "No, the weight is short"],
    manual: ["Yes", "Yes, it will be ready", "Two more days", "Yes, that's right"],
    inbound: ["How much money is owed to me?", "How much gold do I have?", "When is my next date?", "Tell the owner I'll come tomorrow", "That's all, thanks"],
  },
  kn: {
    due_tomorrow: ["ಹೌದು", "ಇನ್ನೂ ಎರಡು ದಿನ ಬೇಕು", "ಹೌದು ಸರಿ", "ಒಂದು ಕಲ್ಲು ಕಡಿಮೆ ಇದೆ", "ಮಾಲೀಕರ ಜೊತೆ ಮಾತಾಡಬೇಕು"],
    overdue: ["ಹೌದು", "ಇನ್ನೂ ಮೂರು ದಿನ", "ಹೌದು ಸರಿ", "ಮಾಲೀಕರ ಜೊತೆ ಮಾತಾಡಬೇಕು"],
    unconfirmed: ["ಹೌದು", "ಹೌದು ಸಿಕ್ಕಿದೆ, ಸರಿ ಇದೆ", "ಇಲ್ಲ, ತೂಕ ಕಡಿಮೆ ಇದೆ"],
    manual: ["ಹೌದು", "ಹೌದು ಸಿದ್ಧವಾಗುತ್ತದೆ", "ಇನ್ನೂ ಎರಡು ದಿನ ಬೇಕು", "ಹೌದು ಸರಿ"],
    inbound: ["ನನಗೆ ಎಷ್ಟು ಹಣ ಬಾಕಿ ಇದೆ?", "ನನ್ನ ಬಳಿ ಎಷ್ಟು ಚಿನ್ನ ಇದೆ?", "ಮುಂದಿನ ದಿನಾಂಕ ಯಾವಾಗ?", "ಸಾಕು, ಧನ್ಯವಾದ"],
  },
  te: {
    due_tomorrow: ["అవును", "ఇంకా రెండు రోజులు కావాలి", "అవును సరైనదే", "ఒక రాయి తక్కువగా ఉంది", "యజమానితో మాట్లాడాలి"],
    overdue: ["అవును", "ఇంకా మూడు రోజులు", "అవును సరైనదే", "యజమానితో మాట్లాడాలి"],
    unconfirmed: ["అవును", "అవును అందింది, సరైనదే", "లేదు, బరువు తక్కువగా ఉంది"],
    manual: ["అవును", "అవును సిద్ధం అవుతుంది", "ఇంకా రెండు రోజులు కావాలి", "అవును సరైనదే"],
    inbound: ["నాకు ఎంత డబ్బు బాకీ ఉంది?", "నా దగ్గర ఎంత బంగారం ఉంది?", "తర్వాతి తేదీ ఎప్పుడు?", "చాలు, ధన్యవాదాలు"],
  },
};

const PLACEHOLDER: Record<string, string> = { hi: "कुछ कहिए…", en: "Say something…", kn: "ಏನಾದರೂ ಹೇಳಿ…", te: "ఏదైనా చెప్పండి…" };

/**
 * One agent call in the browser (the demo "phone line"). The agent's lines are spoken with
 * Sarvam's voice when configured, else the browser's Hindi voice; the karigar answers by voice
 * or with a quick reply. Turns go to the same agent brain a real phone call uses.
 */
export function CallScreen({ callId, token, purpose, opening, onEnded, caller }: {
  callId: string; token: string; purpose: string; opening?: CallTurns | null; caller: string;
  onEnded: (outcome: string | null) => void;
}) {
  const [lines, setLines] = useState<Line[]>([]);
  const [speaking, setSpeaking] = useState(false);
  const [listening, setListening] = useState(false);
  const [thinking, setThinking] = useState(false);
  const [ended, setEnded] = useState<string | null>(null);
  const [typed, setTyped] = useState("");
  const [lang, setLang] = useState<Lang>(opening?.lang ?? "en");
  const [error, setError] = useState<string | null>(null);
  const started = useRef(false);
  const stopper = useRef<null | (() => void)>(null);
  const recorder = useRef<Awaited<ReturnType<typeof startRecording>> | null>(null);
  const serverSpeech = useRef(false);
  const bottom = useRef<HTMLDivElement>(null);
  const q = `token=${encodeURIComponent(token)}`;

  const speakAll = useCallback(async (texts: string[], l: string) => {
    setSpeaking(true);
    for (const text of texts) {
      await say(text, l, serverSpeech.current ? () => fetch(`/api/calls/${callId}/tts?${q}`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }),
      }).then((r) => (r.ok ? r.blob() : Promise.reject(new Error("tts")))) : undefined);
    }
    setSpeaking(false);
  }, [callId, q]);

  const take = useCallback(async (t: CallTurns) => {
    serverSpeech.current = t.speech;
    setLang(t.lang ?? "en");
    setLines((x) => [...x, ...t.lines.map((text) => ({ role: "agent" as const, text }))]);
    await speakAll(t.lines, t.lang ?? "hi");
    if (t.ended) {
      setEnded(t.outcome ?? "ended");
      setTimeout(() => onEnded(t.outcome), 1800);
    }
  }, [speakAll, onEnded]);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    (async () => {
      try {
        const first = opening ?? await api<CallTurns>(`/api/calls/${callId}/answer?${q}`, { body: {} });
        await take(first);
      } catch (e) {
        setError(errorText(e));
      }
    })();
    return () => stopSpeaking();
  }, [callId, q, opening, take]);

  useEffect(() => { bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [lines, thinking]);

  useEffect(() => {
    if (ended) return;
    const onHide = () => { navigator.sendBeacon?.(`/api/calls/${callId}/hangup?${q}`); };
    window.addEventListener("pagehide", onHide);
    return () => window.removeEventListener("pagehide", onHide);
  }, [callId, q, ended]);

  async function reply(text: string) {
    if (!text.trim() || ended) return;
    stopSpeaking();
    setLines((x) => [...x, { role: "karigar", text }]);
    setTyped("");
    setThinking(true);
    try {
      const t = await api<CallTurns>(`/api/calls/${callId}/say?${q}`, { body: { text } });
      setThinking(false);
      await take(t);
    } catch (e) {
      setThinking(false);
      setError(errorText(e));
    }
  }

  const word = (key: Key) => translate(lang, key);

  async function micDown() {
    if (listening) {
      if (recorder.current) {
        const rec = recorder.current;
        recorder.current = null;
        setListening(false);
        setThinking(true);
        try {
          const blob = await rec.stop();
          const form = new FormData();
          form.append("audio", blob, "turn.webm");
          form.append("language", lang);
          const t = await api<CallTurns>(`/api/calls/${callId}/say-audio?${q}`, { form });
          if (t.heard) setLines((x) => [...x, { role: "karigar", text: t.heard! }]);
          setThinking(false);
          await take(t);
        } catch (e) {
          setThinking(false);
          setError(errorText(e));
        }
        return;
      }
      stopper.current?.();
      return;
    }
    stopSpeaking();
    setError(null);
    if (serverSpeech.current && recordingAvailable()) {
      try {
        recorder.current = await startRecording();
        setListening(true);
      } catch {
        setError(word("voice.blocked"));
      }
      return;
    }
    if (browserRecognitionAvailable()) {
      setListening(true);
      let heard = "";
      stopper.current = startRecognition(lang, (t) => { heard = t; }, (err) => {
        setListening(false);
        stopper.current = null;
        if (!err && heard.trim()) reply(heard.trim());
        else if (err && err !== "no-speech" && err !== "aborted") setError(word("phone.use_quick_replies"));
      });
    } else {
      setError(word("phone.use_quick_replies"));
    }
  }

  async function hangUp() {
    stopSpeaking();
    stopper.current?.();
    recorder.current?.cancel();
    if (!ended) await api(`/api/calls/${callId}/hangup?${q}`, { body: {} }).catch(() => {});
    onEnded(ended);
  }

  return (
    <div className="flex h-full min-h-0 flex-col bg-[#1d1714] text-white">
      <div className="flex flex-col items-center gap-2 px-6 pb-4 pt-8 text-center">
        <span className={`flex size-20 items-center justify-center rounded-full bg-white/10 ring-1 ring-white/15 ${speaking ? "animate-pulse-soft" : ""}`}>
          <Bot className="size-9 text-[#e9c46a]" aria-hidden />
        </span>
        <p className="font-display text-xl font-semibold">{caller}</p>
        <p className="text-sm text-white/60" aria-live="polite">
          {ended ? word("phone.ended") : speaking ? word("phone.speaking") : thinking ? "…" : listening ? word("phone.listening") : word("phone.assistant")}
        </p>
      </div>

      <div className="min-h-0 flex-1 space-y-2.5 overflow-y-auto px-4 pb-3" lang={lang}>
        {lines.map((l, i) => (
          <div key={i} className={`flex ${l.role === "agent" ? "justify-start" : "justify-end"}`}>
            <p className={`max-w-[85%] rounded-2xl px-3.5 py-2 text-[15px] leading-snug ${l.role === "agent" ? "rounded-bl-md bg-white/10" : "rounded-br-md bg-[#2f6b4c]"}`}>{l.text}</p>
          </div>
        ))}
        {thinking && <p className="w-14 rounded-2xl bg-white/10 px-3 py-2 text-center tracking-widest text-white/70">···</p>}
        {error && <p role="alert" className="rounded-xl bg-[#5a1e17] px-3 py-2 text-sm text-[#ffc9bf]">{error}</p>}
        <div ref={bottom} />
      </div>

      {!ended && (
        <div className="space-y-3 border-t border-white/10 px-4 pb-[max(1rem,env(safe-area-inset-bottom))] pt-3">
          <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1" lang={lang}>
            {((QUICK[lang] ?? QUICK.en)[purpose] ?? (QUICK[lang] ?? QUICK.en).manual).map((qr) => (
              <button key={qr} type="button" disabled={thinking} onClick={() => reply(qr)}
                className="shrink-0 rounded-full border border-white/20 bg-white/5 px-3.5 py-2 text-sm font-medium hover:bg-white/15 disabled:opacity-40">
                {qr}
              </button>
            ))}
          </div>
          <form className="flex items-center gap-2" onSubmit={(e) => { e.preventDefault(); reply(typed); }}>
            <input value={typed} onChange={(e) => setTyped(e.target.value)} placeholder={PLACEHOLDER[lang] ?? PLACEHOLDER.en} aria-label={word("phone.reply")}
              className="h-11 min-w-0 flex-1 rounded-full border border-white/15 bg-white/10 px-4 text-[16px] text-white placeholder:text-white/40 focus:border-[#e9c46a] focus:outline-none" />
            <button type="submit" aria-label={word("phone.send")} disabled={!typed.trim() || thinking} className="flex size-11 items-center justify-center rounded-full bg-white/15 disabled:opacity-40">
              <Send className="size-5" aria-hidden />
            </button>
          </form>
          <div className="flex items-center justify-center gap-10 pt-1">
            <button type="button" onClick={micDown} aria-pressed={listening} aria-label={word(listening ? "phone.stop_mic" : "phone.speak")}
              className={`flex size-16 items-center justify-center rounded-full ${listening ? "bg-[#2f6b4c] animate-pulse-soft" : "bg-white/15"}`}>
              {listening ? <Square className="size-6 fill-current" aria-hidden /> : <Mic className="size-7" aria-hidden />}
            </button>
            <button type="button" onClick={hangUp} aria-label={word("phone.hang_up")} className="flex size-16 items-center justify-center rounded-full bg-[#c0392b]">
              <PhoneOff className="size-7" aria-hidden />
            </button>
          </div>
        </div>
      )}
      {ended && (
        <div className="px-4 pb-6 pt-3 text-center text-sm text-white/70">{word("phone.outcome_saved")} · <strong className="text-white">{word(`outcome.${ended}` as Key) === `outcome.${ended}` ? word("phone.ended") : word(`outcome.${ended}` as Key)}</strong></div>
      )}
    </div>
  );
}
