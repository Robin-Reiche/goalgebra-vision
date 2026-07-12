import { Skeleton } from "@/components/skeleton";

/**
 * Statistiken-Tab-Skeleton in Ziel-Geometrie (Perioden-Chips, Legende,
 * sechs Kategorie-Zeilen mit Wertzeile plus Balken, Quellenzeile), damit
 * der Wechsel zum geladenen Chart-Bündel ohne Layout-Sprung passiert.
 * Eigene Datei: der eigentliche Tab (samt recharts) lädt per next/dynamic,
 * das Skeleton darf das Bündel nicht mitziehen.
 */
export function StatistikenTabSkeleton() {
  return (
    <div className="mt-s4">
      <p role="status" className="sr-only">
        Statistiken werden geladen …
      </p>
      <div aria-hidden>
        <div className="flex gap-s3">
          {[0, 1, 2].map((chip) => (
            <Skeleton key={chip} className="h-[24px] w-24 rounded-full" />
          ))}
        </div>
        <Skeleton className="mt-s6 h-[14px] w-64" />
        <div className="mt-s4 space-y-s3">
          {[0, 1, 2, 3, 4, 5].map((zeile) => (
            <div key={zeile} className="py-s2">
              <Skeleton className="h-[18px] w-full" />
              <Skeleton className="mt-s1 h-[14px] w-full" />
            </div>
          ))}
        </div>
        <Skeleton className="mt-s4 h-[13px] w-80 max-w-full" />
      </div>
    </div>
  );
}
