import type { Metadata, Viewport } from "next";
import { HelpProvider } from "@/components/help/help";
import { TourMount } from "@/components/tour/mount";
import { Toaster } from "@/components/ui/toast";
import { LangProvider } from "@/lib/i18n";
import { SwrSessionCache } from "@/lib/swr-session";
import "./fonts.css";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Har Gram Hisab", template: "%s · Har Gram Hisab" },
  description: "One shared, confirmed record of every gram between a jeweller and a karigar.",
  applicationName: "Har Gram Hisab",
  manifest: "/manifest.webmanifest",
  icons: { icon: "/icon.svg" },
};

export const viewport: Viewport = {
  themeColor: "#8e1c17",
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
};

const apiOrigin = process.env.NEXT_PUBLIC_API_ORIGIN?.replace(/\/$/, "");

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" suppressHydrationWarning className="antialiased">
      <head>
        {/* The owner's live updates stream straight from the API origin. */}
        {apiOrigin && <link rel="preconnect" href={apiOrigin} crossOrigin="use-credentials" />}
        <link rel="preload" href="/fonts/fraunces-latin.woff2" as="font" type="font/woff2" crossOrigin="anonymous" />
        <link rel="preload" href="/fonts/hankengrotesk-latin.woff2" as="font" type="font/woff2" crossOrigin="anonymous" />
      </head>
      <body className="min-h-dvh">
        <LangProvider>
          <HelpProvider>{children}</HelpProvider>
          <TourMount />
          <SwrSessionCache />
          <Toaster />
        </LangProvider>
      </body>
    </html>
  );
}
