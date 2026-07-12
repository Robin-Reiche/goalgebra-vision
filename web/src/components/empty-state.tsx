import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/**
 * Gapbox-Leerzustand (UX-DR14): gestrichelte Border, zentrierte Erklärung,
 * nüchterne Scout-Sprache. Einzige Quelle für alle Leerzustände der App,
 * nie 404, nie leere Fläche.
 */
export function EmptyState({
  title,
  description,
  hint,
  className,
}: {
  title: string;
  description: string;
  /** Optionaler Verweis, z. B. Link in den Daten-Bereich. */
  hint?: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center gap-s3 rounded-lg border border-dashed border-hairline-strong px-pad-panel py-s7 text-center",
        className
      )}
    >
      <p className="text-heading-panel">{title}</p>
      <p className="max-w-md text-meta text-text-muted">{description}</p>
      {hint ? <div className="text-meta">{hint}</div> : null}
    </div>
  );
}
