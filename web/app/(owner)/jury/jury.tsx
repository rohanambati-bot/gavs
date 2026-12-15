"use client";

import { CheckCircle2, MessageCircle, Phone, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";
import useSWR, { useSWRConfig } from "swr";
import { JuryStory, type JuryPractice } from "@/components/owner/jury-story";
import { DateChangeCard } from "@/components/owner/date-change";
import { LossCard } from "@/components/parchi/loss-card";
import { Button, ButtonLink } from "@/components/ui/button";
import { DemoRibbon } from "@/components/ui/primitives";
import { api, errorText, fetcher } from "@/lib/api";
import { useMe } from "@/lib/hooks";
import { useT } from "@/lib/i18n";
import type { JobDetail } from "@/lib/types";

type Practice = JuryPractice;
const KEY = "hgh-jury-session";
const local = (url: string) => url.replace(/^https?:\/\/[^/]+/, "");

/** Every action uses the real command paths, but in a newly isolated synthetic shop. */
export function JuryScreen() {
  const { t, lang } = useT();
  const { data: me } = useMe();
  const { mutate: revalidate } = useSWRConfig();
  const [practice, setPractice] = useState<Practice | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [verified, setVerified] = useState(false);
  useEffect(() => {
    try {
      const raw = sessionStorage.getItem(KEY);
      if (raw) {
        const value = JSON.parse(raw);
        if ([value.shop_id, value.job_id, value.phone_url, value.parchi_url, value.pin_hint].every((v) => typeof v === "string")) {
          // eslint-disable-next-line react-hooks/set-state-in-effect
          setPractice(value);
        }
      }
    } catch { /* A blocked/cleared browser store simply starts a new practice. */ }
  }, []);
  const sameShop = Boolean(practice && me?.shop_id === practice.shop_id);
  const { data: job, mutate } = useSWR<JobDetail>(sameShop ? `/api/jobs/${practice!.job_id}` : null, fetcher, { refreshInterval: 2500 });

  async function perform(key: string, path: string, body: object) {
    setBusy(key); setProblem(null); setVerified(false);
    try {
      const result = await api<Record<string, unknown>>(path, { body });
      await mutate();
      return result;
    } catch (e) { setProblem(errorText(e)); }
    finally { setBusy(null); }
  }
  async function start() {
    setBusy("start"); setProblem(null); setVerified(false);
    try {
      const created = await api<Practice>("/api/demo/jury/start", { body: {} });
      try { sessionStorage.setItem(KEY, JSON.stringify(created)); } catch { /* still usable this visit */ }
      await revalidate((key) => key !== "/api/health", undefined, { revalidate: false });
      setPractice(created);
      await revalidate("/api/auth/me");
    } catch (e) { setProblem(errorText(e)); }
    finally { setBusy(null); }
  }
  if (!me) return null;
  if (!me.demo) return <p>{t("jury.safe")}</p>;
  const state = job?.state;
  const pending = state?.due_proposals.findLast((p) => p.status === "pending");
  const dateAgreed = Boolean(state?.due_proposals.some((p) => p.status === "approved"));
  const closed = state?.closed_seq != null;
  const confirmed = state?.confirmed_seq != null;
  const proposal = state?.settlement;
  const agreed = job?.status === "settled" || job?.status === "paid";
  const code = job?.timeline.findLast((event) => event.actor === "karigar")?.receipt_code ?? job?.timeline[0]?.receipt_code;

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <header className="border-b border-gold/40 pb-5">
        <DemoRibbon label={t("jury.label")} />
        <h1 className="mt-3 max-w-3xl font-display text-3xl font-semibold leading-tight">{t("jury.title")}</h1>
        <p className="mt-2 text-ink-soft">{t("jury.sub")}</p>
        <p className="mt-3 text-sm font-semibold text-bahi">{t("jury.status")}</p>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Button variant={sameShop ? "ghost" : "primary"} loading={busy === "start"} disabled={busy !== null} onClick={start}>{t("jury.start")}</Button>
          {sameShop && <ButtonLink variant="secondary" href={`/jobs/${practice!.job_id}`}>{t("jury.open_owner")}</ButtonLink>}
        </div>
        <p className="mt-2 text-xs text-muted">{t("jury.safe")}</p>
        {practice && !sameShop && <p className="mt-2 text-sm text-warn">{t("jury.expired")}</p>}
      </header>
      {problem && <p role="alert" className="rounded-xl bg-bad-soft p-3 text-sm text-bad">{problem}</p>}
      {sameShop && practice && job && <>
        <JuryStory key={practice.job_id} practice={practice} job={job} me={me} verified={verified} restart={start} actions={{
          confirm: <JuryStep anchor="confirm" title={t("jury.confirm_title")} done={confirmed}>
            <p>{t("jury.confirm_text")}</p>
          </JuryStep>,
          date: <JuryStep anchor="date" title={t("jury.date_title")} done={dateAgreed}>
            <p>{t("jury.date_text")}</p>
            <Button size="sm" variant="secondary" disabled={busy !== null || !confirmed || closed}
              loading={busy === "call"} onClick={() => perform("call", `/api/jobs/${job.id}/calls`, { purpose: "manual" })}>{t("jury.ring")}</Button>
            {pending && <DateChangeCard jobId={job.id} jobNo={job.job_no} karigar={job.karigar.name} proposal={pending} />}
          </JuryStep>,
          return: <JuryStep anchor="return" title={t("jury.return_title")} done={closed}>
            <p>{t("jury.return_text")}</p>
            {!closed && <Button size="sm" variant="secondary" disabled={busy !== null || !confirmed || !dateAgreed || Boolean(pending)} loading={busy === "return"}
              onClick={() => perform("return", `/api/jobs/${job.id}/returns`, { piece_g: "52.310", scrap_g: "2.940", dust_g: "0.538", final: true })}>{t("jury.reference_return")}</Button>}
            {job.state.loss && <LossCard loss={job.state.loss} lang={lang} showNote={false} />}
          </JuryStep>,
          settle: <JuryStep anchor="settle" title={t("jury.settle_title")} done={Boolean(proposal?.dispute || state?.settlement_history?.some((p) => p.dispute))}>
            <p>{t("jury.settle_text")}</p>
            {!proposal && <Button size="sm" disabled={!state?.loss || busy !== null} loading={busy === "proposal"}
              onClick={() => perform("proposal", `/api/jobs/${job.id}/settlement`, { option: "adjust_pay" })}>{t("jury.propose")}</Button>}
            {proposal?.dispute && <p role="status" className="rounded-xl bg-bad-soft p-3 font-semibold text-bad">{t("jury.blocked")}<span className="mt-1 block font-normal">“{proposal.dispute.text}”</span></p>}
          </JuryStep>,
          revise: <JuryStep anchor="revise" title={t("jury.revise_title")} done={agreed}>
            <p>{t("jury.revise_text")}</p>
            {proposal?.dispute && <Button size="sm" disabled={busy !== null} loading={busy === "revise"}
              onClick={() => perform("revise", `/api/jobs/${job.id}/settlement`, { option: "absorb" })}>{t("jury.revise")}</Button>}
            {agreed && <p role="status" className="font-semibold text-ok">{t("jury.done")}</p>}
          </JuryStep>,
          verify: <JuryStep anchor="verify" title={t("jury.verify_title")} done={verified}>
            <p>{t("jury.verify_text")}</p>
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant="secondary" disabled={busy !== null || !agreed} loading={busy === "verify"} icon={<ShieldCheck className="size-4" />}
                onClick={async () => {
                  setBusy("verify"); setProblem(null);
                  try {
                    const result = await api<{ ok: boolean }>("/api/ledger/verify");
                    setVerified(result.ok);
                    if (!result.ok) setProblem(t("ledger.broken"));
                  } catch (e) { setProblem(errorText(e)); } finally { setBusy(null); }
                }}>{t("jury.verify")}</Button>
              {code && <ButtonLink size="sm" variant="secondary" href={`/check?code=${encodeURIComponent(code)}`} target="_blank">{t("jury.ledger")} · {code} ↗</ButtonLink>}
            </div>
            {verified && <p role="status" className="font-semibold text-ok">{t("jury.verified")}</p>}
          </JuryStep>,
        }} />
        <div className="sticky top-14 z-20 flex flex-wrap gap-2 rounded-xl border border-line bg-paper/95 p-3 backdrop-blur md:top-2">
          <ButtonLink href={local(practice.phone_url)} target="_blank" variant="secondary" size="sm" icon={<Phone className="size-4" />}>{t("jury.open_phone")} ↗</ButtonLink>
          <ButtonLink href={local(practice.parchi_url)} target="_blank" variant="secondary" size="sm" icon={<MessageCircle className="size-4" />}>{t("jury.open_worker")} ↗</ButtonLink>
          <span className="self-center text-xs text-muted">{t("jury.pin", { pin: practice.pin_hint })}</span>
        </div>

      </>}
    </div>
  );
}

function JuryStep({ anchor, title, done, children }: { anchor: string; title: string; done: boolean; children: React.ReactNode }) {
  const { t } = useT();
  return <li data-jury-anchor={anchor} className="scroll-mt-24 space-y-3 rounded-xl py-5 first:pt-0"><h2 className="flex items-center gap-2 font-display text-xl font-semibold">{done && <CheckCircle2 className="size-5 shrink-0 text-ok" aria-hidden />}{title}</h2><div className="space-y-3 text-sm leading-relaxed text-ink-soft">{children}</div><a href="#jury-guided-story" className="inline-block pt-2 text-xs font-semibold text-bahi underline underline-offset-2">{t("jury.return")}</a></li>;
}
