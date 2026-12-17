"use client";

import { Bot, MessageCircle, Phone, PhoneCall, PhoneIncoming, PhoneOff } from "lucide-react";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import useSWR from "swr";
import { CallScreen } from "@/components/karigar/call-screen";
import { type AiHandoff, KeypadCall } from "@/components/karigar/keypad-call";
import { WaThread } from "@/components/karigar/wa-thread";
import { api, errorText, fetcher, directStream } from "@/lib/api";
import { LANGS, LANG_NAMES, type Lang } from "@/lib/format";
import { translate, useT } from "@/lib/i18n";
import { useLive } from "@/lib/live";
import type { CallTurns, WaMessage } from "@/lib/types";

type Thread = { name: string; phone: string; language: Lang; language_chosen: boolean; shop: string; provider: string; messages: WaMessage[] };
type Ring = { call_id: string; token: string; purpose: string };
type Active = { call_id: string; token: string; purpose: string; opening?: CallTurns | null; caller: string };

/** A soft two-tone ring made in the browser (no audio files to load). */
function useRingtone(on: boolean) {
  useEffect(() => {
    if (!on || typeof window === "undefined") return;
    const Ctx = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!Ctx) return;
    const ctx = new Ctx();
    let stopped = false;
    const burst = () => {
      if (stopped) return;
      for (const [f, t] of [[880, 0], [660, 0.18], [880, 0.5], [660, 0.68]] as const) {
        const o = ctx.createOscillator();
        const g = ctx.createGain();
        o.frequency.value = f;
        g.gain.setValueAtTime(0.0001, ctx.currentTime + t);
        g.gain.exponentialRampToValueAtTime(0.18, ctx.currentTime + t + 0.02);
        g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + t + 0.16);
        o.connect(g).connect(ctx.destination);
        o.start(ctx.currentTime + t);
        o.stop(ctx.currentTime + t + 0.18);
      }
      navigator.vibrate?.([400, 200, 400]);
    };
    burst();
    const id = setInterval(burst, 2200);
    return () => {
      stopped = true;
      clearInterval(id);
      navigator.vibrate?.(0);
      ctx.close().catch(() => {});
    };
  }, [on]);
}

export function PhoneScreen() {
  const { token } = useParams<{ token: string }>();
  const { lang, setLang } = useT();
  const [chosen, choose] = useState<Lang | null>(null);
  const { data, error, mutate } = useSWR<Thread>(`/api/sim/whatsapp/${token}`, fetcher, { refreshInterval: 3500 });
  const uiLanguage = chosen ?? (data?.language_chosen ? data.language : lang);
  const label = (key: Parameters<typeof translate>[1], vars?: Record<string, string>) => translate(uiLanguage, key, vars);
  const [languageError, setLanguageError] = useState<string | null>(null);
  const [tab, setTab] = useState<"wa" | "calls">("wa");
  // A ringing call comes from the live stream, with a slow poll as the safety net.
  const { data: polled, mutate: repoll } = useSWR<{ ringing: Ring | null }>(`/api/k/${token}/calls/active`, fetcher,
    { refreshInterval: 2000 });
  const [pushed, setPushed] = useState<Ring | null>(null);
  const [done, setDone] = useState<Set<string>>(new Set());
  const [active, setActive] = useState<Active | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [unlocked, setUnlocked] = useState(false);
  const [keypad, setKeypad] = useState(false);
  // The agent's call, answered: language, name and PIN on the keypad first, then the call screen.
  const [answered, setAnswered] = useState<Ring | null>(null);
  const candidate = pushed ?? polled?.ringing ?? null;
  const ring = candidate && !done.has(candidate.call_id) ? candidate : null;
  const finish = (id: string) => setDone((d) => new Set(d).add(id));

  const connected = useLive(directStream(`/api/stream/k/${token}`), (m) => {
    if (m.kind === "call_ringing" && m.call_id && m.token) {
      setPushed({ call_id: m.call_id, token: m.token, purpose: m.purpose ?? "manual" });
    } else if (m.kind === "call_ended" && m.call_id) {
      finish(m.call_id);
      setPushed((p) => (p?.call_id === m.call_id ? null : p));
      repoll();
    } else {
      if (m.kind === "language" && m.language) choose(m.language);
      mutate();
    }
  });

  useRingtone(Boolean(ring) && !active && !answered && unlocked);

  async function changeLanguage(picked: Lang) {
    choose(picked);
    setLang(picked);
    setLanguageError(null);
    try {
      await api(`/api/sim/whatsapp/${token}/send`, { body: { text: LANG_NAMES[picked] } });
      mutate();
    } catch (err) {
      setLanguageError(errorText(err));
    }
  }

  async function decline() {
    if (!ring) return;
    finish(ring.call_id);
    setPushed(null);
    await api(`/api/calls/${ring.call_id}/hangup?token=${encodeURIComponent(ring.token)}&decline=true`, { body: {} }).catch(() => {});
    repoll();
  }

  async function callLine() {
    try {
      const r = await api<{ call_id: string; token: string; lines: string[]; ended: boolean; unknown: boolean }>(`/api/k/${token}/call-line`, { body: {} });
      if (r.unknown || !r.call_id) return setNotice(r.lines.join(" "));
      setActive({ call_id: r.call_id, token: r.token, purpose: "inbound", caller: label("phone.ledger_line"),
        opening: { lines: r.lines, ended: r.ended, outcome: null, status: "in_progress", speech: false, lang: data?.language ?? uiLanguage } });
    } catch (e) {
      setNotice(errorText(e));
    }
  }

  const shopName = data?.shop ?? "Shop";

  return (
    <div data-jury="phone" lang={uiLanguage} className="flex min-h-dvh items-stretch justify-center bg-[#2a211c] sm:items-center sm:py-6" onPointerDown={() => setUnlocked(true)}>
      <div className="relative flex h-dvh w-full max-w-[420px] flex-col overflow-hidden bg-paper sm:h-[860px] sm:rounded-[44px] sm:border-[10px] sm:border-[#120e0c] sm:shadow-2xl">
        {/* status + header */}
        <header className="flex items-center gap-3 bg-[#1f4d3a] px-4 pb-3 pt-[max(0.75rem,env(safe-area-inset-top))] text-white">
          <span className="flex size-10 items-center justify-center rounded-full bg-white/15 font-display font-semibold">{data?.name?.[0] ?? "R"}</span>
          <div className="min-w-0 flex-1">
            <h1 className="truncate text-base font-semibold">{data ? label("phone.title", { name: data.name }) : label("phone.default_title")}</h1>
            <p className="flex items-center gap-1.5 text-xs text-white/70">
              <span className={`size-1.5 rounded-full ${connected ? "bg-[#8fd3a9]" : "bg-white/40"}`} aria-hidden />
              {label("phone.demo")}
            </p>
          </div>
          <select data-jury="language" aria-label="Language" value={uiLanguage}
            onChange={(e) => void changeLanguage(e.target.value as Lang)}
            className="rounded-lg border border-white/20 bg-[#1f4d3a] px-2 py-1 text-sm">
            {LANGS.map((language) => <option value={language} key={language}>{LANG_NAMES[language]}</option>)}
          </select>
        </header>
        {languageError && <p role="alert" className="bg-bad-soft px-3 py-2 text-sm text-bad">{languageError}</p>}
        <nav className="grid grid-cols-2 bg-[#1f4d3a] text-sm font-semibold text-white/70" role="tablist">
          {([["wa", "phone.wa", MessageCircle], ["calls", "phone.calls", Phone]] as const).map(([id, key, Icon]) => (
            <button data-jury={id === "wa" ? "chat-tab" : "calls"} key={id} role="tab" aria-selected={tab === id} onClick={() => setTab(id)}
              className={`flex items-center justify-center gap-1.5 border-b-[3px] py-2.5 ${tab === id ? "border-[#e9c46a] text-white" : "border-transparent"}`}>
              <Icon className="size-4" aria-hidden /> {label(key)}
            </button>
          ))}
        </nav>

        <main className="min-h-0 flex-1">
          {error ? (
            <p className="p-6 text-center text-muted">{errorText(error)}</p>
          ) : tab === "wa" ? (
            data ? <WaThread uiLanguage={uiLanguage} language={data.language} token={token} messages={data.messages} onSent={() => mutate()} shopName={shopName} /> : <p className="p-6 text-muted">Loading…</p>
          ) : (
            <div className="flex h-full flex-col items-center justify-center gap-4 p-8 text-center">
              <PhoneCall className="size-10 text-gold" aria-hidden />
              <p className="font-display text-xl font-semibold">{label("phone.ledger_line")}</p>
              <p className="text-sm text-muted">{label("phone.call_hint")}</p>
              <button onClick={callLine} className="h-12 rounded-full bg-ok px-6 font-semibold text-white shadow-lift">{label("phone.call_now")}</button>
              <button data-jury="open-keypad" onClick={() => setKeypad(true)} className="h-12 rounded-full border border-line px-6 font-semibold">{label("phone.keypad")}</button>
              {notice && <p className="text-sm text-bad">{notice}</p>}
            </div>
          )}
        </main>

        {/* incoming call */}
        {ring && !active && !answered && (
          <div className="absolute inset-0 z-20 flex flex-col items-center justify-between bg-gradient-to-b from-[#2b211c] to-[#120d0b] px-8 pb-14 pt-20 text-white animate-rise" role="alertdialog" aria-label={label("phone.incoming")}>
            <div className="flex flex-col items-center gap-3 text-center">
              <PhoneIncoming className="size-6 text-[#8fd3a9] animate-ring" aria-hidden />
              <p className="text-sm uppercase tracking-[0.2em] text-white/60">{label("phone.incoming")}</p>
              <span className="mt-4 flex size-24 items-center justify-center rounded-full bg-white/10 ring-1 ring-white/15"><Bot className="size-11 text-[#e9c46a]" aria-hidden /></span>
              <p className="font-display text-2xl font-semibold">{shopName}</p>
              <p className="text-sm text-white/60">{label("phone.assistant")}</p>
              {!unlocked && <p className="mt-2 rounded-full bg-white/10 px-3 py-1 text-xs text-white/70">{label("phone.ring_hint")}</p>}
            </div>
            <div className="flex w-full items-center justify-around">
              <button onClick={decline} aria-label={label("phone.decline")} className="flex size-18 items-center justify-center rounded-full bg-[#c0392b] shadow-lift"><PhoneOff className="size-8" aria-hidden /></button>
              <button onClick={() => { setAnswered(ring); finish(ring.call_id); setPushed(null); }} aria-label={label("phone.answer")}
                className="flex size-18 items-center justify-center rounded-full bg-[#2f9e5b] shadow-lift animate-pulse-soft"><Phone className="size-8" aria-hidden /></button>
            </div>
          </div>
        )}
        {keypad && (
          <div className="absolute inset-0 z-30">
            <KeypadCall uiLanguage={uiLanguage} token={token} caller={shopName} onEnded={() => { setKeypad(false); setTab("wa"); mutate(); repoll(); }}
              onAi={(a: AiHandoff) => { setKeypad(false); setActive({ ...a, caller: shopName }); }} />
          </div>
        )}
        {answered && (
          <div className="absolute inset-0 z-30">
            <KeypadCall uiLanguage={uiLanguage} token={token} caller={shopName} call={{ id: answered.call_id, token: answered.token }}
              onEnded={() => { setAnswered(null); setTab("wa"); mutate(); repoll(); }}
              onAi={(a: AiHandoff) => { setAnswered(null); setActive({ ...a, caller: shopName }); }} />
          </div>
        )}
        {active && (
          <div className="absolute inset-0 z-30">
            <CallScreen callId={active.call_id} token={active.token} purpose={active.purpose} opening={active.opening}
              caller={active.caller} onEnded={() => { setActive(null); setTab("wa"); mutate(); repoll(); }} />
          </div>
        )}
      </div>
    </div>
  );
}
