import type { Metadata, Viewport } from "next";
import { preload } from "react-dom";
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

// A ~300-byte blurred copy of the intro poster, painted by the server-rendered page itself. On a first visit it shows
// at once (before any script has downloaded); the welcome screen takes over when it mounts.
const LQIP = "data:image/jpeg;base64,/9j/4AAQSkZJRgABAgAAAQABAAD//gAPTGF2YzYzLjEuMTAyAP/bAEMACBgYHBgcISEhISEhJyQnKCgoJycnJygoKCsrKzMzMysrKygoKyswMDMzNzk3NDQzNDk5PDw8SEhFRVRUV2dnfP/EAGYAAAMBAQEAAAAAAAAAAAAAAAEDBQcGBAEBAQEBAAAAAAAAAAAAAAAAAwIEABAAAgICAQMFAQAAAAAAAAAAAQIAESEDMRJRYRSBkbFBBBEBAQEBAQEAAAAAAAAAAAAAAAERElEx/8AAEQgAFAAUAwEiAAIRAAMRAP/aAAwDAQACEQMRAD8A3C81XvcacDvOfcJsbWxGdZsfEXvdmSlwe+R9TJsOvQyKP6VAF3dZri4fUp5k9T12VEVzX5CX8CeZeITCnxaOznqMT1GBuTFTId//2Q==";
const FIRST_VISIT = `try{var p=location.pathname;if(!localStorage.getItem("hgh-welcome-seen")&&!["/p/","/k/","/r/","/phone/","/check"].some(function(x){return p.indexOf(x)===0}))document.documentElement.dataset.w="1"}catch(e){}`;

export default function RootLayout({ children }: LayoutProps<"/">) {
  preload("/intro/quick-en.jpg", { as: "image" }); // the welcome poster starts loading with the page, not after the scripts
  return (
    <html lang="en" suppressHydrationWarning className={`${serif.variable} ${ui.variable} ${deva.variable} ${kannada.variable} ${telugu.variable} ${code.variable} antialiased`}>
      <body className="min-h-dvh">
        <script dangerouslySetInnerHTML={{ __html: FIRST_VISIT }} />
        <div id="lqip" aria-hidden="true" className="fixed inset-0 z-[79] hidden items-end justify-center bg-ink/60 sm:items-center sm:p-6 [html[data-w='1']_&]:flex">
          <div className="w-full max-w-md rounded-t-3xl border border-line bg-paper p-4 sm:rounded-3xl sm:p-6">
            <div className="aspect-square w-full overflow-hidden rounded-2xl bg-ink">
              <div className="size-full scale-110 blur-xl" style={{ backgroundImage: `url(${LQIP})`, backgroundSize: "cover" }} />
            </div>
          </div>
        </div>
        <LangProvider>
          <HelpProvider>{children}</HelpProvider>
          <Toaster />
        </LangProvider>
      </body>
    </html>
  );
}
