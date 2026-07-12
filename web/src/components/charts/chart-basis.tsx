"use client";

import { useId, useState, type ReactNode } from "react";

import { cn } from "@/lib/utils";

/*
 * KONVENTION (Chart-Basisschicht, Story 2.3): recharts und d3 werden
 * ausschließlich unter web/src/components/charts/ importiert. Feature-Code
 * nutzt nur die Wrapper (BalkenVergleich, LinienChart) und dieses Modul —
 * nie recharts direkt. So bleiben Token-Theming, Tastatur-Tooltips,
 * Legende, Datenbasis-Angabe und sr-only-Datentabelle zentral erzwungen.
 */

/**
 * Token-Farben der Charts: ausschließlich CSS-Variablen aus globals.css,
 * damit beide Themes ohne Chart-Code-Änderung greifen. Keine
 * shadcn-chart-Variablen, keine Hex-Werte im Chart-Code.
 */
export const CHART_FARBEN = {
  /** Heim-Encoding: gefüllt in Akzent (DESIGN.md Team-Encoding). */
  accent: "var(--color-accent)",
  /** Auswärts-Encoding: offen mit Stroke in text-primary. */
  textPrimary: "var(--color-text-primary)",
  /** Achsen-Text. */
  textMuted: "var(--color-text-muted)",
  /** Gridlines: hairline, nie kräftiger. */
  hairline: "var(--color-hairline)",
  hairlineStrong: "var(--color-hairline-strong)",
} as const;

/** SVG-Text in Mono (DESIGN.md Charts): einheitlicher Tick-Stil. */
export const CHART_TICK_STIL = {
  fontFamily: "var(--font-mono)",
  fontSize: 11,
  fill: "var(--color-text-muted)",
} as const;

/** Zahlformat für Chart-Werte: deutsche Schreibweise, nie erfundene Nullen. */
export function formatWert(
  wert: number | null | undefined,
  einheit?: string,
  nachkommastellen?: number
): string {
  if (wert === null || wert === undefined) {
    return "–";
  }
  const text = wert.toLocaleString("de-DE", {
    minimumFractionDigits: nachkommastellen ?? 0,
    maximumFractionDigits: nachkommastellen ?? (Number.isInteger(wert) ? 0 : 2),
  });
  return einheit ? `${text} ${einheit}` : text;
}

/**
 * Tooltip-Fläche (UX-DR): liegt wie alle Overlays auf surface-3 mit
 * Hairline-Border und dezentem Ablöse-Schatten. Wird von beiden Wrappern
 * genutzt — für Hover UND Fokus, nie hover-only.
 */
export function ChartTooltipPanel({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "pointer-events-none rounded-md border border-hairline bg-surface-3 px-s4 py-s3 text-meta text-text-primary shadow-[0_2px_8px_rgba(0,0,0,0.4)]",
        className
      )}
    >
      {children}
    </div>
  );
}

/**
 * Fokus-/Hover-Tooltip um ein fokussierbares Chart-Element: zeigt den
 * Inhalt bei Tastatur-Fokus genauso wie bei Maus-Hover (nie hover-only).
 * Der Träger bekommt tabIndex 0 und trägt die Kernaussage als aria-label,
 * der Tooltip selbst ist für Screenreader redundant (aria-hidden).
 */
export function FokusTooltip({
  ariaLabel,
  tooltip,
  children,
  className,
}: {
  ariaLabel: string;
  tooltip: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  const [offen, setOffen] = useState(false);
  return (
    <div
      tabIndex={0}
      role="img"
      aria-label={ariaLabel}
      className={cn("relative", className)}
      onFocus={() => setOffen(true)}
      onBlur={() => setOffen(false)}
      onMouseEnter={() => setOffen(true)}
      onMouseLeave={() => setOffen(false)}
      // WCAG 1.4.13: Escape schließt den Tooltip, ohne den Fokus zu bewegen.
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          setOffen(false);
        }
      }}
    >
      {children}
      {offen ? (
        <div
          aria-hidden
          // Panel zentriert innerhalb der Trägerbreite mit Max-Breite und
          // Umbruch statt left-1/2 plus nowrap: der Tooltip kann den
          // Viewport auf schmalen Screens nicht mehr verlassen.
          className="absolute bottom-full left-0 right-0 z-10 mb-s2 flex justify-center"
        >
          <ChartTooltipPanel className="max-w-[16rem] break-words">
            {tooltip}
          </ChartTooltipPanel>
        </div>
      ) : null}
    </div>
  );
}

/**
 * Teamnamen-Legende (Zweikanal-Regel): Heim als gefülltes Akzent-Rechteck,
 * Auswärts offen mit Stroke in text-primary — Form plus Farbe, nie
 * Team-Farben, immer mit Teamnamen.
 */
export function TeamLegende({
  heimName,
  auswaertsName,
}: {
  heimName: string;
  auswaertsName: string;
}) {
  return (
    <div className="flex flex-wrap items-center gap-s6 text-meta text-text-secondary">
      <span className="flex items-center gap-s2">
        <span
          aria-hidden
          className="inline-block h-[9px] w-[14px] rounded-[2px] bg-accent"
        />
        {heimName}
      </span>
      <span className="flex items-center gap-s2">
        <span
          aria-hidden
          className="inline-block h-[9px] w-[14px] rounded-[2px] border-[1.5px] border-text-primary"
        />
        {auswaertsName}
      </span>
    </div>
  );
}

/**
 * Datenbasis- und Quellenangabe je Chart (Pflichtzeile), plus optionales
 * StatsBomb-Attributions-Flag (AR-19): Visualisierungen mit
 * StatsBomb-Daten müssen die Attribution tragen. Noch von keinem Chart
 * genutzt, das Flag existiert für spätere Epics.
 */
export function DatenbasisZeile({
  datenbasis,
  quelle,
  statsbombAttribution = false,
}: {
  datenbasis: string;
  quelle: string;
  statsbombAttribution?: boolean;
}) {
  return (
    <p className="text-meta text-text-muted">
      Datenbasis: {datenbasis} · Quelle: {quelle}
      {statsbombAttribution ? " · Daten bereitgestellt von StatsBomb" : null}
    </p>
  );
}

export type DatentabelleZeile = Array<string | number | null>;

/**
 * Zugängliche Datentabelle (sr-only): jeder Chart liefert seine Rohwerte
 * zusätzlich als Tabelle für Screenreader — Grafik ist nie der einzige
 * Zugang zu den Zahlen.
 */
export function SrOnlyDatentabelle({
  beschreibung,
  spalten,
  zeilen,
}: {
  beschreibung: string;
  spalten: string[];
  zeilen: DatentabelleZeile[];
}) {
  return (
    <table className="sr-only">
      <caption>{beschreibung}</caption>
      <thead>
        <tr>
          {spalten.map((spalte) => (
            <th key={spalte} scope="col">
              {spalte}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {zeilen.map((zeile, index) => (
          <tr key={index}>
            {zeile.map((zelle, zellIndex) =>
              zellIndex === 0 ? (
                <th key={zellIndex} scope="row">
                  {zelle ?? "unbekannt"}
                </th>
              ) : (
                <td key={zellIndex}>{zelle ?? "unbekannt"}</td>
              )
            )}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/**
 * Gemeinsamer Rahmen der Chart-Wrapper: aria-Label mit Kernaussage,
 * Legende, Chart-Fläche, Datenbasis-/Quellenzeile und sr-only-Datentabelle
 * — zentral erzwungen, damit kein Chart ohne diese Pflichten rendert.
 */
export function ChartRahmen({
  ariaLabel,
  legende,
  datenbasis,
  quelle,
  statsbombAttribution,
  tabelle,
  children,
  className,
}: {
  ariaLabel: string;
  legende: ReactNode;
  datenbasis: string;
  quelle: string;
  statsbombAttribution?: boolean;
  tabelle: { beschreibung: string; spalten: string[]; zeilen: DatentabelleZeile[] };
  children: ReactNode;
  className?: string;
}) {
  const labelId = useId();
  return (
    <figure
      aria-labelledby={labelId}
      className={cn("m-0 flex flex-col gap-s4", className)}
    >
      <figcaption id={labelId} className="sr-only">
        {ariaLabel}
      </figcaption>
      {legende}
      {children}
      <SrOnlyDatentabelle
        beschreibung={tabelle.beschreibung}
        spalten={tabelle.spalten}
        zeilen={tabelle.zeilen}
      />
      <DatenbasisZeile
        datenbasis={datenbasis}
        quelle={quelle}
        statsbombAttribution={statsbombAttribution}
      />
    </figure>
  );
}
