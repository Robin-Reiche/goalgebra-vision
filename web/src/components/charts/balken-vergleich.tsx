"use client";

import { Bar, BarChart, ReferenceLine, XAxis, YAxis } from "recharts";

import {
  CHART_FARBEN,
  ChartRahmen,
  FokusTooltip,
  TeamLegende,
  formatWert,
} from "./chart-basis";

/*
 * BalkenVergleich (Chart-Basisschicht, Story 2.3): zweiseitige
 * Gegenüberstellung Heim/Auswärts je Kategorie. recharts wird nur hier
 * (unter web/src/components/charts/) importiert — Feature-Code nutzt
 * ausschließlich diesen Wrapper.
 */

export type BalkenKategorie = {
  /** Stabiler Schlüssel der Kategorie (z. B. "ballbesitz_pct"). */
  key: string;
  /** Deutsches Label der Reihe (z. B. "Ballbesitz"). */
  label: string;
  heim: number | null;
  auswaerts: number | null;
  /** Anzeigeeinheit, z. B. "%". */
  einheit?: string;
  /** Feste Nachkommastellen (xG: 2). */
  nachkommastellen?: number;
  /** Herkunft der Reihe (xG trägt ihre eigene Quelle, AR-15). */
  quelle: string;
};

/** Anteil [0,1] am Zeilen-Maximum; null bleibt null (nie 0, AR-17). */
function anteil(wert: number | null, maximum: number): number | null {
  if (wert === null) {
    return null;
  }
  return maximum > 0 ? wert / maximum : 0;
}

/** Ein eigener 0-100-Balken je Team (M2): für nicht-komplementäre Prozentwerte,
 * die keinen geteilten Anteil suggerieren dürfen. Heim gefüllt in Akzent,
 * Auswärts offen mit Stroke — dieselbe Team-Optik wie der geteilte Balken. Rein
 * dekorativ: die Werte stehen als Text darüber, die Zugänglichkeit trägt die
 * Zeile plus sr-only-Tabelle. */
function ProzentBalken({
  wert,
  variante,
}: {
  wert: number | null;
  variante: "heim" | "auswaerts";
}) {
  const breite = wert === null ? 0 : Math.max(0, Math.min(100, wert));
  return (
    <div className="h-[6px] w-full overflow-hidden rounded-full bg-hairline">
      <div
        className="h-full rounded-full"
        style={{
          width: `${breite}%`,
          backgroundColor:
            variante === "heim" ? CHART_FARBEN.accent : "transparent",
          border:
            variante === "auswaerts"
              ? `1.5px solid ${CHART_FARBEN.textPrimary}`
              : undefined,
        }}
      />
    </div>
  );
}

function KategorieZeile({
  kategorie,
  heimName,
  auswaertsName,
}: {
  kategorie: BalkenKategorie;
  heimName: string;
  auswaertsName: string;
}) {
  const istProzent = kategorie.einheit === "%";
  // Prozent-Kategorien skalieren gegen die feste 100er-Skala (55 % ist nie
  // ein voller Balken); Zähl-Kategorien weiter gegen das Zeilen-Maximum.
  const maximum = istProzent
    ? 100
    : Math.max(kategorie.heim ?? 0, kategorie.auswaerts ?? 0);
  // Ein Prozent-Paar ist nur dann ein echter Anteil (geteilter Balken), wenn
  // beide Seiten zusammen 100 kacheln (Ballbesitz, Zweikampf-Quoten). Nicht-
  // komplementäre Prozente (Dribbling-/Tackling-Erfolgsquote) summieren sich
  // nicht zu 100 und dürfen keinen Anteil suggerieren — sie bekommen je Team
  // einen eigenen 0-100-Balken (M2). Aus den Werten abgeleitet (kein Config-
  // Flag): pro Spiel ehrlich, statt einer statischen Annahme je Kategorie.
  const komplementaer =
    istProzent &&
    kategorie.heim !== null &&
    kategorie.auswaerts !== null &&
    Math.abs(kategorie.heim + kategorie.auswaerts - 100) <= 1;
  const getrennteBalken = istProzent && !komplementaer;
  const heimText = formatWert(
    kategorie.heim,
    kategorie.einheit,
    kategorie.nachkommastellen
  );
  const auswaertsText = formatWert(
    kategorie.auswaerts,
    kategorie.einheit,
    kategorie.nachkommastellen
  );
  const heimAnteil = anteil(kategorie.heim, maximum);
  const daten = [
    {
      name: kategorie.label,
      // Heim wächst von der Mittelachse nach links (negatives Vorzeichen),
      // Auswärts nach rechts; null bleibt null und rendert keinen Balken.
      heim: heimAnteil === null ? null : -heimAnteil,
      auswaerts: anteil(kategorie.auswaerts, maximum),
    },
  ];
  return (
    <FokusTooltip
      ariaLabel={`${kategorie.label}: ${heimName} ${heimText}, ${auswaertsName} ${auswaertsText}`}
      tooltip={
        <span className="flex flex-col gap-s1">
          <span className="font-medium">{kategorie.label}</span>
          <span>
            {heimName}: <span className="num">{heimText}</span>
          </span>
          <span>
            {auswaertsName}: <span className="num">{auswaertsText}</span>
          </span>
          <span className="text-text-muted">Quelle: {kategorie.quelle}</span>
        </span>
      }
      className="rounded-sm py-s2"
    >
      <div className="grid grid-cols-[1fr_auto_1fr] items-baseline gap-s4">
        <span className="num text-body font-medium text-text-primary">
          {heimText}
        </span>
        <span className="text-meta text-text-secondary">{kategorie.label}</span>
        <span className="num text-right text-body font-medium text-text-primary">
          {auswaertsText}
        </span>
      </div>
      <div className="mt-s1">
        {getrennteBalken ? (
          <div aria-hidden className="flex flex-col gap-s1">
            <ProzentBalken wert={kategorie.heim} variante="heim" />
            <ProzentBalken wert={kategorie.auswaerts} variante="auswaerts" />
          </div>
        ) : (
          <BarChart
            width="100%"
            height={14}
            data={daten}
            layout="vertical"
            stackOffset="sign"
            margin={{ top: 0, right: 0, bottom: 0, left: 0 }}
            // Eigene fokussierbare Zeile plus sr-only-Tabelle übernehmen die
            // Zugänglichkeit: kein zweiter Tab-Stopp je Mini-Chart.
            accessibilityLayer={false}
          >
            <XAxis type="number" domain={[-1, 1]} hide />
            <YAxis type="category" dataKey="name" hide />
            <ReferenceLine x={0} stroke={CHART_FARBEN.hairlineStrong} />
            <Bar
              dataKey="heim"
              stackId="zeile"
              fill={CHART_FARBEN.accent}
              radius={[2, 0, 0, 2]}
              minPointSize={2}
              isAnimationActive={false}
            />
            <Bar
              dataKey="auswaerts"
              stackId="zeile"
              fill="transparent"
              stroke={CHART_FARBEN.textPrimary}
              strokeWidth={1.5}
              radius={[0, 2, 2, 0]}
              minPointSize={2}
              isAnimationActive={false}
            />
          </BarChart>
        )}
      </div>
    </FokusTooltip>
  );
}

/**
 * Zweiseitige Balken-Gegenüberstellung Heim/Auswärts: je Kategorie eine
 * Zeile mit sichtbaren Werten (Zweikanal-Regel), Heim gefüllt in Akzent,
 * Auswärts offen mit Stroke in text-primary, Teamnamen-Legende, Datenbasis-
 * und Quellenangabe, tastatur-erreichbare Tooltips und sr-only-Datentabelle.
 */
export function BalkenVergleich({
  heimName,
  auswaertsName,
  kategorien,
  ariaLabel,
  datenbasis,
  quelle,
  statsbombAttribution,
}: {
  heimName: string;
  auswaertsName: string;
  kategorien: BalkenKategorie[];
  /** Kernaussage des Charts für assistive Technologien. */
  ariaLabel: string;
  datenbasis: string;
  quelle: string;
  statsbombAttribution?: boolean;
}) {
  return (
    <ChartRahmen
      ariaLabel={ariaLabel}
      legende={<TeamLegende heimName={heimName} auswaertsName={auswaertsName} />}
      datenbasis={datenbasis}
      quelle={quelle}
      statsbombAttribution={statsbombAttribution}
      tabelle={{
        beschreibung: ariaLabel,
        spalten: ["Kategorie", heimName, auswaertsName, "Quelle"],
        zeilen: kategorien.map((kategorie) => [
          kategorie.label,
          formatWert(kategorie.heim, kategorie.einheit, kategorie.nachkommastellen),
          formatWert(
            kategorie.auswaerts,
            kategorie.einheit,
            kategorie.nachkommastellen
          ),
          kategorie.quelle,
        ]),
      }}
    >
      <div className="flex flex-col gap-s3">
        {kategorien.map((kategorie) => (
          <KategorieZeile
            key={kategorie.key}
            kategorie={kategorie}
            heimName={heimName}
            auswaertsName={auswaertsName}
          />
        ))}
      </div>
    </ChartRahmen>
  );
}
