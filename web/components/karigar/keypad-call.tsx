"use client";

import { PhoneOff } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import useSWR from "swr";
import { fetcher } from "@/lib/api";
import { speakInBrowser, stopSpeaking } from "@/lib/speech";

type Callers = { demo: boolean; me: string; callers: { id: string; name: string; language: string }[] };
type Line = { key: string; text: string };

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
 * The keypad helpline in the browser: a feature-phone dial pad on the same server line a real call uses.
 * Digits go to the server as keypresses; prompts come back as audio (or as text this page speaks).
 * In demo mode a picker chooses which seeded karigar is calling.
 */
export function KeypadCall({ token, caller, onEnded }: { token: string; caller: string; onEnded: () => void }) {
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
    audio.current = new AudioContext();
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const q = `token=${encodeURIComponent(token)}${asId ? `&as=${encodeURIComponent(asId)}` : ""}`;
    const sock = new WebSocket(`${proto}://${window.location.host}/api/telephony/browser/helpline?${q}`);
    ws.current = sock;
    setState("calling");
    sock.onopen = () => sock.send(JSON.stringify({ event: "start", start: { callId: "browser", streamId: "browser" } }));
    sock.onmessage = (e) => {
      const f = JSON.parse(e.data as string);
      if (f.event === "caption") {
        setLines((x) => [...x, { key: f.key, text: f.text }]);
        if (!f.audio && f.text) void speakInBrowser(f.text, /[ऀ-ॿ]/.test(f.text) ? "hi" : "en");
      } else if (f.event === "playAudio") {
        playClip(f.media.payload);
      } else if (f.event === "clearAudio") {
        stopAudio();
      }
    };
    sock.onclose = (e) => {
      stopAudio();
      setState("ended");
      if (e.code === 4503) setNotice("The helpline is switched off (no PIN pepper on the server).");
      else if (e.code === 4403) setNotice("The helpline is not available on this line.");
    };
  }

  function press(key: string) {
    if (state !== "calling" || ws.current?.readyState !== WebSocket.OPEN) return;
    stopAudio(); // a key press cuts off the prompt, like a real phone line
    ws.current.send(JSON.stringify({ event: "dtmf", dtmf: { digit: key } }));
    setPressed((n) => n + 1);
  }

  function hangUp() {
    ws.current?.close();
    stopAudio();
    onEnded();
  }

  const status = state === "idle" ? "Keypad helpline" : state === "calling" ? "On call · use the keypad" : "Call ended";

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

      {state === "idle" && data?.demo && data.callers.length > 0 && (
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
        <div ref={bottom} />
      </div>

      <div className="border-t border-white/10 px-6 pb-8 pt-4">
        {state !== "calling" ? (
          <div className="flex flex-col gap-3">
            <button type="button" onClick={dial}
              className="h-12 rounded-full bg-[#2f9e5b] font-semibold text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#e9c46a]">
              {state === "ended" ? "Dial again" : "Dial the helpline"}
            </button>
            <button type="button" onClick={onEnded} className="h-12 rounded-full bg-white/10 font-medium text-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-[#e9c46a]">
              Back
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
