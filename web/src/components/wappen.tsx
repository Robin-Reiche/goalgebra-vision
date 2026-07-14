"use client";

import { useState } from "react";

import { cn } from "@/lib/utils";

/*
 * Vereinswappen über die kanonische club_id von der Transfermarkt-Bild-CDN
 * (verprobt 2026-07-12: .../wappen/small/{id}.png liefert bis 30px,
 * .../wappen/big/{id}.png 180px, beide quadratisch begrenzt mit
 * erhaltenem Seitenverhältnis). Bewusst ein einfaches <img> statt
 * next/image: externe Domain ohne Optimizer-Umweg, feste Maße gegen
 * Layout-Sprünge, onError-Fallback ohne Platzhalter-Icon.
 */

const WAPPEN_CDN = "https://tmssl.akamaized.net/images/wappen";

/**
 * Kleines Vereinswappen in fester Kantenlänge. Rein dekorativ
 * (aria-hidden, alt leer): der Teamname steht immer als Text daneben.
 * Ohne club_id oder bei CDN-Fehler bleibt der feste Rahmen leer — das
 * Layout springt nie.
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
  const [fehlt, setFehlt] = useState(false);
  return (
    <span
      aria-hidden
      className={cn(
        "inline-flex shrink-0 items-center justify-center",
        className
      )}
      style={{ width: groesse, height: groesse }}
    >
      {clubId != null && !fehlt ? (
        // eslint-disable-next-line @next/next/no-img-element -- externe
        // CDN-Bilder in fixer Kleinstgröße, next/image lohnt hier nicht.
        <img
          src={`${WAPPEN_CDN}/${groesse > 30 ? "big" : "small"}/${clubId}.png`}
          alt=""
          width={groesse}
          height={groesse}
          loading="lazy"
          className="max-h-full max-w-full object-contain"
          onError={() => setFehlt(true)}
        />
      ) : null}
    </span>
  );
}
