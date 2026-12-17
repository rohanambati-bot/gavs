"use client";

import { Store, UserRound } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useKarigars, useMe } from "@/lib/hooks";
import { useT } from "@/lib/i18n";

const COPY = {
  en: { owner: "Owner view", karigar: "Karigar view", pick: "Which karigar", same: "Same live record, both sides" },
  hi: { owner: "मालिक का पेज", karigar: "कारीगर का पेज", pick: "कौन सा कारीगर", same: "एक ही रिकॉर्ड, दोनों तरफ़" },
  kn: { owner: "ಮಾಲೀಕರ ನೋಟ", karigar: "ಕಾರಿಗರ ನೋಟ", pick: "ಯಾವ ಕಾರಿಗರ್", same: "ಒಂದೇ ದಾಖಲೆ, ಎರಡೂ ಕಡೆ" },
  te: { owner: "యజమాని వైపు", karigar: "కారిగర్ వైపు", pick: "ఏ కారిగర్", same: "ఒకే రికార్డు, రెండు వైపులా" },
} as const;

/** Demo only: flip between the owner's dashboard and a karigar's own home. The karigar side still loads only that
 *  karigar's portal data (his permissions); the owner session is used here just to list the portal links. */
export function RoleSwitch({ current, karigarId }: { current: "owner" | "karigar"; karigarId?: string }) {
  const { lang } = useT();
  const c = COPY[lang];
  const router = useRouter();
  const me = useMe();
  const demo = !!me.data?.demo;
  const { data: list } = useKarigars(demo);
  if (!demo) return null;
  const workers = (list ?? []).filter((k) => k.portal_url && !k.erased);
  const ramesh = workers.find((k) => k.name?.startsWith("Ramesh")) ?? workers[0];
  const open = (id: string | undefined) => {
    const url = workers.find((k) => k.id === id)?.portal_url;
    if (url) router.push(new URL(url, window.location.origin).pathname);
  };
  const tab = "inline-flex min-h-10 items-center gap-1.5 rounded-full px-3 text-sm font-semibold transition";
  return (
    <div data-testid="role-switch" className="no-print flex flex-wrap items-center gap-2 border-b border-line bg-gold-soft/40 px-4 py-2">
      <div role="group" aria-label={c.same} className="inline-flex rounded-full border border-line bg-card p-0.5">
        {current === "owner" ? (
          <span aria-current="page" className={`${tab} bg-bahi text-white`}><Store className="size-4" aria-hidden />{c.owner}</span>
        ) : (
          <Link href="/" className={`${tab} text-ink hover:bg-paper`}><Store className="size-4" aria-hidden />{c.owner}</Link>
        )}
        {current === "karigar" ? (
          <span aria-current="page" className={`${tab} bg-bahi text-white`}><UserRound className="size-4" aria-hidden />{c.karigar}</span>
        ) : (
          <button type="button" disabled={!ramesh} onClick={() => open(ramesh?.id)} className={`${tab} text-ink hover:bg-paper disabled:opacity-50`}>
            <UserRound className="size-4" aria-hidden />{c.karigar}
          </button>
        )}
      </div>
      {workers.length > 1 && (
        <label className="inline-flex min-w-0 items-center gap-1.5 text-sm">
          <span className="sr-only">{c.pick}</span>
          <select aria-label={c.pick} value={current === "karigar" ? karigarId ?? "" : ""} onChange={(e) => open(e.target.value)}
            className="min-h-10 max-w-[11rem] truncate rounded-full border border-line bg-card px-3 text-sm">
            {(current === "owner" || !karigarId) && <option value="" disabled>{c.pick}</option>}
            {workers.map((k) => <option key={k.id} value={k.id}>{(k.name ?? "").split(" · ")[0]}</option>)}
          </select>
        </label>
      )}
    </div>
  );
}
