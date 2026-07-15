import { Skeleton } from "@/components/skeleton";

/**
 * Aufstellungen-Tab-Skeleton in Ziel-Geometrie (Legende, Spielfeld im
 * 105:68-Verhältnis, zwei Bank-Spalten, Quellenzeile), damit der Wechsel
 * zum geladenen Chart-Bündel ohne Layout-Sprung passiert. Eigene Datei:
 * der eigentliche Tab (samt d3-scale) lädt per next/dynamic, das Skeleton
 * darf das Bündel nicht mitziehen.
 */
export function AufstellungenTabSkeleton() {
  return (
    <div className="mt-s4">
      <p role="status" className="sr-only">
        Aufstellungen werden geladen …
      </p>
      <div aria-hidden>
        <Skeleton className="h-[14px] w-64" />
        <Skeleton className="mt-s2 h-[14px] w-48" />
        {/* Identischer Breiten-Deckel wie in pitch.tsx (Story 10.4): 64rem,
            zentriert — sonst springt das Layout beim Übergang zum Feld. */}
        <Skeleton className="mx-auto mt-s4 aspect-[105/68] w-full max-w-[64rem] rounded-md" />
        <div className="mt-s6 grid gap-s6 sm:grid-cols-2">
          {[0, 1].map((spalte) => (
            <div key={spalte} className="space-y-s2">
              <Skeleton className="h-[18px] w-32" />
              {[0, 1, 2, 3].map((zeile) => (
                <Skeleton key={zeile} className="h-[22px] w-full" />
              ))}
            </div>
          ))}
        </div>
        <Skeleton className="mt-s4 h-[13px] w-80 max-w-full" />
      </div>
    </div>
  );
}
