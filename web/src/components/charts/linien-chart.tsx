"use client";

import {
  CartesianGrid,
  Line,
  LineChart,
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
 * LinienChart (Chart-Basisschicht, Story 2.3): Verlaufslinien über einer
 * X-Achse, vorbereitet für Story 2.4 (Momentum/gleitender Schnitt).
 * recharts wird nur hier (unter web/src/components/charts/) importiert —
 * Feature-Code nutzt ausschließlich diesen Wrapper.
 */

export type LinienSerie = {
  /** Schlüssel der Serie in den Datenpunkten. */
  datenKey: string;
  /** Deutsches Label für Legende, Tooltip und Datentabelle. */
  name: string;
  /**
   * Encoding-Variante (Zweikanal-Regel: Farbe plus Strichmuster):
   * "akzent" = durchgezogene Akzent-Linie (Default, z. B. Heim/Verlauf),
   * "kontrast" = gestrichelte Linie in text-primary (z. B. Auswärts).
   */
  variante?: "akzent" | "kontrast";
};

export type LinienPunkt = Record<string, number | string | null>;

function LinienLegende({ serien }: { serien: LinienSerie[] }) {
  return (
    <div className="flex flex-wrap items-center gap-s6 text-meta text-text-secondary">
      {serien.map((serie) => (
        <span key={serie.datenKey} className="flex items-center gap-s2">
          <svg aria-hidden width="18" height="8" className="shrink-0">
            <line
              x1="1"
              y1="4"
              x2="17"
              y2="4"
              stroke={
                serie.variante === "kontrast"
                  ? CHART_FARBEN.textPrimary
                  : CHART_FARBEN.accent
              }
              strokeWidth="2"
              strokeDasharray={serie.variante === "kontrast" ? "4 3" : undefined}
            />
          </svg>
          {serie.name}
        </span>
      ))}
    </div>
  );
}

/**
 * Verlaufslinien mit Token-Theming (Gridlines hairline, Achsen text-muted,
 * SVG-Text in Mono), Legende, Datenbasis-/Quellenangabe und sr-only-
 * Datentabelle. Datenlücken (null) unterbrechen die Linie (connectNulls
 * false, nie 0 erfinden). Tastatur-Zugang über die recharts-
 * Accessibility-Ebene: der Chart ist fokussierbar, Pfeiltasten bewegen
 * den aktiven Punkt und zeigen den Tooltip — nie hover-only.
 */
export function LinienChart({
  daten,
  xKey,
  xLabel,
  serien,
  einheit,
  nachkommastellen,
  hoehe = 220,
  ariaLabel,
  datenbasis,
  quelle,
  statsbombAttribution,
}: {
  daten: LinienPunkt[];
  xKey: string;
  /** Spaltenkopf der X-Werte in der Datentabelle (z. B. "Spielminute"). */
  xLabel?: string;
  serien: LinienSerie[];
  einheit?: string;
  nachkommastellen?: number;
  hoehe?: number;
  /** Kernaussage des Charts für assistive Technologien. */
  ariaLabel: string;
  datenbasis: string;
  quelle: string;
  statsbombAttribution?: boolean;
}) {
  return (
    <ChartRahmen
      ariaLabel={ariaLabel}
      legende={<LinienLegende serien={serien} />}
      datenbasis={datenbasis}
      quelle={quelle}
      statsbombAttribution={statsbombAttribution}
      tabelle={{
        beschreibung: ariaLabel,
        spalten: [xLabel ?? xKey, ...serien.map((serie) => serie.name)],
        zeilen: daten.map((punkt) => [
          punkt[xKey] === null || punkt[xKey] === undefined
            ? "unbekannt"
            : String(punkt[xKey]),
          ...serien.map((serie) => {
            const wert = punkt[serie.datenKey];
            return typeof wert === "number"
              ? formatWert(wert, einheit, nachkommastellen)
              : null;
          }),
        ]),
      }}
    >
      <LineChart
        width="100%"
        height={hoehe}
        data={daten}
        margin={{ top: 6, right: 8, bottom: 0, left: 0 }}
      >
        <CartesianGrid stroke={CHART_FARBEN.hairline} vertical={false} />
        <XAxis
          dataKey={xKey}
          tick={CHART_TICK_STIL}
          tickLine={false}
          axisLine={{ stroke: CHART_FARBEN.hairlineStrong }}
        />
        <YAxis
          width={34}
          tick={CHART_TICK_STIL}
          tickLine={false}
          axisLine={false}
        />
        <Tooltip
          cursor={{ stroke: CHART_FARBEN.hairlineStrong }}
          content={({ active, payload, label }) => {
            if (!active || !payload || payload.length === 0) {
              return null;
            }
            return (
              <ChartTooltipPanel>
                <span className="flex flex-col gap-s1">
                  <span className="font-medium">
                    {xLabel ? `${xLabel} ` : ""}
                    {String(label)}
                  </span>
                  {payload.map((eintrag) => (
                    <span key={String(eintrag.dataKey)}>
                      {eintrag.name}:{" "}
                      <span className="num">
                        {typeof eintrag.value === "number"
                          ? formatWert(eintrag.value, einheit, nachkommastellen)
                          : "–"}
                      </span>
                    </span>
                  ))}
                </span>
              </ChartTooltipPanel>
            );
          }}
        />
        {serien.map((serie) => (
          <Line
            key={serie.datenKey}
            dataKey={serie.datenKey}
            name={serie.name}
            type="monotone"
            // Datenlücken bleiben Lücken: nie über fehlende Werte hinweg
            // verbinden (NULL heißt unbekannt, nie 0).
            connectNulls={false}
            stroke={
              serie.variante === "kontrast"
                ? CHART_FARBEN.textPrimary
                : CHART_FARBEN.accent
            }
            strokeWidth={2}
            strokeDasharray={serie.variante === "kontrast" ? "4 3" : undefined}
            dot={false}
            activeDot={{ r: 3 }}
            isAnimationActive={false}
          />
        ))}
      </LineChart>
    </ChartRahmen>
  );
}
