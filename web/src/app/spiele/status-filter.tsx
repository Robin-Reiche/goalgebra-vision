"use client";

import type { GameStatus } from "@/lib/api/use-games";
import { cn } from "@/lib/utils";

export const STATUS_LABELS: Record<GameStatus, string> = {
  anstehend: "Anstehend",
  live: "Live",
  beendet: "Beendet",
};

const ALLE_STATUS: GameStatus[] = ["anstehend", "live", "beendet"];

/**
 * Status-Chips (UX): wirken sofort clientseitig, sind kombinierbar
 * (Mehrfachauswahl = Vereinigung, leere Auswahl = alle) und markieren den
 * aktiven Zustand sichtbar über aria-pressed plus Akzent-Optik.
 * rounded-full ist hier erlaubt (ausschließlich Filter-Chips).
 */
export function StatusFilter({
  auswahl,
  onToggle,
}: {
  auswahl: ReadonlySet<GameStatus>;
  onToggle: (status: GameStatus) => void;
}) {
  return (
    <div role="group" aria-label="Spiele nach Status filtern" className="flex flex-wrap gap-s3">
      {ALLE_STATUS.map((status) => {
        const aktiv = auswahl.has(status);
        return (
          <button
            key={status}
            type="button"
            aria-pressed={aktiv}
            onClick={() => onToggle(status)}
            className={cn(
              "rounded-full border px-s5 py-s1 text-meta transition-colors duration-fast",
              aktiv
                ? "border-accent bg-accent/15 font-medium text-accent-text"
                : "border-hairline-strong text-text-secondary hover:text-text-primary"
            )}
          >
            {STATUS_LABELS[status]}
          </button>
        );
      })}
    </div>
  );
}
