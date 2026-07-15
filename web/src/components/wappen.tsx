"use client";

import { useState } from "react";

import { cn } from "@/lib/utils";
import { fuelleBildVorlage, useBildTemplates } from "@/lib/api/use-meta";

/*
 * Vereinswappen über die kanonische club_id von der Transfermarkt-Bild-CDN
 * (verprobt 2026-07-12: .../wappen/small/{id}.png liefert bis 30px,
 * .../wappen/big/{id}.png 180px, beide quadratisch begrenzt mit
 * erhaltenem Seitenverhältnis). Bewusst ein einfaches <img> statt
 * next/image: externe Domain ohne Optimizer-Umweg, feste Maße gegen
 * Layout-Sprünge, onError-Fallback ohne Platzhalter-Icon. Die CDN-URL steht
 * seit Story 10.4 NICHT mehr im Code, sondern kommt als Vorlage aus
 * meta.parameters (bild_templates.wappen, AR-12); kein Bild-Host im Frontend.
 */

/**
 * Kleines Vereinswappen in fester Kantenlänge. Rein dekorativ
 * (aria-hidden, alt leer): der Teamname steht immer als Text daneben.
 * Ohne club_id, bei abgeschaltetem Feature (aktiv=false), fehlender Vorlage
 * oder CDN-Fehler bleibt der feste Rahmen leer — das Layout springt nie.
 */
export function Wappen({
  clubId,
  groesse = 20,
  className,
}: {
  clubId: number | null | undefined;
  /** Kantenlänge in px (Liste ~20, Spielkopf ~44). */
  groesse?: number;
  className?: string;
}) {
  const templates = useBildTemplates();
  const [fehlt, setFehlt] = useState(false);
  const aktiv = templates?.aktiv !== false;
  const url =
    aktiv && clubId != null
      ? fuelleBildVorlage(templates?.wappen, {
          id: clubId,
          groesse: groesse > 30 ? "big" : "small",
        })
      : null;
  return (
    <span
      aria-hidden
      className={cn(
        "inline-flex shrink-0 items-center justify-center",
        className
      )}
      style={{ width: groesse, height: groesse }}
    >
      {url !== null && !fehlt ? (
        // eslint-disable-next-line @next/next/no-img-element -- externe
        // CDN-Bilder in fixer Kleinstgröße, next/image lohnt hier nicht.
        <img
          src={url}
          alt=""
          width={groesse}
          height={groesse}
          loading="lazy"
          // Kein Referrer an den Bild-Host (konsistent mit dem Spielerfoto, H1).
          referrerPolicy="no-referrer"
          className="max-h-full max-w-full object-contain"
          onError={() => setFehlt(true)}
        />
      ) : null}
    </span>
  );
}
