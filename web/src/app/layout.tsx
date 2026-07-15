import type { Metadata } from "next";
import localFont from "next/font/local";
import "./globals.css";
import { Sidebar } from "@/components/shell/sidebar";
import { Topbar } from "@/components/shell/topbar";
import { PRODUCT_NAME } from "@/lib/brand";
import { Providers } from "./providers";

const inter = localFont({
  src: "../fonts/InterVariable.woff2",
  weight: "100 900",
  display: "swap",
  variable: "--font-inter",
});

// Setzt data-theme vor dem ersten Paint: Dark ist Default,
// eine localStorage-Präferenz ("light" oder "dark") gewinnt.
const themeInitScript =
  '(function(){var t="dark";try{var s=localStorage.getItem("theme");if(s==="light"||s==="dark"){t=s;}}catch(e){}document.documentElement.setAttribute("data-theme",t);})();';

export const metadata: Metadata = {
  title: { template: `%s · ${PRODUCT_NAME}`, default: PRODUCT_NAME },
  description: "Analyse-Terminal für Fußball-Scouting",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="de"
      data-theme="dark"
      className={`${inter.variable} antialiased`}
      suppressHydrationWarning
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeInitScript }} />
      </head>
      <body className="min-h-dvh">
        {/* Skip-Link: erstes fokussierbares Element jeder Surface (UX-DR16) */}
        <a
          href="#hauptinhalt"
          className="sr-only focus:not-sr-only focus:fixed focus:top-s4 focus:left-s4 focus:z-50 focus:rounded-md focus:border focus:border-hairline-strong focus:bg-surface-3 focus:px-s6 focus:py-s4"
        >
          Zum Inhalt springen
        </a>
        <Providers>
          {/* Shell-Grid: volle Sidebar ab 1280px, Rail darunter (UX-DR18),
              Maße aus den Shell-Token in globals.css; unter 1024px stapeln
              Inhalte einspaltig in main. */}
          <div className="grid min-h-dvh grid-cols-[var(--spacing-rail-width)_1fr] xl:grid-cols-[var(--spacing-sidebar-width)_1fr]">
            <Sidebar />
            <div className="flex min-w-0 flex-col">
              <Topbar />
              {/* tabIndex -1: Skip-Link-Ziel bekommt den Fokus zuverlässig;
                  kein sichtbarer Ring nötig, main ist nicht interaktiv. */}
              <main
                id="hauptinhalt"
                tabIndex={-1}
                className="min-w-0 flex-1 p-pad-page outline-none"
              >
                {children}
              </main>
            </div>
          </div>
        </Providers>
      </body>
    </html>
  );
}
