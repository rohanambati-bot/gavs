"use client";

import { useT } from "@/lib/i18n";
import { useReadiness } from "@/lib/server-readiness";

const COPY = {
  en: "Waking up the server, about a minute…",
  hi: "सर्वर शुरू हो रहा है, करीब एक मिनट…",
  kn: "ಸರ್ವರ್ ಎಚ್ಚರಗೊಳ್ಳುತ್ತಿದೆ, ಸುಮಾರು ಒಂದು ನಿಮಿಷ…",
  te: "సర్వర్ ప్రారంభమవుతోంది, సుమారు ఒక నిమిషం…",
};

export function ServerWaking({ floating = false }: { floating?: boolean }) {
  const status = useReadiness();
  const { lang } = useT();
  const message = COPY[lang] ?? COPY.en;
  if (status !== "waking") return null;
  return <div role="status" data-testid="server-waking" className={floating
    ? "fixed inset-x-3 bottom-20 z-[74] mx-auto max-w-sm rounded-2xl border border-gold/35 bg-card p-4 text-bahi shadow-lift"
    : "mt-3 max-w-md rounded-xl border border-gold/35 bg-gold-soft/40 p-3 text-bahi"}>
    <p className="text-sm font-semibold">{message}</p>
    <progress aria-label={message} className="mt-2 block h-2 w-full accent-bahi" />
  </div>;
}
