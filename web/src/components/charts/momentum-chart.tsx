"use client";

import { useId } from "react";
import {
  Area,
  AreaChart,
  ReferenceDot,
  ReferenceLine,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import {
  CHART_FARBEN,
  CHART_TICK_STIL,
  ChartRahmen,
  ChartTooltipPanel,
  formatWert,
} from "./chart-basis";

/*
 * MomentumChart (Story 2.4): Druckverlauf -100..100 um die Nullachse.
 * recharts wird nur hier (unter web/src/components/charts/) importiert —
 * Feature-Code nutzt ausschließlich diesen Wrapper.
 */

export type MomentumChartPunkt = {
  minute: number;
  wert: number;
};

export type MomentumTorMarker = {
  minute: number;
  heim: boolean | null;
  spielerName: string | null;
};

/** Vorhandene Punkt-Minute, die dem Tor-Marker am nächsten liegt: der
 * Marker sitzt auf der Kurve, nie auf einer erfundenen Stelle. */
function naechsterPunkt(
  punkte: MomentumChartPunkt[],
  minute: number
): MomentumChartPunkt | null {
  let bester: MomentumChartPunkt | null = null;
  for (const punkt of punkte) {
    if (
      bester === null ||
      Math.abs(punkt.minute - minute) < Math.abs(bester.minute - minute)
    ) {
      bester = punkt;
    }
  }
  return bester;
}

function markerLabel(tor: MomentumTorMarker, heimName: string, auswaertsName: string) {
  const team =
    tor.heim === true ? heimName : tor.heim === false ? auswaertsName : "unbekannt";
  return `Tor ${tor.spielerName ?? "unbekannter Schütze"} (${team}), Minute ${tor.minute}`;
}

/**
 * Momentum-Verlauf als Akzent-Tint-Fläche um die Nullachse (Zweikanal-
 * Regel: oben = Heim in Akzent, unten = Auswärts in text-primary, dazu
 * Teamnamen-Labels an beiden Polen), Tor-Marker als ReferenceDot in der
 * Team-Kodierung (Heim gefüllt, Auswärts offen), Tooltip per Tastatur
 * (recharts-Accessibility-Ebene: Chart fokussieren, Pfeiltasten), Rahmen
 * mit Datenbasis-Zeile inklusive Herkunft und sr-only-Datentabelle.
 */
export function MomentumChart({
  punkte,
  tore,
  heimName,
  auswaertsName,
  hoehe = 200,
  ariaLabel,
  datenbasis,
  quelle,
}: {
  punkte: MomentumChartPunkt[];
  tore: MomentumTorMarker[];
  heimName: string;
  auswaertsName: string;
  hoehe?: number;
  /** Kernaussage des Charts für assistive Technologien. */
  ariaLabel: string;
  datenbasis: string;
  quelle: string;
}) {
  const gradientId = useId();
  const flaecheId = `${gradientId}-flaeche`;
  const linieId = `${gradientId}-linie`;
  const maxMinute = punkte.reduce((max, p) => Math.max(max, p.minute), 0);
  // Untere X-Grenze an das Daten-Minimum gekoppelt (nie über 1): kein
  // Punkt kann links von der Achse liegen.
  const minMinute = punkte.reduce((min, p) => Math.min(min, p.minute), 1);
  const marker = tore
    .map((tor) => ({ tor, punkt: naechsterPunkt(punkte, tor.minute) }))
    .filter((eintrag) => eintrag.punkt !== null);
  // Je gesnappter Punkt-Minute ALLE Tore sammeln (Liste statt Einzelwert):
  // kollidierende Tore (z. B. Doppelschlag in derselben Minute) dürfen
  // sich in Tooltip und Datentabelle nicht überschreiben.
  const torMinuten = new Map<number, MomentumTorMarker[]>();
  for (const { tor, punkt } of marker) {
    const liste = torMinuten.get(punkt!.minute);
    if (liste) {
      liste.push(tor);
    } else {
      torMinuten.set(punkt!.minute, [tor]);
    }
  }

  return (
    <ChartRahmen
      ariaLabel={ariaLabel}
      legende={
        <p className="text-meta text-text-secondary">
          Ausschlag nach oben: Druck {heimName} · nach unten: Druck{" "}
          {auswaertsName}
        </p>
      }
      datenbasis={datenbasis}
      quelle={quelle}
      tabelle={{
        beschreibung: ariaLabel,
        spalten: ["Spielminute", "Momentum (positiv = Heim)", "Tor"],
        zeilen: punkte.map((punkt) => {
          const toreAmPunkt = torMinuten.get(punkt.minute);
          return [
            String(punkt.minute),
            formatWert(punkt.wert),
            toreAmPunkt
              ? toreAmPunkt
                  .map((tor) => markerLabel(tor, heimName, auswaertsName))
                  .join("; ")
              : null,
          ];
        }),
      }}
    >
      <div className="relative">
        {/* Teamnamen-Labels an den Polen (Zweikanal-Regel): oben Heim,
            unten Auswärts — Farbe ist nie der einzige Träger. */}
        <span
          aria-hidden
          className="pointer-events-none absolute left-[48px] top-0 z-10 text-meta text-text-muted"
        >
          {heimName}
        </span>
        <span
          aria-hidden
          className="pointer-events-none absolute bottom-s7 left-[48px] z-10 text-meta text-text-muted"
        >
          {auswaertsName}
        </span>
        <AreaChart
          width="100%"
          height={hoehe}
          data={punkte}
          margin={{ top: 6, right: 8, bottom: 0, left: 0 }}
        >
          <defs>
            {/* Feste Y-Domain [-100, 100]: die Nullachse liegt exakt bei
                50 % — Tint-Fläche und Linie wechseln dort die Team-Farbe
                (oben Akzent = Heim, unten text-primary = Auswärts). */}
            <linearGradient id={flaecheId} x1="0" y1="0" x2="0" y2="1">
              <stop
                offset="0%"
                stopColor={CHART_FARBEN.accent}
                stopOpacity={0.45}
              />
              <stop
                offset="50%"
                stopColor={CHART_FARBEN.accent}
                stopOpacity={0.05}
              />
              <stop
                offset="50%"
                stopColor={CHART_FARBEN.textPrimary}
                stopOpacity={0.05}
              />
              <stop
                offset="100%"
                stopColor={CHART_FARBEN.textPrimary}
                stopOpacity={0.35}
              />
            </linearGradient>
            <linearGradient id={linieId} x1="0" y1="0" x2="0" y2="1">
              <stop offset="50%" stopColor={CHART_FARBEN.accent} />
              <stop offset="50%" stopColor={CHART_FARBEN.textPrimary} />
            </linearGradient>
          </defs>
          <XAxis
            dataKey="minute"
            type="number"
            domain={[minMinute, Math.max(90, maxMinute)]}
            ticks={[15, 30, 45, 60, 75, 90].filter(
              (tick) => tick <= Math.max(90, maxMinute)
            )}
            tick={CHART_TICK_STIL}
            tickLine={false}
            axisLine={{ stroke: CHART_FARBEN.hairlineStrong }}
          />
          <YAxis
            width={40}
            domain={[-100, 100]}
            ticks={[-100, 0, 100]}
            tick={CHART_TICK_STIL}
            tickLine={false}
            axisLine={false}
          />
          <ReferenceLine y={0} stroke={CHART_FARBEN.hairlineStrong} />
          <Tooltip
            cursor={{ stroke: CHART_FARBEN.hairlineStrong }}
            content={({ active, payload, label }) => {
              if (!active || !payload || payload.length === 0) {
                return null;
              }
              const wert = payload[0]?.value;
              const minute = Number(label);
              const toreAmPunkt = torMinuten.get(minute);
              return (
                <ChartTooltipPanel>
                  <span className="flex flex-col gap-s1">
                    <span className="font-medium">
                      Minute <span className="num">{String(label)}</span>
                    </span>
                    <span>
                      {typeof wert === "number" && wert !== 0
                        ? `Druck ${wert > 0 ? heimName : auswaertsName}: `
                        : "Momentum: "}
                      <span className="num">
                        {typeof wert === "number"
                          ? formatWert(Math.abs(wert))
                          : "–"}
                      </span>
                    </span>
                    {toreAmPunkt
                      ? toreAmPunkt.map((tor, index) => (
                          <span key={index} className="text-text-muted">
                            {markerLabel(tor, heimName, auswaertsName)}
                          </span>
                        ))
                      : null}
                  </span>
                </ChartTooltipPanel>
              );
            }}
          />
          <Area
            dataKey="wert"
            name="Momentum"
            type="monotone"
            baseValue={0}
            // Datenlücken bleiben Lücken (NULL heißt unbekannt, nie 0).
            connectNulls={false}
            stroke={`url(#${linieId})`}
            strokeWidth={1.5}
            fill={`url(#${flaecheId})`}
            dot={false}
            activeDot={{ r: 3 }}
            isAnimationActive={false}
          />
          {marker.map(({ tor, punkt }, index) => (
            <ReferenceDot
              // Index im Key: kollidierende Tore (gleiche Minute, gleicher
              // oder fehlender Schütze) bleiben eigene Elemente.
              key={`${tor.minute}-${index}-${tor.spielerName ?? ""}`}
              x={punkt!.minute}
              y={punkt!.wert}
              r={4}
              // Team-Kodierung wie überall: Heim gefüllt in Akzent,
              // Auswärts offen mit Stroke in text-primary. heim null
              // (unbekannt) bekommt eine neutrale dritte Kodierung: offen
              // mit Stroke in text-muted — nie wie ein Heimtor gefüllt.
              fill={
                tor.heim === true
                  ? CHART_FARBEN.accent
                  : "var(--color-surface-2)"
              }
              stroke={
                tor.heim === true
                  ? CHART_FARBEN.accent
                  : tor.heim === false
                    ? CHART_FARBEN.textPrimary
                    : CHART_FARBEN.textMuted
              }
              strokeWidth={1.5}
            />
          ))}
        </AreaChart>
      </div>
    </ChartRahmen>
  );
}
