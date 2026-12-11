import type { Metadata, Viewport } from "next";
import { Fraunces, Hanken_Grotesk, IBM_Plex_Mono, Noto_Sans_Devanagari, Noto_Sans_Kannada, Noto_Sans_Telugu } from "next/font/google";
import { HelpProvider } from "@/components/help/help";
import { Toaster } from "@/components/ui/toast";
import { LangProvider } from "@/lib/i18n";
import "./globals.css";

const serif = Fraunces({ variable: "--font-serif", subsets: ["latin"], axes: ["opsz", "SOFT"] });
const ui = Hanken_Grotesk({ variable: "--font-ui", subsets: ["latin"] });
// Low-end phones on 3G: the Indian scripts and the mono face load only when text in them is on screen (no
// preload), in the two weights the screens use (regular and semibold; medium and bold fall back to the nearest).
const deva = Noto_Sans_Devanagari({ variable: "--font-deva", subsets: ["devanagari"], weight: ["400", "600"], preload: false });
const kannada = Noto_Sans_Kannada({ variable: "--font-kannada", subsets: ["kannada"], weight: ["400", "600"], preload: false });
const telugu = Noto_Sans_Telugu({ variable: "--font-telugu", subsets: ["telugu"], weight: ["400", "600"], preload: false });
const code = IBM_Plex_Mono({ variable: "--font-code", subsets: ["latin"], weight: ["400", "600"], preload: false });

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

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" suppressHydrationWarning className={`${serif.variable} ${ui.variable} ${deva.variable} ${kannada.variable} ${telugu.variable} ${code.variable} antialiased`}>
      <body className="min-h-dvh">
        <LangProvider>
          <HelpProvider>{children}</HelpProvider>
          <Toaster />
        </LangProvider>
      </body>
    </html>
  );
}
