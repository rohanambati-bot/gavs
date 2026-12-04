"use client";

import { Clock, FastForward, Lock, PhoneCall, RotateCcw, ShieldAlert, Smartphone, Sparkles, UserCog } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import useSWR, { useSWRConfig } from "swr";
import { Button, ButtonLink } from "@/components/ui/button";
import { Card, CopyButton, DemoRibbon } from "@/components/ui/primitives";
import { QR } from "@/components/ui/qr";
import { Sheet } from "@/components/ui/sheet";
import { toast } from "@/components/ui/toast";
import { api, errorText, fetcher } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { useT } from "@/lib/i18n";
import type { DemoState } from "@/lib/types";

const W = {
  en: {
    title: "Demo controls",
    sub: "Run the story, reset, and run it again between judges.",
    clock: "Demo clock",
    real: "Real time",
    backReal: "Back to real time",
    s1t: "The owner speaks the job",
    s1p: "If the mic fails on stage, create it in one tap.",
    openNew: "Open New job",
    create: "Create the slide 6 job",
    created: "Slide 6 job issued and sent to Ramesh",
    s2t: "A judge plays Ramesh",
    s2p: "Open the job and put its QR on the projector. The judge confirms on their own phone; the owner’s screen turns green live.",
    due: "due",
    s3t: "The agent calls before the due date",
    s3p: "Jump the clock to one day before the due date. The agent rings Ramesh’s phone within seconds. Ramesh says “do din aur lagenge”.",
    jump: "Jump to 1 day before due",
    ring: "Ring now (no jump)",
    ringing: "Ringing Ramesh now",
    s4t: "Return from a photo of the scale",
    s4p: "Piece 52.310 g, scrap 2.940 g, dust 0.538 g → 1.620 g unexplained, ₹19,947. Both approve; record the payment.",
    logReturn: "Log the return",
    s5t: "Nobody can quietly rewrite the record",
    s5p: "First the app itself tries to edit the return and is refused. Then a database admin bypasses the lock and changes one weight. Press Verify.",
    appEdit: "Try to edit from the app",
    insider: "Insider edit",
    verify: "Go to Verify",
    phone: "Ramesh’s phone",
    phoneHint: "Open on the team phone: WhatsApp and the agent’s calls land here.",
    between: "Between runs",
    rounds: "Run the agent’s rounds now",
    reset: "Reset demo data",
    resetQ: "Reset demo data?",
    resetD: "Wipes everything (including the record) and reloads the simulated shop. Demo mode only.",
    resetP: "The clock returns to real time. Phone links stay the same.",
    resetBtn: "Reset",
    resetDone: "Demo reset",
  },
  hi: {
    title: "डेमो नियंत्रण",
    sub: "कहानी चलाइए, रीसेट कीजिए और अगले जज के लिए फिर चलाइए।",
    clock: "डेमो घड़ी",
    real: "असली समय",
    backReal: "असली समय पर लौट आए",
    s1t: "मालिक काम बोलकर बताता है",
    s1p: "मंच पर माइक न चले तो एक टैप में बना लीजिए।",
    openNew: "नया काम खोलें",
    create: "स्लाइड 6 वाला काम बनाएँ",
    created: "स्लाइड 6 का काम जारी हुआ और रमेश को भेजा",
    s2t: "एक जज रमेश बनता है",
    s2p: "काम खोलकर उसका QR प्रोजेक्टर पर दिखाइए। जज अपने फ़ोन पर पक्का करता है; मालिक की स्क्रीन लाइव हरी हो जाती है।",
    due: "देय",
    s3t: "एजेंट तारीख से पहले फ़ोन करता है",
    s3p: "घड़ी को तारीख से एक दिन पहले ले जाइए। एजेंट कुछ ही सेकंड में रमेश का फ़ोन बजाता है। रमेश कहता है “दो दिन और लगेंगे”।",
    jump: "तारीख से 1 दिन पहले जाएँ",
    ring: "अभी फ़ोन लगाएँ (बिना छलांग)",
    ringing: "अभी रमेश को फ़ोन लग रहा है",
    s4t: "तराज़ू की फ़ोटो से वापसी",
    s4p: "गहना 52.310 g, बचा सोना 2.940 g, धूल 0.538 g → 1.620 g बेहिसाब, ₹19,947। दोनों मंज़ूर करें; भुगतान दर्ज करें।",
    logReturn: "वापसी दर्ज करें",
    s5t: "कोई भी चुपचाप रिकॉर्ड नहीं बदल सकता",
    s5p: "पहले ऐप खुद वापसी बदलने की कोशिश करता है और मना कर दिया जाता है। फिर डेटाबेस एडमिन ताला तोड़कर एक वज़न बदलता है। “जाँचें” दबाइए।",
    appEdit: "ऐप से बदलने की कोशिश",
    insider: "अंदर वाले का बदलाव",
    verify: "जाँच पर जाएँ",
    phone: "रमेश का फ़ोन",
    phoneHint: "टीम के फ़ोन पर खोलिए: WhatsApp और एजेंट की कॉल यहीं आती हैं।",
    between: "दो रन के बीच",
    rounds: "एजेंट के राउंड अभी चलाएँ",
    reset: "डेमो डेटा रीसेट करें",
    resetQ: "डेमो डेटा रीसेट करें?",
    resetD: "सब कुछ (रिकॉर्ड समेत) मिटाकर नकली दुकान फिर लोड करता है। सिर्फ़ डेमो मोड में।",
    resetP: "घड़ी असली समय पर लौटती है। फ़ोन के लिंक वही रहते हैं।",
    resetBtn: "रीसेट",
    resetDone: "डेमो रीसेट हुआ",
  },
  kn: {
    title: "ಡೆಮೊ ನಿಯಂತ್ರಣ",
    sub: "ಕಥೆಯನ್ನು ನಡೆಸಿ, ರೀಸೆಟ್ ಮಾಡಿ, ಮುಂದಿನ ತೀರ್ಪುಗಾರರಿಗೆ ಮತ್ತೆ ನಡೆಸಿ.",
    clock: "ಡೆಮೊ ಗಡಿಯಾರ",
    real: "ನಿಜವಾದ ಸಮಯ",
    backReal: "ನಿಜವಾದ ಸಮಯಕ್ಕೆ ಮರಳಿದೆ",
    s1t: "ಮಾಲೀಕರು ಕೆಲಸವನ್ನು ಮಾತನಾಡಿ ಹೇಳುತ್ತಾರೆ",
    s1p: "ವೇದಿಕೆಯಲ್ಲಿ ಮೈಕ್ ಕೆಲಸ ಮಾಡದಿದ್ದರೆ ಒಂದೇ ಟ್ಯಾಪ್‌ನಲ್ಲಿ ರಚಿಸಿ.",
    openNew: "ಹೊಸ ಕೆಲಸ ತೆರೆಯಿರಿ",
    create: "ಸ್ಲೈಡ್ 6 ರ ಕೆಲಸ ರಚಿಸಿ",
    created: "ಸ್ಲೈಡ್ 6 ರ ಕೆಲಸ ನೀಡಿ ರಮೇಶ್‌ಗೆ ಕಳುಹಿಸಲಾಗಿದೆ",
    s2t: "ಒಬ್ಬ ತೀರ್ಪುಗಾರ ರಮೇಶ್ ಆಗುತ್ತಾರೆ",
    s2p: "ಕೆಲಸ ತೆರೆದು ಅದರ QR ಅನ್ನು ಪ್ರೊಜೆಕ್ಟರ್‌ನಲ್ಲಿ ತೋರಿಸಿ. ತೀರ್ಪುಗಾರರು ತಮ್ಮ ಫೋನ್‌ನಲ್ಲಿ ದೃಢಪಡಿಸುತ್ತಾರೆ; ಮಾಲೀಕರ ಪರದೆ ಲೈವ್ ಆಗಿ ಹಸಿರಾಗುತ್ತದೆ.",
    due: "ಗಡುವು",
    s3t: "ಏಜೆಂಟ್ ಗಡುವಿನ ಮೊದಲು ಕರೆ ಮಾಡುತ್ತದೆ",
    s3p: "ಗಡಿಯಾರವನ್ನು ಗಡುವಿನ ಒಂದು ದಿನ ಮೊದಲಿಗೆ ಜಿಗಿಸಿ. ಏಜೆಂಟ್ ಕೆಲವೇ ಸೆಕೆಂಡುಗಳಲ್ಲಿ ರಮೇಶ್‌ಗೆ ಕರೆ ಮಾಡುತ್ತದೆ. ರಮೇಶ್ “ಇನ್ನೂ ಎರಡು ದಿನ ಬೇಕು” ಎನ್ನುತ್ತಾರೆ.",
    jump: "ಗಡುವಿಗೆ 1 ದಿನ ಮೊದಲಿಗೆ ಜಿಗಿಯಿರಿ",
    ring: "ಈಗ ಕರೆ ಮಾಡಿ (ಜಿಗಿತವಿಲ್ಲದೆ)",
    ringing: "ಈಗ ರಮೇಶ್‌ಗೆ ಕರೆ ಹೋಗುತ್ತಿದೆ",
    s4t: "ತಕ್ಕಡಿಯ ಫೋಟೋದಿಂದ ವಾಪಸಿ",
    s4p: "ಆಭರಣ 52.310 g, ಉಳಿದ ಚಿನ್ನ 2.940 g, ಧೂಳು 0.538 g → 1.620 g ವಿವರಣೆಯಿಲ್ಲ, ₹19,947. ಇಬ್ಬರೂ ಒಪ್ಪಿ; ಪಾವತಿ ದಾಖಲಿಸಿ.",
    logReturn: "ವಾಪಸಿ ದಾಖಲಿಸಿ",
    s5t: "ಯಾರೂ ದಾಖಲೆಯನ್ನು ಸದ್ದಿಲ್ಲದೆ ಬದಲಿಸಲು ಸಾಧ್ಯವಿಲ್ಲ",
    s5p: "ಮೊದಲು ಆ್ಯಪ್ ಸ್ವತಃ ವಾಪಸಿಯನ್ನು ಬದಲಿಸಲು ಯತ್ನಿಸಿ ನಿರಾಕರಿಸಲ್ಪಡುತ್ತದೆ. ನಂತರ ಡೇಟಾಬೇಸ್ ಅಡ್ಮಿನ್ ಲಾಕ್ ತಪ್ಪಿಸಿ ಒಂದು ತೂಕವನ್ನು ಬದಲಿಸುತ್ತಾರೆ. “ಪರಿಶೀಲಿಸಿ” ಒತ್ತಿ.",
    appEdit: "ಆ್ಯಪ್‌ನಿಂದ ಬದಲಿಸಲು ಯತ್ನಿಸಿ",
    insider: "ಒಳಗಿನವರ ಬದಲಾವಣೆ",
    verify: "ಪರಿಶೀಲನೆಗೆ ಹೋಗಿ",
    phone: "ರಮೇಶ್‌ರ ಫೋನ್",
    phoneHint: "ತಂಡದ ಫೋನ್‌ನಲ್ಲಿ ತೆರೆಯಿರಿ: WhatsApp ಮತ್ತು ಏಜೆಂಟ್‌ನ ಕರೆಗಳು ಇಲ್ಲಿಗೆ ಬರುತ್ತವೆ.",
    between: "ಎರಡು ರನ್‌ಗಳ ನಡುವೆ",
    rounds: "ಏಜೆಂಟ್‌ನ ಸುತ್ತುಗಳನ್ನು ಈಗ ನಡೆಸಿ",
    reset: "ಡೆಮೊ ಡೇಟಾ ರೀಸೆಟ್ ಮಾಡಿ",
    resetQ: "ಡೆಮೊ ಡೇಟಾ ರೀಸೆಟ್ ಮಾಡಬೇಕೆ?",
    resetD: "ಎಲ್ಲವನ್ನೂ (ದಾಖಲೆ ಸೇರಿ) ಅಳಿಸಿ ನಕಲಿ ಅಂಗಡಿಯನ್ನು ಮತ್ತೆ ಲೋಡ್ ಮಾಡುತ್ತದೆ. ಡೆಮೊ ಮೋಡ್‌ನಲ್ಲಿ ಮಾತ್ರ.",
    resetP: "ಗಡಿಯಾರ ನಿಜವಾದ ಸಮಯಕ್ಕೆ ಮರಳುತ್ತದೆ. ಫೋನ್ ಲಿಂಕ್‌ಗಳು ಬದಲಾಗುವುದಿಲ್ಲ.",
    resetBtn: "ರೀಸೆಟ್",
    resetDone: "ಡೆಮೊ ರೀಸೆಟ್ ಆಯಿತು",
  },
  te: {
    title: "డెమో నియంత్రణలు",
    sub: "కథను నడపండి, రీసెట్ చేయండి, తదుపరి జడ్జి కోసం మళ్లీ నడపండి.",
    clock: "డెమో గడియారం",
    real: "నిజమైన సమయం",
    backReal: "నిజమైన సమయానికి తిరిగి వచ్చింది",
    s1t: "యజమాని పనిని మాట్లాడి చెప్తారు",
    s1p: "స్టేజ్‌పై మైక్ పనిచేయకపోతే ఒక్క ట్యాప్‌తో సృష్టించండి.",
    openNew: "కొత్త పని తెరవండి",
    create: "స్లైడ్ 6 పనిని సృష్టించండి",
    created: "స్లైడ్ 6 పని జారీ చేసి రమేష్‌కు పంపబడింది",
    s2t: "ఒక జడ్జి రమేష్ పాత్ర పోషిస్తారు",
    s2p: "పనిని తెరిచి దాని QR ను ప్రొజెక్టర్‌పై చూపించండి. జడ్జి తన ఫోన్‌లో ధృవీకరిస్తారు; యజమాని స్క్రీన్ లైవ్‌గా ఆకుపచ్చగా మారుతుంది.",
    due: "గడువు",
    s3t: "ఏజెంట్ గడువుకు ముందు ఫోన్ చేస్తుంది",
    s3p: "గడియారాన్ని గడువుకు ఒక రోజు ముందుకు జరపండి. ఏజెంట్ కొన్ని సెకన్లలో రమేష్ ఫోన్‌కు కాల్ చేస్తుంది. రమేష్ “ఇంకా రెండు రోజులు పడుతుంది” అంటారు.",
    jump: "గడువుకు 1 రోజు ముందుకు వెళ్లండి",
    ring: "ఇప్పుడే కాల్ చేయండి (జంప్ లేకుండా)",
    ringing: "ఇప్పుడు రమేష్‌కు కాల్ వెళ్తోంది",
    s4t: "తూకం ఫోటో నుండి తిరిగి ఇవ్వడం",
    s4p: "నగ 52.310 g, మిగిలిన బంగారం 2.940 g, ధూళి 0.538 g → 1.620 g వివరణ లేదు, ₹19,947. ఇద్దరూ అంగీకరించండి; చెల్లింపు నమోదు చేయండి.",
    logReturn: "తిరిగి ఇవ్వడం నమోదు చేయండి",
    s5t: "ఎవరూ రికార్డును చప్పుడు లేకుండా మార్చలేరు",
    s5p: "ముందుగా యాప్ స్వయంగా తిరిగి ఇవ్వడాన్ని మార్చడానికి ప్రయత్నించి తిరస్కరించబడుతుంది. తర్వాత డేటాబేస్ అడ్మిన్ లాక్‌ను దాటి ఒక బరువును మారుస్తారు. “తనిఖీ” నొక్కండి.",
    appEdit: "యాప్ నుండి మార్చడానికి ప్రయత్నించండి",
    insider: "లోపలి వ్యక్తి మార్పు",
    verify: "తనిఖీకి వెళ్లండి",
    phone: "రమేష్ ఫోన్",
    phoneHint: "టీమ్ ఫోన్‌లో తెరవండి: WhatsApp, ఏజెంట్ కాల్స్ ఇక్కడికి వస్తాయి.",
    between: "రెండు రన్‌ల మధ్య",
    rounds: "ఏజెంట్ రౌండ్లను ఇప్పుడు నడపండి",
    reset: "డెమో డేటాను రీసెట్ చేయండి",
    resetQ: "డెమో డేటాను రీసెట్ చేయాలా?",
    resetD: "అన్నింటినీ (రికార్డుతో సహా) తుడిచి నకిలీ దుకాణాన్ని మళ్లీ లోడ్ చేస్తుంది. డెమో మోడ్‌లో మాత్రమే.",
    resetP: "గడియారం నిజమైన సమయానికి తిరిగి వస్తుంది. ఫోన్ లింక్‌లు అలాగే ఉంటాయి.",
    resetBtn: "రీసెట్",
    resetDone: "డెమో రీసెట్ అయింది",
  },
};

/** The 3-minute run, step by step, plus reset. Hidden from the main navigation on phones. */
export function DemoScreen() {
  const { lang, t } = useT();
  const w = W[lang];
  const { data, mutate } = useSWR<DemoState>("/api/demo/state", fetcher, { refreshInterval: 5000 });
  const { mutate: m } = useSWRConfig();
  const [busy, setBusy] = useState<string | null>(null);
  const [refusal, setRefusal] = useState<string | null>(null);
  const [confirmReset, setConfirmReset] = useState(false);

  async function run(key: string, path: string, body: object, done: (r: Record<string, unknown>) => string | void) {
    setBusy(key);
    try {
      const r = await api<Record<string, unknown>>(path, { body });
      const msg = done(r);
      if (msg) toast(msg);
      mutate();
      m(() => true);
    } catch (e) {
      toast(errorText(e), "bad");
    } finally {
      setBusy(null);
    }
  }

  const job = data?.demo_job;
  const phoneUrl = data?.ramesh_phone_url ?? "";
  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <DemoRibbon label={t("common.simulated")} />
          <h1 className="mt-2 font-display text-[2rem] font-semibold tracking-tight">{w.title}</h1>
          <p className="text-muted">{w.sub}</p>
        </div>
        <Card className="flex items-center gap-3 px-4 py-3">
          <Clock className="size-5 text-gold" aria-hidden />
          <div>
            <p className="text-xs font-semibold text-muted">{w.clock}</p>
            <p className="num font-semibold">{data ? new Date(data.now).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "short" }) : "—"}</p>
          </div>
          {data && data.offset_s !== 0 && (
            <Button size="sm" variant="ghost" loading={busy === "clock"} onClick={() => run("clock", "/api/demo/clock/reset", {}, () => w.backReal)}>
              {w.real}
            </Button>
          )}
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-[1fr_300px]">
        <div className="space-y-3">
          <Step n={1} title={w.s1t} icon={Sparkles}>
            <p>“Ramesh ko 62.4 gram 22 carat diya, 8% wastage, 5 tareekh tak.” {w.s1p}</p>
            <div className="flex flex-wrap gap-2">
              <ButtonLink href="/jobs/new" size="sm">{w.openNew}</ButtonLink>
              <Button size="sm" variant="secondary" loading={busy === "create"}
                onClick={() => run("create", "/api/demo/create-job", {}, () => w.created)}>
                {w.create}
              </Button>
            </div>
          </Step>
          <Step n={2} title={w.s2t} icon={Smartphone}>
            <p>{w.s2p}</p>
            {job && <ButtonLink href={`/jobs/${job.id}`} size="sm" variant="secondary">Job #{job.job_no} · {job.status} · {w.due} {fmtDate(job.due_date, lang)}</ButtonLink>}
          </Step>
          <Step n={3} title={w.s3t} icon={PhoneCall}>
            <p>{w.s3p}</p>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" icon={<FastForward className="size-4" />} loading={busy === "jump"} disabled={!job}
                onClick={() => run("jump", "/api/demo/jump", { job_id: job?.id, days_before_due: 1 }, (r) => `Clock is now ${String(r.local).replace("T", " ")}. Calling Ramesh.`)}>
                {w.jump}
              </Button>
              <Button size="sm" variant="secondary" loading={busy === "ring"} disabled={!job}
                onClick={() => run("ring", "/api/demo/ring", {}, () => w.ringing)}>
                {w.ring}
              </Button>
            </div>
          </Step>
          <Step n={4} title={w.s4t} icon={Sparkles}>
            <p>{w.s4p}</p>
            {job && <ButtonLink href={`/jobs/${job.id}/return`} size="sm" variant="secondary">{w.logReturn}</ButtonLink>}
          </Step>
          <Step n={5} title={w.s5t} icon={ShieldAlert}>
            <p>{w.s5p}</p>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="secondary" icon={<Lock className="size-4" />} loading={busy === "app"} disabled={!data?.tamper_target}
                onClick={() => run("app", "/api/demo/tamper/app-edit", {}, (r) => { setRefusal(String(r.refused)); })}>
                {w.appEdit}
              </Button>
              <Button size="sm" variant="danger" icon={<UserCog className="size-4" />} loading={busy === "insider"} disabled={!data?.tamper_target}
                onClick={() => run("insider", "/api/demo/tamper/insider-edit", { piece_g: "54.310" }, (r) => `Entry ${r.seq} quietly changed: piece 52.310 g → 54.310 g`)}>
                {w.insider}
              </Button>
              <ButtonLink href="/ledger" size="sm">{w.verify}</ButtonLink>
            </div>
            {refusal && <p className="rounded-lg bg-ink px-3 py-2 font-mono text-xs text-[#ffb4a8]">✗ {refusal}</p>}
          </Step>
        </div>

        <aside className="space-y-4">
          <Card data-tour="helpline" className="space-y-3 p-4 text-center">
            <p className="font-semibold">{w.phone}</p>
            <p className="text-sm text-muted">{w.phoneHint}</p>
            {phoneUrl && <div className="flex justify-center"><QR value={phoneUrl} size={180} label="Ramesh’s demo phone" /></div>}
            <div className="flex flex-wrap justify-center gap-2">
              {phoneUrl && <CopyButton text={phoneUrl} label={t("common.copy")} done={t("common.copied")} />}
              {phoneUrl && <Link href={phoneUrl.replace(/^https?:\/\/[^/]+/, "")} target="_blank" className="inline-flex h-9 items-center rounded-lg px-3 text-sm font-semibold text-bahi hover:bg-bahi-soft">{t("common.open")} ↗</Link>}
            </div>
          </Card>
          <Card className="space-y-3 p-4">
            <p className="font-semibold">{w.between}</p>
            <Button full variant="secondary" loading={busy === "tick"} onClick={() => run("tick", "/api/demo/tick", {}, (r) => `Agent rounds: ${JSON.stringify((r.calls as unknown[]).length)} call checks, ${r.reminders} reminders, ${r.nudges} nudges`)}>
              {w.rounds}
            </Button>
            <Button full variant="danger" icon={<RotateCcw className="size-4" />} onClick={() => setConfirmReset(true)}>{w.reset}</Button>
          </Card>
        </aside>
      </div>

      <Sheet open={confirmReset} onClose={() => setConfirmReset(false)} title={w.resetQ}
        description={w.resetD}
        footer={<div className="flex gap-2"><Button full variant="secondary" onClick={() => setConfirmReset(false)}>{t("common.cancel")}</Button>
          <Button full variant="danger" loading={busy === "reset"} onClick={() => run("reset", "/api/demo/reset", {}, () => { setConfirmReset(false); setRefusal(null); return w.resetDone; })}>{w.resetBtn}</Button></div>}>
        <p className="text-sm text-ink-soft">{w.resetP}</p>
      </Sheet>
    </div>
  );
}

function Step({ n, title, icon: Icon, children }: { n: number; title: string; icon: typeof Clock; children: React.ReactNode }) {
  return (
    <Card className="flex gap-4 p-4">
      <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-bahi font-display font-semibold text-white">{n}</span>
      <div className="min-w-0 flex-1 space-y-2.5 text-sm text-ink-soft">
        <p className="flex items-center gap-2 text-base font-semibold text-ink"><Icon className="size-4 text-gold" aria-hidden /> {title}</p>
        {children}
      </div>
    </Card>
  );
}
