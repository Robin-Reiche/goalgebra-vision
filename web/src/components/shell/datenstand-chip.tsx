"use client";

import { Clock } from "lucide-react";
import Link from "next/link";

import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { useMeta } from "@/lib/api/use-meta";
import { cn } from "@/lib/utils";

// Datumsformatierung nur im Frontend (AD-7): globaler Stichtag kommt als
// UTC-ISO-8601 aus meta.cutoff_utc und rendert deutsch, explizit als UTC.
const stichtagFormat = new Intl.DateTimeFormat("de-DE", {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "UTC",
});

export function formatStichtag(isoUtc: string): string {
  // ECMA-262 garantiert nur drei Nachkommastellen: Mikrosekunden-Anteile
  // (z. B. .801977 aus Python-Isoformat) vor dem Parsen auf Millisekunden
  // kürzen, sonst liefern manche Engines NaN.
  const date = new Date(isoUtc.replace(/(\.\d{3})\d+/, "$1"));
  if (Number.isNaN(date.getTime())) {
    return isoUtc; // Fallback bleibt der rohe String
  }
  return `${stichtagFormat.format(date)} UTC`;
}

/**
 * Datenstand-Chip unten in der Sidebar (UX-DR2, UX-DR3): Mono-Optik,
 * konsumiert /api/meta über den bestehenden Query-Hook, verlinkt nach /daten
 * (dort steht der Stichtag je Quelle). Zustände: Snapshot aktiv (globaler
 * Stichtag), kein Snapshot bzw. definiert verweigert (data_status aus dem
 * Backend), API nicht erreichbar.
 */
export function DatenstandChip() {
  const { data, isPending, isError, error } = useMeta();

  let detail: string;
  let isProblem = false;
  if (isPending) {
    detail = "wird geladen …";
  } else if (isError) {
    // TypeError = fetch selbst gescheitert, die deutsche Meldung kommt aus
    // fetchMeta (502/503/504). Alles andere bekommt ein stabiles Kurzlabel,
    // die konkrete error.message wandert ins title-Attribut.
    detail =
      error instanceof TypeError || error.message === "API nicht erreichbar"
        ? "API nicht erreichbar"
        : "API-Fehler";
    isProblem = true;
  } else if (data.meta.snapshot_id === null) {
    // Leerstring-Guard: leerer data_status fällt auf definiertes Label
    // zurück; bei verweigertem Laden trägt data_status die deutsche Meldung.
    detail = data.meta.data_status || "Kein Snapshot aktiv";
  } else if (data.meta.cutoff_utc) {
    detail = formatStichtag(data.meta.cutoff_utc);
  } else {
    detail = data.meta.data_status || "Snapshot aktiv";
  }

  // title zeigt die volle Meldung, wenn der Chip-Text abgeschnitten ist.
  const errorDetail = isError && error.message ? error.message : detail;

  return (
    <div>
      <Tooltip>
        <TooltipTrigger
          render={
            <Link
              href="/daten"
              title={errorDetail}
              className="flex items-center rounded-sm font-mono text-[10.5px] leading-normal text-text-muted transition-colors duration-fast max-lg:min-h-6 max-xl:size-8 max-xl:justify-center max-xl:hover:bg-recess max-xl:hover:text-text-primary xl:block xl:border xl:border-hairline xl:px-s4 xl:py-s2 xl:hover:border-hairline-strong"
            />
          }
        >
          <Clock aria-hidden className="size-4 xl:hidden" />
          {/* Live-Region auf dem inneren Text-Element, nicht auf dem Link:
              sie darf keinen interaktiven Inhalt umschließen. */}
          <span role="status" className="max-xl:sr-only">
            <span className="block text-[9px] uppercase tracking-[0.07em]">
              Datenstand
            </span>
            <span
              className={cn(
                "block truncate font-medium",
                isProblem ? "text-r-bad-text" : "text-text-secondary"
              )}
            >
              {detail}
            </span>
          </span>
        </TooltipTrigger>
        <TooltipContent side="right" className="xl:hidden">
          Datenstand: {detail}
        </TooltipContent>
      </Tooltip>
    </div>
  );
}
