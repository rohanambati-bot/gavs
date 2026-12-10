"use client";

import { PhoneOff } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import useSWR from "swr";
import { fetcher } from "@/lib/api";
import { speakInBrowser, stopSpeaking } from "@/lib/speech";
import type { CallTurns } from "@/lib/types";

type Callers = { demo: boolean; me: string; callers: { id: string; name: string; language: string }[] };
type Line = { key: string; text: string };
/** The keypad part is over: the call screen continues this call (the agent, over HTTP, with browser speech). */
export type AiHandoff = { call_id: string; token: string; purpose: string; opening: CallTurns };

/** The throwaway PIN every demo karigar has (simulated data only; the tour shows it too). */
const DEMO_PIN = "2468";

/** Which script a caption is in, so the browser picks a matching voice when there is no server audio. */
function captionLang(text: string): string {
  if (/[\u0C80-\u0CFF]/.test(text)) return "kn";
  if (/[\u0C00-\u0C7F]/.test(text)) return "te";
  if (/[\u0900-\u097F]/.test(text)) return "hi";
  return "en";
}

const KEYS = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "*", "0", "#"] as const;

/** G.711 mu-law (8 kHz) to floats, the same table the server uses to encode. */
function ulawToFloat(bytes: Uint8Array): Float32Array<ArrayBuffer> {
  const out = new Float32Array(new ArrayBuffer(bytes.length * 4));
  for (let i = 0; i < bytes.length; i++) {
    const u = ~bytes[i] & 0xff;
    const sample = ((((u & 0x0f) << 3) + 0x84) << ((u >> 4) & 7)) - 0x84;
    out[i] = (u & 0x80 ? -sample : sample) / 32768;
  }
  return out;
}

/**
 * The phone line in the browser: a feature-phone dial pad on the same server line a real call uses.
 * Digits go to the server as keypresses; prompts come back as audio (or as text this page speaks).
 * Two uses: he dials the keypad helpline (a demo picker chooses which seeded karigar is calling), or he has
 * answered the agent's call (`call`), which starts with the language menu, his name and his PIN. Once the PIN is
 * right, or he presses 9 for the assistant, `onAi` hands the call to the call screen.
 */
export function KeypadCall({ token, caller, onEnded, call, onAi }: {
  token: string; caller: string; onEnded: () => void;
  call?: { id: string; token: string }; onAi?: (handoff: AiHandoff) => void;
}) {
  const { data } = useSWR<Callers>(`/api/k/${token}/helpline/callers`, fetcher);
  const [asId, setAsId] = useState("");
  const [state, setState] = useState<"idle" | "calling" | "ended">("idle");
  const [lines, setLines] = useState<Line[]>([]);
  const [pressed, setPressed] = useState(0);
  const [notice, setNotice] = useState<string | null>(null);
  const ws = useRef<WebSocket | null>(null);
  const audio = useRef<AudioContext | null>(null);
  const playing = useRef<AudioBufferSourceNode[]>([]);
  const nextAt = useRef(0);
  const bottom = useRef<HTMLDivElement>(null);
  const handedOff = useRef(false);
  const autoDialled = useRef(false);

  const stopAudio = useCallback(() => {
    playing.current.forEach((s) => { try { s.stop(); } catch { /* already finished */ } });
    playing.current = [];
    nextAt.current = 0;
    stopSpeaking();
  }, []);

  const playClip = useCallback((b64: string) => {
    const ctx = audio.current;
    if (!ctx) return;
    const bin = atob(b64);
    const pcm = ulawToFloat(Uint8Array.from(bin, (c) => c.charCodeAt(0)));
    const buf = ctx.createBuffer(1, pcm.length, 8000);
    buf.copyToChannel(pcm, 0);
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.connect(ctx.destination);
    const at = Math.max(ctx.currentTime, nextAt.current);
    src.start(at);
    nextAt.current = at + buf.duration;
    playing.current.push(src);
  }, []);

  useEffect(() => { bottom.current?.scrollIntoView({ block: "end" }); }, [lines]);
  useEffect(() => () => { ws.current?.close(); stopAudio(); audio.current?.close().catch(() => {}); }, [stopAudio]);

  function dial() {
    setNotice(null);
    setLines([]);
    setPressed(0);
    handedOff.current = false;
    audio.current = new AudioContext();
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const path = call
      ? `/api/telephony/browser/call/${encodeURIComponent(call.id)}?token=${encodeURIComponent(call.token)}`
      : `/api/telephony/browser/helpline?token=${encodeURIComponent(token)}${asId ? `&as=${encodeURIComponent(asId)}` : ""}`;
    const sock = new WebSocket(`${proto}://${window.location.host}${path}`);
    ws.current = sock;
    setState("calling");
    sock.onopen = () => sock.send(JSON.stringify({ event: "start", start: { callId: "browser", streamId: "browser" } }));
    sock.onmessage = (e) => {
      const f = JSON.parse(e.data as string);
      if (f.event === "caption") {
        setLines((x) => [...x, { key: f.key, text: f.text }]);
        if (!f.audio && f.text) void speakInBrowser(f.text, captionLang(f.text));
      } else if (f.event === "ai") {
        handedOff.current = true; // the socket closes next: that is the hand-over, not the end of the call
        stopAudio();
        onAi?.({ call_id: f.call_id, token: f.token, purpose: f.purpose, opening: f.opening });
      } else if (f.event === "playAudio") {
        playClip(f.media.payload);
      } else if (f.event === "clearAudio") {
        stopAudio();
      }
    };
    sock.onclose = (e) => {
      if (handedOff.current) return;
      stopAudio();
      setState("ended");
      if (e.code === 4503) setNotice("The phone line is switched off (no PIN pepper on the server).");
      else if (e.code === 4403) setNotice(call ? "This call has ended." : "The helpline is not available on this line.");
    };
  }

  // Answering the agent's call opens the line straight away (no dialling). The dial waits one tick: React's
  // development mode mounts a screen twice, and a socket opened on the first mount would be closed by the
  // unmount in between, which hangs up the call before the karigar can press a key.
  useEffect(() => {
    if (!call || autoDialled.current) return;
    const t = window.setTimeout(() => {
      autoDialled.current = true;
      dial();
    }, 0);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [call?.id]);

  function press(key: string) {
    if (state !== "calling" || ws.current?.readyState !== WebSocket.OPEN) return;
    stopAudio(); // a key press cuts off the prompt, like a real phone line
    ws.current.send(JSON.stringify({ event: "dtmf", dtmf: { digit: key } }));
    setPressed((n) => n + 1);
  }

  useEffect(() => {
    if (state !== "calling") return;
    function onKey(event: KeyboardEvent) {
      if (event.repeat || event.ctrlKey || event.altKey || event.metaKey || !/^[0-9*#]$/.test(event.key)) return;
      event.preventDefault();
      press(event.key);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  function hangUp() {
    ws.current?.close();
    stopAudio();
    onEnded();
  }

  const status = state === "idle" ? "Keypad helpline" : state === "calling"
    ? (call ? "On call · answer with the keypad" : "On call · use the keypad") : "Call ended";

  return (
    <div className="flex h-full min-h-0 flex-col bg-[#1d1714] text-white">
      <div className="px-6 pb-4 pt-8 text-center">
        <p className="font-display text-xl font-semibold">{caller}</p>
        <p className="text-sm text-white/70" aria-live="polite" data-testid="keypad-status">{status}</p>
        {state === "calling" && (
          <p className="mt-2 text-sm tracking-widest text-white/70" aria-label={`${pressed} keys pressed`}>
            {"● ".repeat(Math.min(pressed, 12)).trim() || "·"}
          </p>
        )}
      </div>

      {state === "idle" && !call && data?.demo && data.callers.length > 0 && (
        <label className="mx-6 mb-4 block text-sm text-white/70">
          Call as (demo)
          <select value={asId} onChange={(e) => setAsId(e.target.value)} aria-label="Call as karigar"
            className="mt-2 h-12 w-full rounded-xl border border-white/20 bg-white/10 px-3 text-base text-white focus:border-[#e9c46a] focus:outline-none">
            <option value="">This phone’s karigar</option>
            {data.callers.map((c) => <option key={c.id} value={c.id} className="text-black">{c.name}</option>)}
          </select>
        </label>
      )}

      <div className="min-h-0 flex-1 space-y-2 overflow-y-auto px-4 pb-3" data-testid="keypad-lines">
        {lines.map((l, i) => (
          <p key={i} data-key={l.key} className="max-w-[90%] rounded-2xl rounded-bl-md bg-white/10 px-4 py-2 text-base leading-normal">{l.text}</p>
        ))}
        {notice && <p role="alert" className="rounded-xl bg-[#5a1e17] px-4 py-2 text-sm text-[#ffc9bf]">{notice}</p>}
        {state === "calling" && data?.demo && lines.some((l) => l.key === "enter_pin") && (
          <p className="text-center text-xs text-white/60">Demo PIN for every demo karigar: <span className="font-mono text-white/90">{DEMO_PIN}</span>, then #</p>
        )}
        <div ref={bottom} />
      </div>

      <div className="border-t border-white/10 px-6 pb-8 pt-4">
        {state !== "calling" ? (
          <div className="flex flex-col gap-3">
            {!call && (
              <button type="button" onClick={dial}
                className="h-12 rounded-full bg-[#2f9e5b] font-semibold text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#e9c46a]">
                {state === "ended" ? "Dial again" : "Dial the helpline"}
              </button>
            )}
            <button type="button" onClick={onEnded} className="h-12 rounded-full bg-white/10 font-medium text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#e9c46a]">
              {call ? "Close" : "Back"}
            </button>
          </div>
        ) : (
          <>
            <div className="mx-auto grid max-w-[280px] grid-cols-3 gap-3" role="group" aria-label="Keypad">
              {KEYS.map((k) => (
                <button key={k} type="button" onClick={() => press(k)} aria-label={`Key ${k}`}
                  className="h-14 rounded-full bg-white/15 text-xl font-medium hover:bg-white/25 focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#e9c46a]">
                  {k}
                </button>
              ))}
            </div>
            <div className="mt-4 flex justify-center">
              <button type="button" onClick={hangUp} aria-label="Hang up"
                className="flex size-16 items-center justify-center rounded-full bg-[#c0392b] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#e9c46a]">
                <PhoneOff className="size-7" aria-hidden />
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
