"use client";

import { useSyncExternalStore } from "react";

/**
 * Speech in the browser.
 * - Recording: MediaRecorder, sent to the backend (Sarvam) when speech is configured.
 * - Fallback recognition: the browser's own SpeechRecognition (Chrome supports hi-IN).
 * - Speaking: server audio (Sarvam Bulbul) when available, else the browser's speechSynthesis.
 */

type Recognition = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  maxAlternatives: number;
  start: () => void;
  stop: () => void;
  abort: () => void;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> & { length: number } }) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
};

const LOCALE: Record<string, string> = { hi: "hi-IN", en: "en-IN", bn: "bn-IN", kn: "kn-IN", te: "te-IN" };

export function browserRecognitionAvailable(): boolean {
  if (typeof window === "undefined") return false;
  const w = window as unknown as Record<string, unknown>;
  return Boolean(w.SpeechRecognition || w.webkitSpeechRecognition);
}

export function startRecognition(
  lang: string,
  onText: (text: string, final: boolean) => void,
  onEnd: (error?: string) => void,
): () => void {
  const w = window as unknown as Record<string, new () => Recognition>;
  const Ctor = w.SpeechRecognition || w.webkitSpeechRecognition;
  if (!Ctor) {
    onEnd("unsupported");
    return () => {};
  }
  const rec = new Ctor();
  rec.lang = LOCALE[lang] ?? "hi-IN";
  rec.interimResults = true;
  rec.continuous = false;
  rec.maxAlternatives = 1;
  rec.onresult = (e) => {
    let finalText = "";
    let interim = "";
    for (let i = 0; i < e.results.length; i++) {
      const r = e.results[i] as unknown as ArrayLike<{ transcript: string }> & { isFinal?: boolean };
      if (r.isFinal) finalText += r[0].transcript;
      else interim += r[0].transcript;
    }
    onText((finalText + " " + interim).trim(), Boolean(finalText) && !interim);
  };
  let ended = false;
  function finish(error?: string) {
    if (ended) return;
    ended = true;
    onEnd(error);
  }
  rec.onerror = (e) => finish(e.error);
  rec.onend = () => finish();
  try {
    rec.start();
  } catch {
    finish("unavailable");
  }
  return () => rec.stop();
}

export function recordingAvailable(): boolean {
  return typeof window !== "undefined" && typeof MediaRecorder !== "undefined" && !!navigator.mediaDevices?.getUserMedia;
}

export async function startRecording(): Promise<{ stop: () => Promise<Blob>; cancel: () => void }> {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
  const mime = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"].find(
    (m) => typeof MediaRecorder.isTypeSupported === "function" && MediaRecorder.isTypeSupported(m),
  );
  const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
  const chunks: BlobPart[] = [];
  rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
  rec.start();
  const release = () => stream.getTracks().forEach((t) => t.stop());
  return {
    stop: () =>
      new Promise<Blob>((resolve) => {
        rec.onstop = () => {
          release();
          resolve(new Blob(chunks, { type: (rec.mimeType || "audio/webm").split(";")[0] }));
        };
        rec.stop();
      }),
    cancel: () => {
      rec.onstop = null;
      if (rec.state !== "inactive") rec.stop();
      release();
    },
  };
}

let currentAudio: HTMLAudioElement | null = null;

export function stopSpeaking() {
  if (typeof window === "undefined") return;
  window.speechSynthesis?.cancel();
  currentAudio?.pause();
  currentAudio = null;
}

function pickVoice(lang: string): SpeechSynthesisVoice | undefined {
  const voices = window.speechSynthesis?.getVoices() ?? [];
  const want = LOCALE[lang] ?? "hi-IN";
  return voices.find((v) => v.lang === want) ?? voices.find((v) => v.lang.startsWith(want.slice(0, 2)));
}

export function speakInBrowser(text: string, lang: string): Promise<void> {
  return new Promise((resolve) => {
    if (typeof window === "undefined" || !window.speechSynthesis) return resolve();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = LOCALE[lang] ?? "hi-IN";
    const v = pickVoice(lang);
    if (v) u.voice = v;
    u.rate = 0.98;
    u.onend = () => resolve();
    u.onerror = () => resolve();
    window.speechSynthesis.speak(u);
  });
}

export async function playAudio(blob: Blob): Promise<void> {
  stopSpeaking();
  const url = URL.createObjectURL(blob);
  const audio = new Audio(url);
  currentAudio = audio;
  await new Promise<void>((resolve) => {
    audio.onended = () => resolve();
    audio.onerror = () => resolve();
    audio.play().catch(() => resolve());
  });
  URL.revokeObjectURL(url);
}

/** Speak with server audio when the backend can make it, else with the browser's voice. */
export async function say(text: string, lang: string, fetchAudio?: () => Promise<Blob>): Promise<void> {
  if (fetchAudio) {
    try {
      const blob = await fetchAudio();
      if (blob.size > 100) return playAudio(blob);
    } catch {
      /* fall through to the browser voice */
    }
  }
  return speakInBrowser(text, lang);
}

const noop = () => () => {};

/** Browser speech support, read after hydration so server and client render the same HTML. */
export function useSpeechSupport(): { recognition: boolean; recording: boolean } {
  const recognition = useSyncExternalStore(noop, browserRecognitionAvailable, () => false);
  const recording = useSyncExternalStore(noop, recordingAvailable, () => false);
  return { recognition, recording };
}

/** Convert a MediaRecorder clip into the mono PCM format used by Lyzr job dictation. */
export async function dictationWav(blob: Blob): Promise<Blob> {
  const rate = 24000;
  const decoder = new OfflineAudioContext(1, 1, rate);
  const decoded = await decoder.decodeAudioData(await blob.arrayBuffer());
  // MediaRecorder can pad the last packet after the 30-second stop timer.
  const frames = Math.min(Math.ceil(decoded.duration * rate), rate * 30);
  const mixer = new OfflineAudioContext(1, frames, rate);
  const source = mixer.createBufferSource();
  source.buffer = decoded;
  source.connect(mixer.destination);
  source.start();
  const samples = (await mixer.startRendering()).getChannelData(0);
  const buf = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buf);
  const label = (offset: number, value: string) =>
    new Uint8Array(buf, offset, value.length).set(new TextEncoder().encode(value));
  label(0, "RIFF");
  view.setUint32(4, buf.byteLength - 8, true);
  label(8, "WAVEfmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  label(36, "data");
  view.setUint32(40, samples.length * 2, true);
  samples.forEach((s, i) => view.setInt16(44 + i * 2, Math.round(Math.max(-1, Math.min(1, s)) * (s < 0 ? 32768 : 32767)), true));
  return new Blob([buf], { type: "audio/wav" });
}
