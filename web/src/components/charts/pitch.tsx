"use client";

import Link from "next/link";
import { ArrowLeftRight, RectangleVertical } from "lucide-react";
import { useState, type CSSProperties, type ReactNode } from "react";
import { scaleLinear } from "d3-scale";

import { cn } from "@/lib/utils";
import { SpielerFoto } from "@/components/spielerfoto";

import {
  ChartRahmen,
  ChartTooltipPanel,
  TeamLegende,
  type DatentabelleZeile,
} from "./chart-basis";

/*
 * Pitch (Story 2.5): wiederverwendbare Spielfeld-Grafik über D3-Scales.
 * d3-scale wird ausschließlich hier (unter web/src/components/charts/)
 * importiert — Feature-Code nutzt nur diesen Wrapper (Konvention der
 * Chart-Basisschicht, siehe chart-basis.tsx).
 *
 * Koordinaten kommen fertig aus dem Snapshot (kanonisches Pitch-System
 * AR-14: 105 x 68 Meter, Ursprung unten links, match-absolut): die Grafik
 * rechnet nichts um, sie projiziert nur Meter auf Prozent der Fläche.
 * Spieler ohne Koordinate (x/y null) rendern in einer Restreihe unter dem
 * Feld — nie an erfundener Position.
 */

/** Minute im Tupel-Format der Quelle (45+2): minuteAdded null heißt keine
 * Nachspielzeit, minute null heißt unbekannt (nie 0, AR-17). */
export type PitchMinute = { minute: number | null; minuteAdded: number | null };

/** Eine Karte am Spieler-Marker (Story 10.4), zweikanalig über Icon-Farbe und
 * aria-Text mit Minute. */
export type PitchKarte = {
  typ: "gelb" | "rot" | "gelbrot";
  minute: number | null;
  minuteAdded: number | null;
};

/** Ein Startelf-Spieler auf dem Feld; Koordinaten in Metern (105 x 68).
 * ``fotoId`` ist die Sofascore-Spieler-ID fürs Hotlink-Foto (null: Initialen),
 * ``karten`` und ``ausMinute`` speisen die Marker-Icons (Story 10.4). */
export type PitchSpieler = {
  playerId: number | null;
  name: string | null;
  nummer: number | null;
  kapitaen: boolean;
  positionLabel: string | null;
  x: number | null;
  y: number | null;
  fotoId?: number | null;
  karten?: PitchKarte[];
  ausMinute?: PitchMinute | null;
};

const KARTEN_LABEL: Record<PitchKarte["typ"], string> = {
  gelb: "Gelbe Karte",
  rot: "Rote Karte",
  gelbrot: "Gelb-Rote Karte",
};

// Kartenfarbe als zweiter Kanal neben dem Text (Muster aus details-tab.tsx):
// gelb/gelbrot auf r-mid (Goldton), rot auf r-bad, nie Farbe allein.
const KARTEN_ICON_CLASS: Record<PitchKarte["typ"], string> = {
  gelb: "fill-r-mid text-r-mid",
  rot: "fill-r-bad text-r-bad",
  gelbrot: "fill-r-mid text-r-bad",
};

/** Minute im Format "45+2" (mit Nachspielzeit) bzw. "45"; "?" bei unbekannt. */
function minuteText(m: PitchMinute): string {
  if (m.minute === null) {
    return "?";
  }
  return m.minuteAdded !== null ? `${m.minute}+${m.minuteAdded}` : `${m.minute}`;
}

// Kanonische Feldmaße (AR-14): 105 x 68 m, Ursprung unten links.
export const PITCH_LAENGE_M = 105;
export const PITCH_BREITE_M = 68;

// D3-Scales: Meter -> Prozent der Spielfeld-Fläche. Die y-Achse ist
// invertiert (Snapshot-Ursprung unten links, CSS-Ursprung oben links).
// clamp: Werte außerhalb des kanonischen Bereichs (egal welcher Aufrufer)
// bleiben auf der Fläche statt aus der Grafik zu laufen.
const xScale = scaleLinear([0, PITCH_LAENGE_M], [0, 100]).clamp(true);
const yScale = scaleLinear([0, PITCH_BREITE_M], [100, 0]).clamp(true);

// Projektion Meter -> Prozent für Marker-Positionierung. Replay und Heatmap
// nutzen ausschließlich diese Wrapper, damit d3 auf die Chart-Schicht
// beschränkt bleibt (Konvention chart-basis.tsx). left = x, top = y.
export function pitchLeftProzent(xMeter: number): number {
  return xScale(xMeter);
}
export function pitchTopProzent(yMeter: number): number {
  return yScale(yMeter);
}

function spielerAnzeigeName(spieler: PitchSpieler): string {
  if (spieler.name) {
    return spieler.name;
  }
  return spieler.playerId !== null
    ? `Spieler ${spieler.playerId}`
    : "Unbekannt";
}

function markerLabel(spieler: PitchSpieler, teamName: string): string {
  const teile = [spielerAnzeigeName(spieler)];
  if (spieler.positionLabel) {
    teile.push(spieler.positionLabel);
  }
  if (spieler.nummer !== null) {
    teile.push(`Nummer ${spieler.nummer}`);
  }
  if (spieler.kapitaen) {
    teile.push("Kapitän");
  }
  // Karten- und Wechsel-Info als zweiter Kanal im aria-Text (nie Farbe/Icon
  // allein), Minute im Tupel-Format 45+2 (Story 10.4).
  for (const karte of spieler.karten ?? []) {
    teile.push(`${KARTEN_LABEL[karte.typ]} in Minute ${minuteText(karte)}`);
  }
  if (spieler.ausMinute) {
    teile.push(`ausgewechselt in Minute ${minuteText(spieler.ausMinute)}`);
  }
  return `${teile.join(", ")} (${teamName})`;
}

/**
 * Spieler-Marker: Kreis mit Rückennummer (die einzige Kreis-Ausnahme der
 * Designsprache, num-Utility), Heim gefüllt in Akzent, Auswärts offen mit
 * Stroke — nie Team-Farben. Mit kanonischer player_id ist der Marker ein
 * Link auf /spieler/{player_id}; der Tooltip (Name, Position) öffnet bei
 * Fokus UND Hover (nie hover-only), Escape schließt ihn (WCAG 1.4.13).
 */
function SpielerMarker({
  spieler,
  heim,
  teamName,
  style,
  className,
}: {
  spieler: PitchSpieler;
  heim: boolean;
  teamName: string;
  style?: CSSProperties;
  className?: string;
}) {
  const [offen, setOffen] = useState(false);
  const label = markerLabel(spieler, teamName);
  const karten = spieler.karten ?? [];
  // Nummer-Kreis in Team-Optik (Heim gefüllt Akzent, Auswärts offen mit
  // Stroke, nie Team-Farben). Mit Foto (Story 10.4) wird der Kreis das Foto,
  // die Nummer bleibt als kleines Badge erhalten (Identität nie verloren).
  const kreis = (
    <span
      aria-hidden
      className={cn(
        "num flex size-6 items-center justify-center rounded-full text-[11px] font-medium leading-none",
        heim
          ? "bg-accent text-white"
          : "border-[1.5px] border-text-primary bg-surface-2 text-text-primary"
      )}
    >
      {spieler.nummer ?? "–"}
    </span>
  );
  const basis =
    spieler.fotoId != null ? (
      <span className="relative inline-flex">
        {/* Dekorativ im Marker (aria-hidden): der Anker trägt Name/Info per
            aria-label. Echter Name (nullable) statt Synthese "Spieler 123":
            fehlt er, zeigt der Fallback "?" statt "S1" (N2). */}
        <SpielerFoto
          fotoId={spieler.fotoId}
          name={spieler.name}
          groesse={24}
          className={heim ? "border-accent" : "border-text-primary"}
          dekorativ
        />
        {spieler.nummer !== null ? (
          <span
            aria-hidden
            className="num absolute -bottom-1 -right-1 flex min-w-[13px] items-center justify-center rounded-full border border-surface-1 bg-surface-2 px-[2px] text-[8px] font-medium leading-none text-text-primary"
          >
            {spieler.nummer}
          </span>
        ) : null}
      </span>
    ) : (
      kreis
    );
  const inhalt = (
    <>
      {basis}
      {/* Rating-Chip-Slot (Epic 4): die Position am Marker ist vorgesehen
          und bleibt bis dahin leer — Epic 4 füllt sie ohne UI-Umbau. */}
      <span data-slot="rating-chip" aria-hidden className="absolute -right-s2 -top-s2" />
      {/* Karten am Marker (Story 10.4), oben rechts, Farbe als zweiter Kanal
          zum aria-Text im Marker-Label. */}
      {karten.length > 0 ? (
        <span
          aria-hidden
          className="absolute -top-1.5 right-0 flex translate-x-1/2 gap-[1px]"
        >
          {karten.map((karte, index) => (
            <RectangleVertical
              key={index}
              className={cn("size-3", KARTEN_ICON_CLASS[karte.typ])}
            />
          ))}
        </span>
      ) : null}
      {/* Auswechsel-Icon am Marker (Story 10.4), oben links. */}
      {spieler.ausMinute ? (
        <span
          aria-hidden
          className="absolute -top-1.5 left-0 flex -translate-x-1/2 items-center rounded-full bg-surface-1 text-text-secondary"
        >
          <ArrowLeftRight className="size-3" />
        </span>
      ) : null}
      {offen ? (
        <span
          aria-hidden
          className="absolute bottom-full left-1/2 z-10 mb-s2 flex w-40 -translate-x-1/2 justify-center"
        >
          <ChartTooltipPanel className="max-w-[10rem] break-words text-center">
            <span className="flex flex-col gap-s1">
              <span className="font-medium">{spielerAnzeigeName(spieler)}</span>
              {spieler.positionLabel ? (
                <span className="text-text-secondary">{spieler.positionLabel}</span>
              ) : null}
              {spieler.kapitaen ? (
                <span className="text-text-muted">Kapitän</span>
              ) : null}
              {karten.map((karte, index) => (
                <span key={index} className="text-text-secondary">
                  {KARTEN_LABEL[karte.typ]} · {minuteText(karte)}&apos;
                </span>
              ))}
              {spieler.ausMinute ? (
                <span className="text-text-secondary">
                  Ausgewechselt · {minuteText(spieler.ausMinute)}&apos;
                </span>
              ) : null}
            </span>
          </ChartTooltipPanel>
        </span>
      ) : null}
    </>
  );
  const geteilt = {
    "aria-label": label,
    style,
    className: cn("relative inline-flex", className),
    onFocus: () => setOffen(true),
    onBlur: () => setOffen(false),
    onMouseEnter: () => setOffen(true),
    onMouseLeave: () => setOffen(false),
    onKeyDown: (event: { key: string }) => {
      if (event.key === "Escape") {
        setOffen(false);
      }
    },
  };
  if (spieler.playerId === null) {
    // Ohne kanonische ID kein Link (AR-5: nie falsch verlinken) — der
    // Marker bleibt per Tastatur fokussierbar für den Tooltip; role="img"
    // macht das aria-Label für Screenreader verlässlich lesbar.
    return (
      <span role="img" tabIndex={0} {...geteilt}>
        {inhalt}
      </span>
    );
  }
  return (
    <Link href={`/spieler/${spieler.playerId}`} {...geteilt}>
      {inhalt}
    </Link>
  );
}

/** Spielfeldlinien in pitch-line-Token: Außenlinien, Mittellinie,
 * Mittelkreis, Strafräume — Maße in Metern des viewBox-Systems. */
function Spielfeldlinien() {
  return (
    <svg
      aria-hidden
      viewBox="0 0 105 68"
      preserveAspectRatio="none"
      className="absolute inset-0 size-full"
    >
      <g
        fill="none"
        stroke="var(--color-pitch-line)"
        strokeWidth={1.5}
        vectorEffect="non-scaling-stroke"
      >
        <rect x={0.5} y={0.5} width={104} height={67} vectorEffect="non-scaling-stroke" />
        <line x1={52.5} y1={0.5} x2={52.5} y2={67.5} vectorEffect="non-scaling-stroke" />
        <circle cx={52.5} cy={34} r={9.15} vectorEffect="non-scaling-stroke" />
        {/* Strafräume: 16,5 m tief, 40,32 m breit. */}
        <rect x={0.5} y={13.84} width={16.5} height={40.32} vectorEffect="non-scaling-stroke" />
        <rect x={88} y={13.84} width={16.5} height={40.32} vectorEffect="non-scaling-stroke" />
      </g>
    </svg>
  );
}

/**
 * Wiederverwendbare Spielfeld-Fläche (Story 8.4): die aspect-Box in
 * pitch-Token plus die Spielfeldlinien, ohne Marker oder ChartRahmen. Replay
 * und Heatmap legen ihre eigenen Marker bzw. ihr Canvas als ``children`` in
 * absolut positionierten Kindern darüber und projizieren über
 * ``pitchLeftProzent``/``pitchTopProzent``. ``Pitch`` baut selbst darauf auf.
 */
export function PitchFlaeche({
  children,
  className,
}: {
  children?: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "relative aspect-[105/68] w-full overflow-visible rounded-md bg-pitch",
        className
      )}
    >
      <Spielfeldlinien />
      {children}
    </div>
  );
}

/** Restreihe: Startelf-Spieler ohne ableitbare Koordinate stehen unter dem
 * Feld statt an erfundener Position (NULL heißt unbekannt). */
function Restreihe({
  spieler,
  heim,
  teamName,
}: {
  spieler: PitchSpieler[];
  heim: boolean;
  teamName: string;
}) {
  if (spieler.length === 0) {
    return null;
  }
  return (
    <div className="flex flex-wrap items-center gap-s3">
      <span className="text-meta text-text-muted">
        Ohne Position auf der Grafik ({teamName}):
      </span>
      {spieler.map((eintrag, index) => (
        <SpielerMarker
          key={eintrag.playerId ?? `rest-${index}`}
          spieler={eintrag}
          heim={heim}
          teamName={teamName}
        />
      ))}
    </div>
  );
}

/**
 * Wiederverwendbare Spielfeld-Grafik (Story 2.5): Fläche und Linien in
 * pitch-/pitch-line-Token, viewBox proportional zu 105 x 68, Marker beider
 * Startelfen (Heim gefüllt in Akzent, Auswärts offen mit Stroke,
 * Teamnamen-Legende, nie Team-Farben). ChartRahmen-Pflichten (aria-Label,
 * sr-only-Datentabelle mit allen Spielern, Datenbasis-Zeile) inklusive.
 */
export function Pitch({
  heimName,
  auswaertsName,
  startelfHeim,
  startelfAuswaerts,
  angriffsrichtungHeim,
  legendeZusatz,
  ariaLabel,
  datenbasis,
  quelle,
}: {
  heimName: string;
  auswaertsName: string;
  startelfHeim: PitchSpieler[];
  startelfAuswaerts: PitchSpieler[];
  /** Angriffsrichtung des Heimteams aus dem Snapshot ("rechts"/"links"),
   * null heißt unbekannt — die Grafik rechnet nichts um. */
  angriffsrichtungHeim: "rechts" | "links" | null;
  /** Optionale Zusatzzeile unter der Legende (z. B. Formationen). */
  legendeZusatz?: ReactNode;
  ariaLabel: string;
  datenbasis: string;
  quelle: string;
}) {
  const platziert = (liste: PitchSpieler[]) =>
    liste.filter((s) => s.x !== null && s.y !== null);
  const rest = (liste: PitchSpieler[]) =>
    liste.filter((s) => s.x === null || s.y === null);

  const tabellenZeilen: DatentabelleZeile[] = [
    ...startelfHeim.map((s): DatentabelleZeile => [
      spielerAnzeigeName(s),
      heimName,
      s.nummer,
      s.positionLabel,
      s.kapitaen ? "Kapitän" : null,
    ]),
    ...startelfAuswaerts.map((s): DatentabelleZeile => [
      spielerAnzeigeName(s),
      auswaertsName,
      s.nummer,
      s.positionLabel,
      s.kapitaen ? "Kapitän" : null,
    ]),
  ];

  return (
    <ChartRahmen
      ariaLabel={ariaLabel}
      legende={
        <div className="flex flex-col gap-s2">
          <TeamLegende heimName={heimName} auswaertsName={auswaertsName} />
          {angriffsrichtungHeim ? (
            <p className="text-meta text-text-muted">
              {heimName} greift nach {angriffsrichtungHeim} an.
            </p>
          ) : null}
          {legendeZusatz}
        </div>
      }
      datenbasis={datenbasis}
      quelle={quelle}
      tabelle={{
        beschreibung: ariaLabel,
        spalten: ["Spieler", "Team", "Nummer", "Position", "Kapitän"],
        zeilen: tabellenZeilen,
      }}
    >
      <div className="flex flex-col gap-s4">
        {/* Breiten-Deckel (Story 10.4, UX-DR18): unter der Arbeitsbreite von
            ~1280px, gedeckelt auf 64rem (1024px) und zentriert. Bei 64rem ist
            das Feld im Verhältnis 105:68 rund 663px hoch — gut lesbar statt der
            früheren >1000px auf breiten Viewports. Unter 1024px greift w-full,
            das Feld bleibt einspaltig. Das Skeleton trägt denselben Deckel in
            derselben Geometrie (kein Layout-Sprung). */}
        <PitchFlaeche className="mx-auto max-w-[64rem]">
          {platziert(startelfHeim).map((spieler, index) => (
            <SpielerMarker
              key={spieler.playerId ?? `heim-${index}`}
              spieler={spieler}
              heim
              teamName={heimName}
              className="absolute -translate-x-1/2 -translate-y-1/2"
              style={{
                left: `${xScale(spieler.x as number)}%`,
                top: `${yScale(spieler.y as number)}%`,
              }}
            />
          ))}
          {platziert(startelfAuswaerts).map((spieler, index) => (
            <SpielerMarker
              key={spieler.playerId ?? `gast-${index}`}
              spieler={spieler}
              heim={false}
              teamName={auswaertsName}
              className="absolute -translate-x-1/2 -translate-y-1/2"
              style={{
                left: `${xScale(spieler.x as number)}%`,
                top: `${yScale(spieler.y as number)}%`,
              }}
            />
          ))}
        </PitchFlaeche>
        <Restreihe spieler={rest(startelfHeim)} heim teamName={heimName} />
        <Restreihe
          spieler={rest(startelfAuswaerts)}
          heim={false}
          teamName={auswaertsName}
        />
      </div>
    </ChartRahmen>
  );
}
