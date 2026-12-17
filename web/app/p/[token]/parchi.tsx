"use client";

import { AlertTriangle, Check, CheckCircle2, Mic, Printer, Square } from "lucide-react";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import useSWR from "swr";
import { PublicHeader } from "@/components/karigar/public-header";
import { RoleSwitch } from "@/components/role-switch";
import { LossCard } from "@/components/parchi/loss-card";
import { TermChanges } from "@/components/parchi/term-changes";
import { ParchiSlip } from "@/components/parchi/slip";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/field";
import { Card, DemoRibbon, Money, ReceiptCode, Skeleton, Weight } from "@/components/ui/primitives";
import { Sheet } from "@/components/ui/sheet";
import { api, errorText, directStream } from "@/lib/api";
import { fmtDate, fmtDateTime, formatMg, formatPaise } from "@/lib/format";
import { usePreferLang, useT } from "@/lib/i18n";
import { useLive } from "@/lib/live";
import { usePracticeTour } from "@/lib/practice-tour";
import { browserRecognitionAvailable, recordingAvailable, startRecognition, startRecording } from "@/lib/speech";
import type { ParchiView } from "@/lib/types";

const W = {
  hi: {
    title: "डिजिटल पर्ची", confirm: "सही है", wrong: "कुछ गलत है", confirmHint: "सोना और पर्ची की बातें सही हैं तो पक्का करें।",
    done: "पक्का हो गया", doneSub: "अब यह आपके और दुकान दोनों के रिकॉर्ड में है।", already: "यह पर्ची पहले ही पक्की हो चुकी है",
    disputeTitle: "क्या गलत है?", disputeHint: "बोलकर या लिखकर बताइए। आपकी बात जैसी है वैसी रिकॉर्ड में रहेगी।",
    send: "भेजें", speak: "बोलकर बताएँ", stop: "रोकें", disputed: "आपकी आपत्ति दर्ज है। मालिक पर्ची सुधारेंगे।",
    returns: "वापसी", settlement: "हिसाब", approve: "मंज़ूर है", disagree: "सहमत नहीं", settled: "हिसाब पक्का हुआ",
    waitingOwner: "दुकान की मंज़ूरी का इंतज़ार", youGet: "आपको मिलेगा", owed: "आपका कुल बाकी", payments: "भुगतान",
    notReceived: "नहीं मिला", disputedPay: "आपत्ति दर्ज", print: "प्रिंट", decision: { absorb: "फ़र्क दुकान उठाएगी", gold_back: "आप सोना वापस देंगे", adjust_pay: "मज़दूरी में से कटेगा" },
    settlementPin: "कारीगर का चार अंकों का पिन", practicePin: "अभ्यास पिन",
    piece: "गहना", scrap: "बचा सोना", dust: "धूल", stones: "नग", stale: "यह पर्ची बदल गई है — नई देखें।",
  },
  en: {
    title: "Digital parchi", confirm: "It's correct", wrong: "Something's wrong", confirmHint: "If the gold and the terms are right, confirm it.",
    done: "Confirmed", doneSub: "It is now on record for you and the shop.", already: "This parchi is already confirmed",
    disputeTitle: "What is wrong?", disputeHint: "Say it or type it. Your words are kept in the record exactly as given.",
    send: "Send", speak: "Say it", stop: "Stop", disputed: "Your doubt is on record. The owner will correct the parchi.",
    returns: "Returns", settlement: "Settlement", approve: "Approve", disagree: "Disagree", settled: "Settlement agreed",
    waitingOwner: "Waiting for the shop", youGet: "You will be paid", owed: "Owed to you in total", payments: "Payments",
    notReceived: "Not received", disputedPay: "Disputed", print: "Print", decision: { absorb: "The shop absorbs the difference", gold_back: "You return the gold", adjust_pay: "Adjusted against your labour" },
    settlementPin: "Karigar’s four-digit PIN", practicePin: "Practice PIN",
    piece: "Piece", scrap: "Scrap", dust: "Dust", stones: "Stones", stale: "This parchi changed — see the latest.",
  },
  kn: {
    title: "ಡಿಜಿಟಲ್ ಪರ್ಚಿ", confirm: "ಸರಿಯಾಗಿದೆ", wrong: "ಏನೋ ತಪ್ಪಾಗಿದೆ", confirmHint: "ಚಿನ್ನ ಮತ್ತು ಷರತ್ತುಗಳು ಸರಿಯಾಗಿದ್ದರೆ ದೃಢಪಡಿಸಿ.",
    done: "ದೃಢಪಟ್ಟಿದೆ", doneSub: "ಇದು ಈಗ ನಿಮ್ಮ ಮತ್ತು ಅಂಗಡಿಯ ದಾಖಲೆಯಲ್ಲಿದೆ.", already: "ಈ ಪರ್ಚಿ ಈಗಾಗಲೇ ದೃಢಪಟ್ಟಿದೆ",
    disputeTitle: "ಏನು ತಪ್ಪಾಗಿದೆ?", disputeHint: "ಮಾತನಾಡಿ ಅಥವಾ ಬರೆಯಿರಿ. ನಿಮ್ಮ ಮಾತು ಹೇಳಿದಂತೆಯೇ ದಾಖಲೆಯಲ್ಲಿ ಉಳಿಯುತ್ತದೆ.",
    send: "ಕಳುಹಿಸಿ", speak: "ಮಾತನಾಡಿ ಹೇಳಿ", stop: "ನಿಲ್ಲಿಸಿ", disputed: "ನಿಮ್ಮ ಆಕ್ಷೇಪ ದಾಖಲಾಗಿದೆ. ಮಾಲೀಕರು ಪರ್ಚಿಯನ್ನು ಸರಿಪಡಿಸುತ್ತಾರೆ.",
    returns: "ವಾಪಸಿ", settlement: "ಲೆಕ್ಕ ಇತ್ಯರ್ಥ", approve: "ಒಪ್ಪುತ್ತೇನೆ", disagree: "ಒಪ್ಪುವುದಿಲ್ಲ", settled: "ಲೆಕ್ಕ ಇತ್ಯರ್ಥವಾಯಿತು",
    waitingOwner: "ಅಂಗಡಿಯ ಒಪ್ಪಿಗೆಗೆ ಕಾಯುತ್ತಿದೆ", youGet: "ನಿಮಗೆ ಸಿಗುವುದು", owed: "ನಿಮಗೆ ಬರಬೇಕಾದ ಒಟ್ಟು ಬಾಕಿ", payments: "ಪಾವತಿಗಳು",
    notReceived: "ಸಿಕ್ಕಿಲ್ಲ", disputedPay: "ಆಕ್ಷೇಪ", print: "ಪ್ರಿಂಟ್", decision: { absorb: "ವ್ಯತ್ಯಾಸವನ್ನು ಅಂಗಡಿ ಭರಿಸುತ್ತದೆ", gold_back: "ನೀವು ಚಿನ್ನ ಹಿಂತಿರುಗಿಸುತ್ತೀರಿ", adjust_pay: "ನಿಮ್ಮ ಕೂಲಿಯಲ್ಲಿ ಹೊಂದಿಸಲಾಗುತ್ತದೆ" },
    settlementPin: "ಕಾರಿಗರ್‌ನ ನಾಲ್ಕು ಅಂಕೆಗಳ ಪಿನ್", practicePin: "ಅಭ್ಯಾಸದ ಪಿನ್",
    piece: "ಆಭರಣ", scrap: "ಉಳಿದ ಚಿನ್ನ", dust: "ಧೂಳು", stones: "ಹರಳುಗಳು", stale: "ಈ ಪರ್ಚಿ ಬದಲಾಗಿದೆ — ಹೊಸದನ್ನು ನೋಡಿ.",
  },
  te: {
    title: "డిజిటల్ పర్చీ", confirm: "సరిగ్గా ఉంది", wrong: "ఏదో తప్పుంది", confirmHint: "బంగారం, షరతులు సరిగ్గా ఉంటే ధృవీకరించండి.",
    done: "ధృవీకరించబడింది", doneSub: "ఇది ఇప్పుడు మీ రికార్డులో, దుకాణం రికార్డులో ఉంది.", already: "ఈ పర్చీ ఇప్పటికే ధృవీకరించబడింది",
    disputeTitle: "ఏమి తప్పు?", disputeHint: "మాట్లాడి లేదా రాసి చెప్పండి. మీ మాట చెప్పినట్లే రికార్డులో ఉంటుంది.",
    send: "పంపండి", speak: "మాట్లాడి చెప్పండి", stop: "ఆపండి", disputed: "మీ అభ్యంతరం నమోదైంది. యజమాని పర్చీని సరిచేస్తారు.",
    returns: "తిరిగి ఇవ్వడం", settlement: "లెక్క తేల్చడం", approve: "అంగీకారం", disagree: "అంగీకరించను", settled: "లెక్క తేలింది",
    waitingOwner: "దుకాణం అంగీకారం కోసం ఎదురుచూస్తోంది", youGet: "మీకు రావలసినది", owed: "మీకు రావలసిన మొత్తం బాకీ", payments: "చెల్లింపులు",
    notReceived: "అందలేదు", disputedPay: "అభ్యంతరం", print: "ప్రింట్", decision: { absorb: "తేడాను దుకాణం భరిస్తుంది", gold_back: "మీరు బంగారం తిరిగి ఇస్తారు", adjust_pay: "మీ కూలీలో సర్దుబాటు చేస్తారు" },
    settlementPin: "కారీగర్ నాలుగు అంకెల పిన్", practicePin: "అభ్యాస పిన్",
    piece: "నగ", scrap: "మిగిలిన బంగారం", dust: "ధూళి", stones: "రాళ్లు", stale: "ఈ పర్చీ మారింది — కొత్తది చూడండి.",
  },
};

export function ParchiScreen() {
  const { token } = useParams<{ token: string }>();
  const { lang, t } = useT();
  const w = W[lang];
  const tour = usePracticeTour();
  const guided = tour?.mode === "active" && tour.stage === 4;
  const { data, error, mutate } = useSWR<ParchiView>(
    `/api/p/${token}`,
    path => api<ParchiView>(path, { signal: guided ? AbortSignal.timeout(6000) : undefined }),
    { refreshInterval: current => guided && !current?.settlement?.owner_approved ? 2500 : 0 },
  );
  usePreferLang(data?.karigar.language);
  useLive(directStream(`/api/stream/p/${token}`), () => mutate());
  const [busy, setBusy] = useState<string | null>(null);
  const [flash, setFlash] = useState<string | null>(null);
  const [dispute, setDispute] = useState<{ kind: "parchi" | "settlement"; seq: number } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [settlementPin, setSettlementPin] = useState("");
  const pinReady = /^[0-9]{4}$/.test(settlementPin);

  if (error && !data) {
    return (
      <div className="min-h-dvh"><PublicHeader title={w.title} />
        <p className="mx-auto max-w-md p-8 text-center text-muted">{errorText(error)}</p></div>
    );
  }
  if (!data) return <div className="mx-auto max-w-2xl space-y-4 p-4"><Skeleton className="h-12" /><Skeleton className="h-96" /></div>;

  const shop = lang === "hi" && data.shop.name_local ? data.shop.name_local : data.shop.name;
  const name = lang === "hi" && data.karigar.name_local ? data.karigar.name_local.split(" ")[0] : data.karigar.name;

  async function act(key: string, path: string, body: object, ok?: string) {
    setBusy(key);
    setProblem(null);
    try {
      const r = await api<{ result: string; parchi: ParchiView }>(path, { body, retry: true });
      mutate(r.parchi, { revalidate: false });
      if (r.result === "already_confirmed") setFlash(w.already);
      else if (["stale_version", "stale_proposal"].includes(r.result)) setProblem(w.stale);
      else if (ok) setFlash(ok);
      return r.result;
    } catch (e) {
      setProblem(errorText(e));
    } finally {
      setBusy(null);
    }
  }

  const s = data.settlement;
  return (
    <div className="min-h-dvh pb-16" lang={lang}>
      <PublicHeader title={shop} sub={`${w.title} · #${data.job.job_no}`} />
      {/* Not during the guided tour: its steps move between the two sides themselves. */}
      {data.demo && tour?.mode !== "active" && <RoleSwitch current="karigar" />}
      <main data-jury="worker-record" className="mx-auto max-w-2xl space-y-5 px-4 pt-5">
        <h1 className="sr-only">{w.title} · #{data.job.job_no} · {shop}</h1>
        {data.demo && <div className="flex justify-center"><DemoRibbon label={{ en: "Demo · simulated data", hi: "डेमो · नकली डेटा", kn: "ಡೆಮೊ · ನಕಲಿ ಡೇಟಾ", te: "డెమో · నకిలీ డేటా" }[lang]} /></div>}

        {flash && (
          <div role="status" className="flex items-center gap-3 rounded-2xl bg-ok px-4 py-3 text-white shadow-lift animate-rise">
            <CheckCircle2 className="size-6 shrink-0" aria-hidden />
            <div><p className="font-semibold">{flash}</p>{flash === w.done && <p className="text-sm text-white/85">{w.doneSub}</p>}</div>
          </div>
        )}
        {problem && <p role="alert" className="rounded-2xl bg-bad-soft px-4 py-3 text-sm font-medium text-bad">{problem}</p>}

        <ParchiSlip lang={lang} d={{
          shopName: shop, karigarName: name, jobNo: data.job.job_no, receiptId: data.receipt.id, item: data.job.item,
          karat: data.job.karat, fineness: data.job.fineness, issuedMg: data.job.issued_mg, fineMg: data.job.fine_mg,
          topUps: data.job.issues.map((i) => i.gross_mg), wastageBp: data.job.wastage_bp, labourPaise: data.job.labour_paise,
          dueDate: data.job.due_date, issuedAt: data.owner_side.at, issueCode: data.receipt.code,
          confirmed: data.karigar_side.confirmed, confirmedAt: data.karigar_side.at, confirmCode: data.karigar_side.code,
          disputed: data.job.status === "disputed",
        }} />

        <TermChanges changes={data.term_changes} endpoint={`/api/p/${token}/term-change`} worker onChanged={() => mutate()} />

        {data.can_confirm && (
          <Card className="space-y-3 p-4 no-print">
            <p className="text-center text-sm text-muted">{w.confirmHint}</p>
            <Button size="xl" variant="ok" full loading={busy === "confirm"} icon={<Check className="size-6" strokeWidth={3} />}
              onClick={() => act("confirm", `/api/p/${token}/confirm`, { version_seq: data.version_seq }, w.done)}>
              {w.confirm}
            </Button>
            <Button size="lg" variant="secondary" full icon={<AlertTriangle className="size-5 text-warn" />} onClick={() => setDispute({ kind: "parchi", seq: data.version_seq })}>
              {w.wrong}
            </Button>
          </Card>
        )}

        {data.disputes.filter((d) => !d.resolved).map((d, i) => (
          <p key={i} className="rounded-2xl border border-bad/25 bg-bad-soft/60 px-4 py-3 text-sm text-ink">“{d.text}” <span className="block pt-1 text-xs text-bad">{w.disputed}</span></p>
        ))}

        {data.returns.length > 0 && (
          <Card className="p-4">
            <p className="mb-2 font-semibold">{w.returns}</p>
            {data.returns.map((r) => (
              <div key={r.return_no} className="grid grid-cols-2 gap-x-4 gap-y-1 border-t border-line py-2 text-sm first:border-0 sm:grid-cols-4">
                <span>{w.piece}: <Weight mg={r.piece_mg} size="sm" /></span>
                {r.stones_mg > 0 && <span>{w.stones}: <Weight mg={r.stones_mg} size="sm" /></span>}
                <span>{w.scrap}: <Weight mg={r.scrap_mg} size="sm" /></span>
                <span>{w.dust}: <Weight mg={r.dust_mg} size="sm" /></span>
              </div>
            ))}
          </Card>
        )}

        {data.loss && <LossCard loss={data.loss} lang={lang} showNote={false} />}

        {s && (
          <Card data-jury="worker-settlement" className="space-y-4 p-5">
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-muted">{w.settlement}</p>
            <p className="text-lg font-semibold">{w.decision[s.option]}{s.adjust_paise ? ` · ${formatPaise(-s.adjust_paise)}` : ""}{s.gold_back_mg ? ` · ${formatMg(s.gold_back_mg)}` : ""}</p>
            <div className="flex items-baseline justify-between rounded-xl bg-paper-deep/60 px-4 py-3">
              <span className="text-muted">{w.youGet}</span><Money paise={s.owed_after_paise} className="text-2xl" />
            </div>
            {data.can_settle ? (
              <div className="space-y-2 no-print">
                <label className="block text-sm font-semibold">
                  {w.settlementPin}
                  <input type="password" inputMode="numeric" autoComplete="off" maxLength={4}
                    className="mt-1 block w-full max-w-48 rounded-xl border border-line-strong bg-paper px-3 py-2"
                    value={settlementPin} onChange={event => setSettlementPin(event.target.value.replace(/[^0-9]/g, ""))} />
                </label>
                {guided && data.practice_workspace === tour.practice.shop_id &&
                  <p className="text-sm text-muted">{w.practicePin} {tour.practice.pin_hint}</p>}
                <div className="grid grid-cols-2 gap-2">
                {/* In the guided step the point is the karigar's veto: Disagree leads, Approve steps back. */}
                <Button size="lg" variant={guided ? "ghost" : "ok"} disabled={!pinReady} loading={busy === "settle"} onClick={async () => {
                  await act("settle", `/api/p/${token}/settlement`, { approve: true, proposal_seq: s.seq, pin: settlementPin }, w.settled);
                  setSettlementPin("");
                }}>
                  {w.approve}
                </Button>
                <Button size="lg" variant={guided ? "primary" : "secondary"} disabled={!pinReady} data-tour="worker-reject"
                  className={guided ? "order-first ring-2 ring-gold ring-offset-2" : ""}
                  onClick={() => setDispute({ kind: "settlement", seq: s.seq })}>{w.disagree}</Button>
                </div>
              </div>
            ) : s.karigar_approved && s.owner_approved ? (
              <p className="flex items-center gap-2 font-semibold text-ok"><CheckCircle2 className="size-5" aria-hidden /> {w.settled}</p>
            ) : s.disputed ? (
              <p className="text-sm font-semibold text-bad">{w.disputed}</p>
            ) : (
              <p className="text-sm text-muted">{w.waitingOwner}</p>
            )}
          </Card>
        )}

        {data.payments.length > 0 && (
          <Card className="p-5">
            <p className="mb-3 font-semibold">{w.payments}</p>
            <ul className="space-y-2">
              {data.payments.map((p) => (
                <li key={p.seq} className="space-y-2 rounded-xl bg-paper-deep/50 px-3 py-2.5">
                  <div className="flex items-center justify-between gap-3">
                    <span className="text-sm">{fmtDate(p.date, lang)} · {p.method.toUpperCase()}</span>
                    <Money paise={p.amount_paise} />
                  </div>
                  <p className="text-xs text-muted">{[t("pay.recorded_shop"), p.confirmed && t("pay.confirmed_worker"),
                    p.bank_matched && t("pay.bank_matched")].filter(Boolean).join(" · ")}</p>
                  <span className="flex items-center gap-2">
                    {!p.confirmed && !p.disputed && (
                      <button type="button" className="no-print rounded-lg px-2 py-2 text-xs font-semibold text-ok hover:bg-ok-soft"
                        disabled={busy !== null}
                        onClick={() => act(`pay${p.seq}`, `/api/p/${token}/payment-confirm`, { payment_seq: p.seq })}>
                        {t("pay.received")}
                      </button>
                    )}
                    {p.disputed ? <span className="text-xs font-bold text-bad">{w.disputedPay}</span> : (
                      <button className="no-print rounded-lg px-2 py-1 text-xs font-semibold text-bad hover:bg-bad-soft" disabled={busy !== null}
                        onClick={() => act(`pay${p.seq}`, `/api/p/${token}/payment-dispute`, { payment_seq: p.seq, text: "not received" })}>
                        {w.notReceived}
                      </button>
                    )}
                  </span>
                </li>
              ))}
            </ul>
          </Card>
        )}

        <Card className="flex items-center justify-between p-5">
          <div>
            <p className="text-sm text-muted">{w.owed}</p>
            {data.payments.some((p) => p.disputed) && <p className="text-xs text-bad">{t("pay.disputed_balance")}</p>}
            <Money paise={data.total_owed_paise} className="text-2xl" />
          </div>
          <button onClick={() => window.print()} className="no-print inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-semibold text-muted hover:bg-ink/5">
            <Printer className="size-4" aria-hidden /> {w.print}
          </button>
        </Card>

        {data.karigar_side.code && (
          <p className="text-center text-xs text-muted">
            {fmtDateTime(data.karigar_side.at, lang)} · <ReceiptCode code={data.karigar_side.code} size="sm" />
          </p>
        )}
      </main>

      {dispute !== null && <DisputeSheet key={`${dispute.kind}-${dispute.seq}`} open title={w.disputeTitle} hint={w.disputeHint} sendLabel={w.send} speakLabel={w.speak} stopLabel={w.stop}
        token={token} lang={lang} onClose={() => setDispute(null)}
        onSend={async (text, audioId) => {
          if (dispute.kind === "settlement") {
            await act("dispute", `/api/p/${token}/settlement`, { approve: false, proposal_seq: dispute.seq, text, audio_id: audioId, pin: settlementPin });
            setSettlementPin("");
            setDispute(null);
            return;
          }
          // Optimistic: he sees it on record at once; the sheet comes back if the server refuses it.
          const sent = dispute;
          setDispute(null);
          setFlash(w.disputed);
          const r = await act("dispute", `/api/p/${token}/dispute`, { version_seq: sent.seq, text, audio_id: audioId });
          if (r !== "disputed") {
            setFlash(null);
            setDispute(sent);
          }
        }} busy={busy === "dispute"} />}
    </div>
  );
}

function DisputeSheet({ open, onClose, onSend, title, hint, sendLabel, speakLabel, stopLabel, token, lang, busy }: {
  open: boolean; onClose: () => void; onSend: (text: string, audioId?: string) => void; title: string; hint: string;
  sendLabel: string; speakLabel: string; stopLabel: string; token: string; lang: string; busy: boolean;
}) {
  const { t } = useT();
  const [text, setText] = useState("");
  const [working, setWorking] = useState(false);
  const [failure, setFailure] = useState(false);
  const active = useRef(false);
  const [audioId, setAudioId] = useState<string | undefined>();
  const [rec, setRec] = useState(false);
  const recorder = useRef<Awaited<ReturnType<typeof startRecording>> | null>(null);
  const stopRecog = useRef<null | (() => void)>(null);

  useEffect(() => {
    active.current = true;
    return () => {
      active.current = false;
      recorder.current?.cancel();
      stopRecog.current?.();
    };
  }, []);

  async function toggle() {
    setFailure(false);
    setWorking(true);
    if (rec) {
      setRec(false);
      stopRecog.current?.();
      const r = recorder.current;
      recorder.current = null;
      try {
        if (!r) return;
        const blob = await r.stop();
        if (!active.current) return;
        const form = new FormData();
        form.append("audio", blob, "note.webm");
        form.append("language", lang);
        const res = await api<{ audio_id: string; text: string }>(`/api/p/${token}/voice-note`, { form });
        if (!active.current) return;
        setAudioId(res.audio_id);
        if (res.text) setText((current) => current || res.text.slice(0, 500));
      } catch {
        if (active.current) setFailure(true);
      } finally {
        if (active.current) setWorking(false);
      }
      return;
    }
    try {
      const capture = await startRecording();
      if (!active.current) { capture.cancel(); return; }
      recorder.current = capture;
      setAudioId(undefined);
      setRec(true);
      if (browserRecognitionAvailable()) {
        stopRecog.current = startRecognition(lang, (words) => {
          if (active.current) setText(words.slice(0, 500));
        }, () => { stopRecog.current = null; });
      }
    } catch {
      if (active.current) setFailure(true);
    } finally {
      if (active.current) setWorking(false);
    }
  }

  return (
    <Sheet open={open} onClose={onClose} title={title} description={hint}
      footer={<Button full size="lg" loading={busy} disabled={rec || working || (!text.trim() && !audioId)} onClick={() => onSend(text.trim(), audioId)}>{sendLabel}</Button>}>
      <div className="space-y-3 pt-2">
        <Textarea value={text} onChange={(e) => setText(e.target.value)} rows={3} maxLength={500} aria-label={title}
          placeholder={{ en: "e.g. I got 62 grams, not 62.4", hi: "जैसे: 62 ग्राम ही मिला, 62.4 नहीं", kn: "ಉದಾ: ನನಗೆ 62 ಗ್ರಾಂ ಮಾತ್ರ ಸಿಕ್ಕಿದೆ, 62.4 ಅಲ್ಲ", te: "ఉదా: నాకు 62 గ్రాములే వచ్చాయి, 62.4 కాదు" }[lang as "en" | "hi" | "kn" | "te"]} />
        <Button type="button" variant={rec ? "ok" : "secondary"} full onClick={toggle} disabled={working || busy || !recordingAvailable()}
          icon={rec ? <Square className="size-4 fill-current" /> : <Mic className="size-5" />}>
          {rec ? stopLabel : speakLabel}
        </Button>
        {audioId && <p role="status" className="text-center text-sm text-ok">{t("dispute.audio_saved")}</p>}
        {failure && <p role="alert" className="text-sm text-bad">{t("dispute.audio_failed")}</p>}
      </div>
    </Sheet>
  );
}
