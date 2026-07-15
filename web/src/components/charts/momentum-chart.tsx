"use client";

import {
  Bar,
  BarChart,
  Cell,
  ReferenceLine,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { CircleDot, Goal, RectangleVertical } from "lucide-react";
import type { ComponentType, ReactNode } from "react";

import {
  CHART_FARBEN,
  CHART_TICK_STIL,
  ChartRahmen,
  ChartTooltipPanel,
  formatWert,
} from "./chart-basis";
import { cn } from "@/lib/utils";

/*
 * MomentumChart (Story 2.4/10.3): Druckverlauf -100..100 um die Nullachse als
 * Minuten-Balken (Sofascore-Stil). Tor-, Elfmeter- und Karten-Marker liegen in
 * eigenen Spuren über (Tore) und unter (Karten) der Fläche, zweikanalig
 * (lucide-Icon plus Spur-Position plus Tooltip-/Tabellen-Text, Farbe nie der
 * einzige Träger). recharts wird nur hier (unter web/src/components/charts/)
 * importiert — Feature-Code nutzt ausschließlich diesen Wrapper.
 */

export type TorArt = "regular" | "elfmeter" | "eigentor";

export type MomentumChartPunkt = {
  minute: number;
  wert: number;
};

export type MomentumTorMarker = {
  minute: number;
  heim: boolean | null;
  spielerName: string | null;
  torArt: TorArt | null;
};

export type MomentumKarteMarker = {
  minute: number;
  heim: boolean | null;
  kartenTyp: "gelb" | "rot" | "gelbrot" | null;
  spielerName: string | null;
};

const TOR_ART_LABEL: Record<TorArt, string> = {
  regular: "Tor",
  elfmeter: "Elfmetertor",
  eigentor: "Eigentor",
};

const TOR_ART_ICON: Record<TorArt, ComponentType<{ className?: string }>> = {
  regular: Goal,
  elfmeter: CircleDot,
  eigentor: Goal,
};

const KARTEN_LABEL: Record<string, string> = {
  gelb: "Gelbe Karte",
  rot: "Rote Karte",
  gelbrot: "Gelb-Rote Karte",
};

// Kartenfarbe als zweiter Kanal neben Icon und Text (Zweikanal-Regel).
const KARTEN_ICON_CLASS: Record<string, string> = {
  gelb: "fill-r-mid text-r-mid",
  rot: "fill-r-bad text-r-bad",
  gelbrot: "fill-r-mid text-r-bad",
};

function teamName(
  heim: boolean | null,
  heimName: string,
  auswaertsName: string
): string {
  return heim === true ? heimName : heim === false ? auswaertsName : "unbekannt";
}

function torLabel(
  tor: MomentumTorMarker,
  heimName: string,
  auswaertsName: string
): string {
  const art = TOR_ART_LABEL[tor.torArt ?? "regular"];
  return `${art} ${tor.spielerName ?? "unbekannter Schütze"} (${teamName(
    tor.heim,
    heimName,
    auswaertsName
  )}), Minute ${tor.minute}`;
}

function karteLabel(
  karte: MomentumKarteMarker,
  heimName: string,
  auswaertsName: string
): string {
  const art = karte.kartenTyp ? KARTEN_LABEL[karte.kartenTyp] : "Karte";
  return `${art} ${karte.spielerName ?? "unbekannt"} (${teamName(
    karte.heim,
    heimName,
    auswaertsName
  )}), Minute ${karte.minute}`;
}

/**
 * Eine Marker-Spur über oder unter der Chart-Fläche: absolut positionierte
 * Icons an der Minuten-Position, deckungsgleich mit dem Plotbereich (linker
 * Einzug = YAxis-Breite). Farbe trägt nie allein — jedes Icon hat sr-only-Text.
 */
function MarkerSpur({
  children,
  ariaLabel,
}: {
  children: ReactNode;
  ariaLabel: string;
}) {
  return (
    <div
      aria-label={ariaLabel}
      // Deckt den Plotbereich: YAxis-Breite 40 links, margin.right 8 rechts.
      className="relative h-5"
      style={{ marginLeft: 40, marginRight: 8 }}
    >
      {children}
    </div>
  );
}

/**
 * Momentum-Verlauf als Minuten-Balken um die Nullachse (Zweikanal: oben Heim
 * gefüllt in Akzent, unten Auswärts in text-muted, plus Teamnamen-Label),
 * Tor-/Elfmeter-Marker in der Spur über der Fläche, Karten-Marker in der Spur
 * darunter, Tooltip per Tastatur, Rahmen mit Datenbasis-Zeile und
 * sr-only-Datentabelle.
 */
export function MomentumChart({
  punkte,
  tore,
  karten,
  heimName,
  auswaertsName,
  hoehe = 280,
  ariaLabel,
  datenbasis,
  quelle,
}: {
  punkte: MomentumChartPunkt[];
  tore: MomentumTorMarker[];
  karten: MomentumKarteMarker[];
  heimName: string;
  auswaertsName: string;
  hoehe?: number;
  /** Kernaussage des Charts für assistive Technologien. */
  ariaLabel: string;
  datenbasis: string;
  quelle: string;
}) {
  const maxMinute = punkte.reduce((max, p) => Math.max(max, p.minute), 0);
  const punktMinuten = punkte.map((p) => p.minute);
  // Nur Ticks, die als Balken-Minute existieren.
  const minuten = new Set(punktMinuten);
  const ticks = [15, 30, 45, 60, 75, 90].filter(
    (tick) => tick <= Math.max(90, maxMinute) && minuten.has(tick)
  );
  // Jeder Marker wird dem nächsten Balken-Slot zugeordnet (kategorialer Index,
  // deckungsgleich mit der kategorialen Balken-Achse). Marker-Position,
  // Tooltip und Datentabelle nutzen dieselbe Zuordnung, damit Icon und Balken
  // bei nicht-äquidistanten Minuten (45.5, 90.5, Lücken) nicht auseinander-
  // driften und Tooltip und Tabelle nie doppeln oder auseinanderlaufen (M1/M5).
  function naechsterSlot(minute: number): number {
    let besterIndex = 0;
    let besteDistanz = Infinity;
    for (let i = 0; i < punktMinuten.length; i++) {
      const distanz = Math.abs(punktMinuten[i] - minute);
      if (distanz < besteDistanz) {
        besteDistanz = distanz;
        besterIndex = i;
      }
    }
    return besterIndex;
  }
  /** Horizontale Position (Prozent) des Balken-Slot-Mittelpunkts. */
  function slotPct(slot: number): number {
    if (punkte.length === 0) {
      return 0;
    }
    return ((slot + 0.5) / punkte.length) * 100;
  }
  const torSlots = tore.map((tor) => naechsterSlot(tor.minute));
  const karteSlots = karten.map((karte) => naechsterSlot(karte.minute));
  // Tooltip-Zuordnung je Balken-Minute (kollidierende Ereignisse im selben
  // Slot überschreiben sich nicht).
  const torMinuten = new Map<number, MomentumTorMarker[]>();
  tore.forEach((tor, index) => {
    const barMinute = punktMinuten[torSlots[index]];
    if (barMinute === undefined) {
      return;
    }
    const liste = torMinuten.get(barMinute);
    if (liste) liste.push(tor);
    else torMinuten.set(barMinute, [tor]);
  });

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
        spalten: ["Spielminute", "Momentum (positiv = Heim)", "Tore", "Karten"],
        zeilen: punkte.map((punkt, punktIndex) => {
          const toreAmPunkt = tore.filter(
            (_, index) => torSlots[index] === punktIndex
          );
          const kartenAmPunkt = karten.filter(
            (_, index) => karteSlots[index] === punktIndex
          );
          return [
            String(punkt.minute),
            formatWert(punkt.wert),
            toreAmPunkt.length
              ? toreAmPunkt.map((t) => torLabel(t, heimName, auswaertsName)).join("; ")
              : null,
            kartenAmPunkt.length
              ? kartenAmPunkt
                  .map((k) => karteLabel(k, heimName, auswaertsName))
                  .join("; ")
              : null,
          ];
        }),
      }}
    >
      {/* Tor-/Elfmeter-Spur über der Fläche. */}
      <MarkerSpur ariaLabel="Tor-Marker">
        {tore.map((tor, index) => {
          const Icon = TOR_ART_ICON[tor.torArt ?? "regular"];
          return (
            <span
              key={`tor-${index}-${tor.minute}`}
              tabIndex={0}
              role="img"
              aria-label={torLabel(tor, heimName, auswaertsName)}
              title={torLabel(tor, heimName, auswaertsName)}
              className="absolute bottom-0 flex -translate-x-1/2 items-center gap-px rounded-xs focus:outline-2 focus:outline-accent"
              style={{ left: `${slotPct(torSlots[index])}%` }}
            >
              <Icon
                className={cn(
                  "size-4",
                  // Heim gefüllt in Akzent, Auswärts in text-muted (Team-Kanal).
                  tor.heim === true ? "text-accent" : "text-text-muted"
                )}
              />
              {tor.torArt && tor.torArt !== "regular" ? (
                <span
                  aria-hidden
                  className="num text-[9px] font-medium leading-none text-text-secondary"
                >
                  {tor.torArt === "elfmeter" ? "11m" : "ET"}
                </span>
              ) : null}
            </span>
          );
        })}
      </MarkerSpur>

      <div className="relative">
        <span
          aria-hidden
          className="pointer-events-none absolute left-[44px] top-0 z-10 text-meta text-text-muted"
        >
          {heimName}
        </span>
        <span
          aria-hidden
          className="pointer-events-none absolute bottom-s7 left-[44px] z-10 text-meta text-text-muted"
        >
          {auswaertsName}
        </span>
        <BarChart
          width="100%"
          height={hoehe}
          data={punkte}
          barCategoryGap={1}
          margin={{ top: 6, right: 8, bottom: 4, left: 0 }}
        >
          <XAxis
            dataKey="minute"
            ticks={ticks}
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
            cursor={{ fill: CHART_FARBEN.hairline }}
            allowEscapeViewBox={{ x: false, y: true }}
            wrapperStyle={{ zIndex: 20 }}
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
                            {torLabel(tor, heimName, auswaertsName)}
                          </span>
                        ))
                      : null}
                  </span>
                </ChartTooltipPanel>
              );
            }}
          />
          <Bar dataKey="wert" name="Momentum" isAnimationActive={false}>
            {punkte.map((punkt) => (
              <Cell
                key={punkt.minute}
                fill={
                  punkt.wert >= 0 ? CHART_FARBEN.accent : CHART_FARBEN.textMuted
                }
              />
            ))}
          </Bar>
        </BarChart>
      </div>

      {/* Karten-Spur unter der Fläche (Karten erstmals im Graphen). */}
      <MarkerSpur ariaLabel="Karten-Marker">
        {karten.map((karte, index) => (
          <span
            key={`karte-${index}-${karte.minute}`}
            tabIndex={0}
            role="img"
            aria-label={karteLabel(karte, heimName, auswaertsName)}
            title={karteLabel(karte, heimName, auswaertsName)}
            className="absolute top-0 flex -translate-x-1/2 items-center rounded-xs focus:outline-2 focus:outline-accent"
            style={{ left: `${slotPct(karteSlots[index])}%` }}
          >
            <RectangleVertical
              className={cn(
                "size-4",
                karte.kartenTyp
                  ? KARTEN_ICON_CLASS[karte.kartenTyp]
                  : "text-text-secondary"
              )}
            />
          </span>
        ))}
      </MarkerSpur>
    </ChartRahmen>
  );
}
