"use client";

import { CheckCircle2, FlaskConical, Lock } from "lucide-react";
import { useParams } from "next/navigation";
import { useState } from "react";
import useSWR from "swr";
import { PublicHeader } from "@/components/karigar/public-header";
import { Button } from "@/components/ui/button";
import { Field, GramsInput, Input, Textarea } from "@/components/ui/field";
import { Card, DemoRibbon, Skeleton, Weight } from "@/components/ui/primitives";
import { api, errorText, fetcher } from "@/lib/api";
import { formatMg } from "@/lib/format";
import { useT } from "@/lib/i18n";

type View = {
  job_no: number; shop: string; shop_local: string | null; dust_mg: number; karat: number; fineness: number;
  returned_at: string | null; applied: boolean; demo: boolean;
  report: { fine_mg: number | null; note: string | null; upload_id: string | null; reported_at: string | null; applied_at: string | null };
};

/** The refiner's own words, in four languages; machine-made, listed in REVIEW_TRANSLATIONS.md for a native check. */
const W = {
  en: { title: "Refiner's report", sub: "For the refiner. No login needed.", intro: "{shop} sent dust from job #{no} for refining.",
    dust: "Dust received", purity: "Purity of the gold", fine: "Fine gold recovered", fineHint: "Up to {max}. Enter it as the assay slip shows.",
    note: "Note", notePh: "Assay 76%, lot 12", photo: "Assay slip photo", send: "Send the report",
    sent: "Report sent. The shop will apply it to the loss check.", applied: "The shop has applied this report. It can no longer be changed.",
    update: "Update the report", reported: "Reported: {fine} fine gold", demo: "Demo · simulated data", optional: "optional" },
  hi: { title: "रिफ़ाइनर की रिपोर्ट", sub: "रिफ़ाइनर के लिए। लॉगिन की ज़रूरत नहीं।", intro: "{shop} ने काम #{no} की धूल रिफ़ाइन करने भेजी है।",
    dust: "मिली धूल", purity: "सोने की शुद्धता", fine: "निकला शुद्ध सोना", fineHint: "{max} तक। जाँच की पर्ची में जैसा लिखा है वैसा लिखें।",
    note: "टिप्पणी", notePh: "जाँच 76%, लॉट 12", photo: "जाँच की पर्ची की फ़ोटो", send: "रिपोर्ट भेजें",
    sent: "रिपोर्ट भेजी गई। दुकान इसे कमी की जाँच में लागू करेगी।", applied: "दुकान ने यह रिपोर्ट लागू कर दी है। अब बदली नहीं जा सकती।",
    update: "रिपोर्ट बदलें", reported: "भेजा: {fine} शुद्ध सोना", demo: "डेमो · नकली डेटा", optional: "ज़रूरी नहीं" },
  kn: { title: "ರಿಫೈನರ್ ವರದಿ", sub: "ರಿಫೈನರ್‌ಗಾಗಿ. ಲಾಗಿನ್ ಬೇಕಿಲ್ಲ.", intro: "{shop} ಕೆಲಸ #{no} ರ ಧೂಳನ್ನು ಶುದ್ಧೀಕರಣಕ್ಕೆ ಕಳುಹಿಸಿದೆ.",
    dust: "ಬಂದ ಧೂಳು", purity: "ಚಿನ್ನದ ಶುದ್ಧತೆ", fine: "ಸಿಕ್ಕ ಶುದ್ಧ ಚಿನ್ನ", fineHint: "{max} ವರೆಗೆ. ಪರೀಕ್ಷಾ ಚೀಟಿಯಲ್ಲಿ ಇರುವಂತೆ ಬರೆಯಿರಿ.",
    note: "ಟಿಪ್ಪಣಿ", notePh: "ಪರೀಕ್ಷೆ 76%, ಲಾಟ್ 12", photo: "ಪರೀಕ್ಷಾ ಚೀಟಿಯ ಫೋಟೋ", send: "ವರದಿ ಕಳುಹಿಸಿ",
    sent: "ವರದಿ ಕಳುಹಿಸಲಾಗಿದೆ. ಅಂಗಡಿ ಇದನ್ನು ನಷ್ಟ ಪರಿಶೀಲನೆಗೆ ಅನ್ವಯಿಸುತ್ತದೆ.", applied: "ಅಂಗಡಿ ಈ ವರದಿಯನ್ನು ಅನ್ವಯಿಸಿದೆ. ಈಗ ಬದಲಿಸಲಾಗದು.",
    update: "ವರದಿ ಬದಲಿಸಿ", reported: "ಕಳುಹಿಸಿದ್ದು: {fine} ಶುದ್ಧ ಚಿನ್ನ", demo: "ಡೆಮೊ · ನಕಲಿ ಡೇಟಾ", optional: "ಐಚ್ಛಿಕ" },
  te: { title: "రిఫైనర్ నివేదిక", sub: "రిఫైనర్ కోసం. లాగిన్ అవసరం లేదు.", intro: "{shop} పని #{no} దుమ్మును శుద్ధి కోసం పంపింది.",
    dust: "అందిన దుమ్ము", purity: "బంగారం స్వచ్ఛత", fine: "వచ్చిన శుద్ధ బంగారం", fineHint: "{max} వరకు. పరీక్ష చీటీలో ఉన్నట్లు రాయండి.",
    note: "గమనిక", notePh: "పరీక్ష 76%, లాట్ 12", photo: "పరీక్ష చీటీ ఫోటో", send: "నివేదిక పంపండి",
    sent: "నివేదిక పంపాం. దుకాణం దీన్ని నష్టం తనిఖీకి వర్తింపజేస్తుంది.", applied: "దుకాణం ఈ నివేదికను వర్తింపజేసింది. ఇక మార్చలేరు.",
    update: "నివేదిక మార్చండి", reported: "పంపినది: {fine} శుద్ధ బంగారం", demo: "డెమో · నకిలీ డేటా", optional: "ఐచ్ఛికం" },
};

export function RefinerScreen() {
  const { token } = useParams<{ token: string }>();
  const { lang } = useT();
  const w = W[lang];
  const { data, error, mutate } = useSWR<View>(`/api/f/${token}`, fetcher);
  const [fine, setFine] = useState("");
  const [note, setNote] = useState("");
  const [photo, setPhoto] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);

  async function send(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setProblem(null);
    const form = new FormData();
    form.set("fine_g", fine);
    form.set("note", note);
    if (photo) form.set("photo", photo);
    try {
      await api(`/api/f/${token}`, { form });
      setEditing(false);
      await mutate();
    } catch (err) {
      setProblem(errorText(err));
    } finally {
      setBusy(false);
    }
  }

  const shop = data ? (lang === "hi" && data.shop_local ? data.shop_local : data.shop) : "";
  const reported = data?.report.fine_mg != null;
  return (
    <div className="min-h-dvh pb-16" lang={lang}>
      <PublicHeader title={w.title} sub="Har Gram Hisab" />
      <main className="mx-auto max-w-xl space-y-5 px-4 pt-6">
        {error ? <Card className="p-8 text-center text-muted">{errorText(error)}</Card> : !data ? <Skeleton className="h-80" /> : (
          <>
            {data.demo && <DemoRibbon label={w.demo} />}
            <div className="flex items-start gap-3">
              <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-gold-soft text-gold"><FlaskConical className="size-6" aria-hidden /></span>
              <div>
                <h1 className="font-display text-3xl font-semibold">{w.title}</h1>
                <p className="mt-1 text-muted">{w.intro.replace("{shop}", shop).replace("{no}", String(data.job_no))}</p>
                <p className="text-xs text-muted">{w.sub}</p>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <Card className="p-4"><p className="text-sm text-muted">{w.dust}</p><Weight mg={data.dust_mg} size="lg" /></Card>
              <Card className="p-4"><p className="text-sm text-muted">{w.purity}</p><p className="num font-display text-2xl font-semibold">{data.karat}K · {data.fineness}</p></Card>
            </div>

            {reported && !editing && (
              <Card className={`space-y-2 p-5 ${data.applied ? "border-ok/30 bg-ok-soft/40" : ""}`}>
                <p className="flex items-center gap-2 font-semibold">
                  {data.applied ? <Lock className="size-4 text-ok" aria-hidden /> : <CheckCircle2 className="size-4 text-ok" aria-hidden />}
                  {w.reported.replace("{fine}", formatMg(data.report.fine_mg))}
                </p>
                {data.report.note && <p className="text-sm text-muted">“{data.report.note}”</p>}
                <p className="text-sm text-ink-soft">{data.applied ? w.applied : w.sent}</p>
                {!data.applied && (
                  <Button size="sm" variant="secondary" onClick={() => { setFine(formatMg(data.report.fine_mg, { unit: false })); setNote(data.report.note ?? ""); setEditing(true); }}>
                    {w.update}
                  </Button>
                )}
              </Card>
            )}

            {(!reported || editing) && !data.applied && (
              <form onSubmit={send}>
                <Card className="space-y-4 p-5">
                  <Field label={w.fine} htmlFor="fine" hint={w.fineHint.replace("{max}", formatMg(data.dust_mg))}>
                    <GramsInput id="fine" value={fine} onChange={setFine} />
                  </Field>
                  <Field label={w.note} htmlFor="note" optional={w.optional}>
                    <Textarea id="note" rows={2} maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} placeholder={w.notePh} />
                  </Field>
                  <Field label={w.photo} htmlFor="photo" optional={w.optional}>
                    <Input id="photo" type="file" accept="image/*" capture="environment" onChange={(e) => setPhoto(e.target.files?.[0] ?? null)} />
                  </Field>
                  {problem && <p role="alert" className="rounded-xl bg-bad-soft px-3 py-2 text-sm text-bad">{problem}</p>}
                  <Button type="submit" full size="lg" loading={busy} disabled={!fine}>{w.send}</Button>
                </Card>
              </form>
            )}
          </>
        )}
      </main>
    </div>
  );
}
