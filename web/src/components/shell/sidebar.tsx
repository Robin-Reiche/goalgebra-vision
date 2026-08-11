"use client";

import { FlaskConical, Video } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

import { DatenstandChip } from "@/components/shell/datenstand-chip";
import { ThemeToggle } from "@/components/shell/theme-toggle";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { PRODUCT_NAME } from "@/lib/brand";
import { cn } from "@/lib/utils";

// Navigation der Abgabe: das Projekt ist eine Machbarkeitsstudie zu Goalgebra
// Vision, und die Oberfläche zeigt genau deren Gegenstand. Sichtbar sind der
// Befund und der Pfad, an dem er entstanden ist.
//
// Die übrigen fünf Bereiche aus den Epics 1, 2 und 10 (Spiele, Vorhersagen,
// Spieler, Vergleich, Vereins-Fit, Daten) sind NICHT entfernt: Routen, Seiten
// und Endpunkte liegen unverändert im Repo und sind über ihre URL erreichbar.
// Sie stehen nur nicht mehr in der Navigation, weil sie zur Frage der Studie
// nichts beitragen. Das Zurücknehmen ist genau diese Liste.
const SECTIONS = [
  { href: "/machbarkeitsstudie", label: "Ergebnisse", icon: FlaskConical },
  { href: "/video-analyse", label: "Video-Analyse", icon: Video },
] as const;

/**
 * Persistente Sidebar (UX-DR2): 216px ab 1280px, darunter Rail 52px rein per
 * CSS-Breakpoint (kein JS-State). Im Rail-Zustand tragen die Items Tooltips,
 * die auch bei Tastatur-Fokus erscheinen (Base-UI-Tooltip, triggerFocus);
 * der zugängliche Name bleibt über sr-only-Labels erhalten, Tooltips
 * ersetzen keinen accessible name. Unter 1024px (einspaltig) bleibt die
 * Navigation als Rail erreichbar, alle Items halten mindestens 24px Hit-Area.
 */
export function Sidebar() {
  const pathname = usePathname();

  return (
    <TooltipProvider>
      <aside
        aria-label="Seitenleiste"
        className="sticky top-0 flex h-dvh flex-col overflow-y-auto border-r border-hairline bg-surface-1 pt-s6 pb-s5 vh-short:static vh-short:h-auto max-xl:items-center max-xl:px-s3 xl:px-s5"
      >
        <div className="flex items-center gap-s4 pb-s6 text-[13px] font-semibold tracking-[-0.01em] max-xl:justify-center xl:px-s5">
          <span aria-hidden className="size-4 shrink-0 rounded-xs bg-accent" />
          <span className="hidden xl:inline">{PRODUCT_NAME}</span>
        </div>

        <nav
          aria-label="Hauptnavigation"
          className="flex w-full flex-col gap-s1 max-xl:items-center"
        >
          {SECTIONS.map(({ href, label, icon: Icon }) => {
            const active =
              pathname === href || pathname.startsWith(`${href}/`);
            return (
              <Tooltip key={href}>
                <TooltipTrigger
                  render={
                    <Link
                      href={href}
                      aria-current={active ? "page" : undefined}
                      className={cn(
                        "flex items-center gap-s5 rounded-md text-[12.5px] tracking-[-0.01em] transition-colors duration-fast",
                        "max-xl:size-8 max-xl:justify-center xl:px-s5 xl:py-s3",
                        active
                          ? "bg-recess text-text-primary"
                          : "text-text-secondary hover:bg-recess hover:text-text-primary"
                      )}
                    />
                  }
                >
                  <Icon
                    aria-hidden
                    strokeWidth={1.6}
                    className={cn(
                      "size-4 shrink-0",
                      active && "text-accent-text"
                    )}
                  />
                  <span className="truncate max-xl:sr-only">{label}</span>
                </TooltipTrigger>
                <TooltipContent side="right" className="xl:hidden">
                  {label}
                </TooltipContent>
              </Tooltip>
            );
          })}
        </nav>

        <div className="mt-auto flex w-full flex-col gap-s5 border-t border-hairline pt-s5 max-xl:items-center">
          <DatenstandChip />
          <ThemeToggle />
        </div>
      </aside>
    </TooltipProvider>
  );
}
