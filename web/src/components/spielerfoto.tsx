"use client";

import { useEffect, useState } from "react";

import { cn } from "@/lib/utils";
import { fuelleBildVorlage, useBildTemplates } from "@/lib/api/use-meta";

/*
 * Spielerfoto (Story 10.4): Hotlink des Spielerfotos über die Sofascore-
 * Spieler-ID (foto_id der API) und das URL-Template aus meta.parameters
 * (bild_templates.spielerfoto). Analog zu wappen.tsx ein einfaches <img> in
 * fester Box, aber MIT deutschem alt-Text aus dem Spielernamen und einem
 * Initialen-Avatar als Fallback statt einer leeren Box.
 *
 * Kein Byte Bilddaten wird gespeichert, das Bild lädt direkt im Browser vom
 * Drittanbieter. Fehlt die ID, ist das Feature abgeschaltet (aktiv=false),
 * lädt das Bild nicht (offline, 403/404) oder fehlt die Vorlage, greift der
 * Initialen-Avatar per onError — kein kaputtes Bild-Symbol, kein Retry, kein
 * Layout-Sprung (feste Maße). Das Foto ist der einzige netzabhängige Inhalt
 * und sein Ausfall ist folgenlos (NFR-1/NFR-3).
 *
 * Datenschutz (DSGVO/Jugend als harte Randbedingung): Spielerfotos sind
 * personenbezogene Daten. Der Hotlink überträgt beim Betrachter zwangsläufig
 * die IP an den Drittanbieter (api.sofascore.com); referrerPolicy="no-referrer"
 * unterbindet zusätzlich, dass die aufrufende URL als Referrer mitgeht. Der
 * ganze Hotlink ist per bild_templates.aktiv=false in configs/domain.yaml
 * abschaltbar (dann nur Initialen-Avatar).
 */

/** Bis zu zwei Initialen aus dem Namen (Vor- und Nachname), sonst "?". */
function initialen(name: string | null | undefined): string {
  if (!name) {
    return "?";
  }
  const teile = name.trim().split(/\s+/).filter(Boolean);
  if (teile.length === 0) {
    return "?";
  }
  if (teile.length === 1) {
    return teile[0].slice(0, 2).toUpperCase();
  }
  return (teile[0][0] + teile[teile.length - 1][0]).toUpperCase();
}

/**
 * Spielerfoto in fester Kantenlänge mit Initialen-Fallback. Ohne foto_id,
 * bei abgeschaltetem Feature oder CDN-Fehler zeigt der feste Rahmen die
 * Initialen — das Layout springt nie. Der Name steht als alt-Text (nicht
 * dekorativ, anders als das Wappen): so bleibt das Foto auch im Profilkopf
 * (Epic 3) ohne Umbau wiederverwendbar.
 */
export function SpielerFoto({
  fotoId,
  name,
  groesse = 24,
  className,
  dekorativ = false,
}: {
  /** Sofascore-Spieler-ID aus der API (foto_id), null heißt kein Foto. */
  fotoId: number | null | undefined;
  /** Spielername für den alt-Text und die Initialen (null: "?" bzw. "Spieler"). */
  name: string | null | undefined;
  /** Kantenlänge in px. */
  groesse?: number;
  className?: string;
  /** Dekorativ im Marker-Kontext (aria-hidden, alt leer): der umgebende Anker
   * trägt den Namen bereits per aria-label, das Foto darf ihn nicht doppeln. */
  dekorativ?: boolean;
}) {
  const templates = useBildTemplates();
  const [fehlt, setFehlt] = useState(false);
  const aktiv = templates?.aktiv !== false;
  const url =
    aktiv && fotoId != null
      ? fuelleBildVorlage(templates?.spielerfoto, { id: fotoId })
      : null;
  // Wechselt die Ziel-URL (andere ID beim Navigieren ODER anderes Template
  // beim Snapshot-Wechsel), den Fehlerzustand neu zulassen — sonst bliebe ein
  // einmal gescheitertes Foto dauerhaft leer, auch wenn die neue URL trägt.
  useEffect(() => {
    setFehlt(false);
  }, [url]);

  const zeigtFoto = url !== null && !fehlt;

  return (
    <span
      aria-hidden={dekorativ || undefined}
      className={cn(
        "relative inline-flex shrink-0 items-center justify-center overflow-hidden rounded-full border border-hairline bg-surface-2",
        className
      )}
      style={{ width: groesse, height: groesse }}
    >
      {zeigtFoto ? (
        // eslint-disable-next-line @next/next/no-img-element -- externer
        // Hotlink in fixer Größe, next/image lohnt hier nicht (feste Maße,
        // onError-Fallback, kein Optimizer-Umweg über eine fremde Domain).
        <img
          src={url}
          alt={dekorativ ? "" : name ?? "Spieler"}
          width={groesse}
          height={groesse}
          loading="lazy"
          // Datenschutz (DSGVO): kein Referrer an den Drittanbieter (H1).
          referrerPolicy="no-referrer"
          className="size-full object-cover"
          onError={() => setFehlt(true)}
        />
      ) : (
        <span
          aria-hidden
          className="num text-[0.6em] font-medium leading-none text-text-secondary"
        >
          {initialen(name)}
        </span>
      )}
    </span>
  );
}
