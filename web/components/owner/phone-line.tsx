"use client";

import { Phone } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import useSWR, { useSWRConfig } from "swr";
import { ServerWaking } from "@/components/public/server-waking";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/primitives";
import { ApiError, api, fetcher } from "@/lib/api";
import { ensureReady } from "@/lib/server-readiness";

type Line = {
  number: string | null;
  reason: string | null;
  callback_ready: boolean;
  simulator: string;
};

const PATH = "/api/demo/phone-line";
const REASONS: Record<string, string> = {
  line_off: "Live carrier calls are off. You can still try the browser simulation.",
  low_balance: "The carrier balance is below the safety limit.",
  balance_unavailable: "The carrier balance could not be checked safely.",
  daily_cap: "The live line has reached its daily call limit.",
  number_cap: "This number has reached its daily call limit.",
  number_unverified: "Call the line and verify your call code before requesting a callback.",
  callback_used: "A callback has already been requested for this number.",
  callback_unconfirmed: "The provider did not confirm the callback. To avoid a second call, use the simulator.",
  test_number: "This number is outside the carrier test allowlist.",
  bad_number: "Enter a telephone number with its country code.",
  line_busy: "A call code could not be reserved. Try again or use the browser simulation.",
  rate_limited: "Too many requests. Try after a minute.",
};

export function PhoneLine() {
  const { mutate: resetCache } = useSWRConfig();
  const [open, setOpen] = useState(false);
  const [ready, setReady] = useState(false);
  const [checking, setChecking] = useState(false);
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState<string | null>(null);
  const [callback, setCallback] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [suspendDial, setSuspendDial] = useState(false);
  const { data: line, mutate } = useSWR<Line>(open && ready ? PATH : null, fetcher, {
    shouldRetryOnError: false,
    onError: () => setProblem("The line could not be checked. Try again or use the browser simulation."),
  });

  async function openLine() {
    setOpen(true);
    setReady(false);
    setChecking(true);
    setProblem(null);
    try {
      await ensureReady(true);
      await resetCache(PATH, undefined, { revalidate: false });
      setSuspendDial(false);
      setReady(true);
    } catch {
      setProblem("The server could not be reached. Try again to check the line.");
    } finally {
      setChecking(false);
    }
  }

  async function action(kind: "code" | "callback") {
    setBusy(true);
    setProblem(null);
    try {
      if (kind === "code") {
        const response = await api<{ code: string }>(PATH + "/code", { body: { phone } });
        setCode(response.code);
      } else {
        await api(PATH + "/callback", { body: { phone } });
        setCallback(true);
      }
      void mutate();
    } catch (error) {
      if (error instanceof ApiError && ["daily_cap", "number_cap", "low_balance", "balance_unavailable",
        "callback_unconfirmed", "test_number"].includes(error.code)) setSuspendDial(true);
      setProblem(error instanceof ApiError ? REASONS[error.code] ?? "The phone request could not be completed."
                                          : "The phone request could not be completed.");
      void mutate();
    } finally {
      setBusy(false);
    }
  }

  const fallback = line?.simulator;
  const blocked = line?.reason ? REASONS[line.reason] : null;
  return <Card className="space-y-3 p-4" aria-label="Try the phone line">
    <Button type="button" variant="secondary" icon={<Phone className="size-4" />} onClick={() => {
      if (open) setOpen(false);
      else void openLine();
    }} aria-expanded={open}>Try the phone line</Button>
    {open && <div className="space-y-3">
      {checking && <p role="status" className="text-sm text-muted">Checking the line…</p>}
      <ServerWaking />
      {!checking && ready && !line && !problem && <p role="status" className="text-sm text-muted">Checking carrier availability…</p>}
      {blocked && <p role="status" className="text-sm text-ink-soft">{blocked}</p>}
      {line?.number && ready && !checking && !suspendDial && <div className="space-y-3">
        <p role="status" className="text-sm font-semibold text-ok">Line ready</p>
        <a href={`tel:${line.number}`} className="font-semibold text-bahi underline">{line.number}</a>
        <p className="text-sm text-muted">Use the number you’ll call from. Your call code works once and expires in 30 minutes.</p>
        <label className="block text-sm font-semibold" htmlFor="carrier-caller">Your telephone number</label>
        <input id="carrier-caller" type="tel" autoComplete="tel" maxLength={32}
          value={phone} onChange={(event) => { setPhone(event.target.value); setCode(null); setCallback(false); }}
          className="w-full max-w-xs rounded-xl border border-line-strong bg-paper px-3 py-2" />
        <div className="flex flex-wrap gap-2">
          <Button type="button" disabled={!phone || busy} onClick={() => action("code")}>Get call code</Button>
          {line.callback_ready && <Button type="button" variant="secondary" disabled={!phone || busy}
            onClick={() => action("callback")}>Call me back</Button>}
        </div>
        {code && <p role="status" className="text-sm">Enter <strong className="font-mono text-xl tracking-widest">{code}</strong> and press #. Wait for the separate PIN prompt.</p>}
        {callback && <p role="status" className="text-sm">Callback requested. Follow the keypad PIN instructions when you answer.</p>}
      </div>}
      {problem && <p role="alert" className="text-sm text-bad">{problem}</p>}
      {fallback && <Link href={fallback} className="inline-block text-sm font-semibold text-bahi underline">Open browser phone simulation</Link>}
      {!checking && problem && (!line || suspendDial) && <Button type="button" variant="secondary" onClick={openLine}>Retry</Button>}
    </div>}
  </Card>;
}
