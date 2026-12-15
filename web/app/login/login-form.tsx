"use client";

import { LockKeyhole } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import useSWR, { useSWRConfig } from "swr";
import { BrandMark } from "@/components/brand";
import { JuryEntry } from "@/components/owner/jury-entry";
import { HeaderTools } from "@/components/owner/shell";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/field";
import { api, errorText, fetcher } from "@/lib/api";
import { useT } from "@/lib/i18n";

export function LoginForm() {
  const { t } = useT();
  const router = useRouter();
  const params = useSearchParams();
  const { mutate } = useSWRConfig();
  const { data: health } = useSWR<{ demo: boolean }>("/api/health", fetcher);
  const [ownerMode, setOwnerMode] = useState(false);
  const [shop, setShop] = useState("");
  const demoLogin = health?.demo && !ownerMode;
  const [username, setUsername] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api("/api/auth/login", { body: { shop_id: demoLogin ? "demo" : shop.trim(), username: demoLogin ? undefined : username.trim() || undefined, passcode: code } });
      // Clear data scoped to the previous session. Public health also drives the welcome screen and tour.
      await mutate((key) => key !== "/api/health", undefined, { revalidate: false });
      await mutate("/api/auth/me");
      const next = params.get("next");
      router.replace(next && next.startsWith("/") && !next.startsWith("//") ? next : "/");
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-dvh lg:grid-cols-[1.1fr_1fr]">
      <div className="relative hidden overflow-hidden bg-bahi lg:block">
        <div className="absolute inset-0 grain opacity-40" />
        <div className="absolute inset-y-0 left-6 w-px bg-gradient-to-b from-transparent via-[#e9c46a]/70 to-transparent" />
        <div className="absolute inset-y-0 left-8 w-px bg-gradient-to-b from-transparent via-[#e9c46a]/40 to-transparent" />
        <div className="relative flex h-full flex-col justify-between p-16 text-[#fbeee0]">
          <div className="flex items-center gap-3">
            <BrandMark size={44} />
            <span className="font-display text-2xl font-semibold">Har Gram Hisab</span>
          </div>
          <div className="max-w-md">
            <p className="font-display text-[2.6rem] font-medium leading-[1.1] tracking-tight">
              Every gram accounted for.<br />Every agreement remembered.
            </p>
            <p className="mt-6 text-lg leading-relaxed text-[#f3d9c4]">
              One shared record of the gold between you and your karigars — confirmed by both of you, on WhatsApp, in his language.
            </p>
          </div>
          <p className="text-sm text-[#e9c9b0]" lang="hi">हर ग्राम हिसाब · दोनों की मंज़ूरी से</p>
        </div>
      </div>

      <div role="main" className="flex flex-col px-6 py-8 sm:px-12">
        <div className="flex justify-end"><HeaderTools /></div>
        <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center">
          <div className="mb-8 lg:hidden"><BrandMark size={48} /></div>
          <h1 className="font-display text-3xl font-semibold tracking-tight">{t("login.title")}</h1>
          <p className="mt-2 text-muted">{t(demoLogin ? "login.demo_title" : "login.subtitle")}</p>
          {demoLogin && <p className="mt-4 rounded-xl border border-dashed border-gold/50 bg-gold-soft/40 px-3 py-2 text-sm text-ink-soft">
            {t("login.demo_hint")}
          </p>}
          <form onSubmit={submit} className="mt-8 space-y-4">
            <Field label={t(demoLogin ? "login.demo_user" : "login.shop")} htmlFor="shop">
              <Input id="shop" value={demoLogin ? "demo" : shop} onChange={(e) => setShop(e.target.value)}
                autoComplete="username" readOnly={demoLogin} required />
            </Field>
            {!demoLogin && <Field label={t("login.staff_user")} htmlFor="staff-username">
              <Input id="staff-username" value={username} onChange={(e) => setUsername(e.target.value)}
                autoComplete="username" autoCapitalize="none" maxLength={40} />
            </Field>}
            <Field label={t("login.passcode")} htmlFor="code" error={error}>
              <Input id="code" type="password" value={code} onChange={(e) => setCode(e.target.value)}
                autoComplete="current-password" required autoFocus invalid={Boolean(error)} />
            </Field>
            <Button type="submit" size="lg" full loading={busy} icon={<LockKeyhole className="size-4" />}>
              {t("login.submit")}
            </Button>
          </form>
          {health?.demo && <button type="button" data-testid="login-mode" disabled={busy}
            className="mt-4 self-start text-sm font-semibold text-bahi underline underline-offset-4"
            onClick={() => { setOwnerMode(!ownerMode); setCode(""); setError(null); }}>
            {t(demoLogin ? "login.owner_mode" : "login.demo_mode")}
          </button>}
          {demoLogin && <JuryEntry compact loggedOut />}
        </div>
      </div>
    </div>
  );
}
