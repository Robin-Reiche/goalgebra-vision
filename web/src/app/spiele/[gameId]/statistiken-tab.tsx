"use client";

import { useState } from "react";

import {
  BalkenVergleich,
  type BalkenKategorie,
} from "@/components/charts/balken-vergleich";
import { EmptyState } from "@/components/empty-state";
import { cn } from "@/lib/utils";
import type {
  GameDetailData,
  StatsKategorie,
  StatsPeriode,
  StatsPeriodeName,
} from "@/lib/api/use-games";

const PERIODEN_LABELS: Record<StatsPeriodeName, string> = {
  gesamt: "Gesamt",
  "1hz": "1. Halbzeit",
  "2hz": "2. Halbzeit",
};

/**
 * Perioden-Filter-Chips nach dem status-filter.tsx-Muster (aria-pressed,
 * rounded-full, sofort wirksam), aber Einfachauswahl: genau eine Periode
 * ist aktiv. Nur vorhandene Perioden erscheinen als Option — bei nur
 * Gesamtwerten steht hier ein einzelner aktiver "Gesamt"-Chip.
 */
function PeriodenFilter({
  perioden,
  auswahl,
  onWechsel,
}: {
  perioden: StatsPeriode[];
  auswahl: StatsPeriodeName;
  onWechsel: (periode: StatsPeriodeName) => void;
}) {
  return (
    <div
      role="group"
      aria-label="Statistiken nach Periode filtern"
      className="flex flex-wrap gap-s3"
    >
      {perioden.map((periode) => {
        const aktiv = periode.periode === auswahl;
        return (
          <button
            key={periode.periode}
            type="button"
            aria-pressed={aktiv}
            onClick={() => onWechsel(periode.periode)}
            className={cn(
              "rounded-full border px-s5 py-s1 text-meta transition-colors duration-fast",
              aktiv
                ? "border-accent bg-accent/15 font-medium text-accent-text"
                : "border-hairline-strong text-text-secondary hover:text-text-primary"
            )}
          >
            {PERIODEN_LABELS[periode.periode]}
          </button>
        );
      })}
    </div>
  );
}

function alsBalkenKategorie(kategorie: StatsKategorie): BalkenKategorie {
  return {
    key: kategorie.kategorie,
    label: kategorie.label,
    heim: kategorie.heim ?? null,
    auswaerts: kategorie.auswaerts ?? null,
    // Einheit und Nachkommastellen kommen seit Story 10.4 aus der API
    // (meta.parameters-getrieben), nicht mehr aus einer Frontend-Konstante.
    einheit: kategorie.einheit ?? undefined,
    nachkommastellen: kategorie.nachkommastellen ?? undefined,
    quelle: kategorie.quelle,
  };
}

/** Kategorien einer Periode in ihre benannten Gruppen bündeln, in der von der
 * API gelieferten Reihenfolge (Story 10.4). Nur vorhandene Kategorien landen
 * hier, keine mit 0 — leere Gruppen entstehen gar nicht erst. */
function gruppiere(
  kategorien: StatsKategorie[]
): { gruppe: string; kategorien: StatsKategorie[] }[] {
  const gruppen: { gruppe: string; kategorien: StatsKategorie[] }[] = [];
  for (const kategorie of kategorien) {
    let eintrag = gruppen.find((g) => g.gruppe === kategorie.gruppe);
    if (!eintrag) {
      eintrag = { gruppe: kategorie.gruppe, kategorien: [] };
      gruppen.push(eintrag);
    }
    eintrag.kategorien.push(kategorie);
  }
  return gruppen;
}

/**
 * Statistiken-Tab (Story 2.3): Perioden-Filter-Chips plus zweiseitige
 * Balken-Gegenüberstellung über die Chart-Basisschicht. Ohne Daten rendert
 * die Gapbox mit der Backend-Erklärung und der Zeile "Verfügbar: …"
 * (UX-DR3) — nie Fehler, nie Nullwerte.
 */
export function StatistikenTab({ data }: { data: GameDetailData }) {
  const slot = data.statistiken;
  const perioden = slot.data?.perioden ?? [];
  const [auswahl, setAuswahl] = useState<StatsPeriodeName>(
    perioden[0]?.periode ?? "gesamt"
  );

  if (perioden.length === 0) {
    if (!slot.absence) {
      // Nach dem Slot-Vertrag (genau eines von data/absence, im Backend-
      // Schema erzwungen) unerreichbar: nichts erfinden (AD-7).
      return null;
    }
    return (
      <EmptyState
        className="mt-s4"
        title="Noch keine Statistiken"
        description={slot.absence.erklaerung}
        hint={
          slot.absence.verfuegbar ? (
            <span className="num text-label-micro uppercase text-text-muted">
              {slot.absence.verfuegbar}
            </span>
          ) : undefined
        }
      />
    );
  }

  // Navigations-Guard: bleibt eine gemerkte Periode nach einem Datenwechsel
  // ohne Treffer, faellt die Anzeige auf die erste vorhandene zurueck.
  const aktiv =
    perioden.find((periode) => periode.periode === auswahl) ?? perioden[0];
  const heimName = data.spiel.home_name ?? "Heim";
  const auswaertsName = data.spiel.away_name ?? "Auswärts";
  // xG-Reihe: neuer Snapshot führt den Sofascore-Key expectedGoals, der
  // Alt-Snapshot-Fallback den Stamm "xg" — beide Kennungen zulassen.
  const xg = aktiv.kategorien.find(
    (kategorie) =>
      kategorie.kategorie === "expectedGoals" || kategorie.kategorie === "xg"
  );
  const gruppen = gruppiere(aktiv.kategorien);

  return (
    <section aria-label="Match-Statistiken" className="flex flex-col gap-s6">
      <PeriodenFilter
        perioden={perioden}
        auswahl={aktiv.periode}
        onWechsel={setAuswahl}
      />
      {/* Kategorien in benannten Gruppen statt einer langen Liste (Story 10.4):
          je Gruppe eine eigene Balken-Gegenüberstellung mit Überschrift, in
          der von der API gelieferten Reihenfolge. Nur vorhandene Kategorien
          werden gerendert, keine mit 0. */}
      {gruppen.map((gruppe) => {
        const quellen = [
          ...new Set(gruppe.kategorien.map((kategorie) => kategorie.quelle)),
        ];
        return (
          <div key={gruppe.gruppe} className="flex flex-col gap-s3">
            <h3 className="text-heading-panel">{gruppe.gruppe}</h3>
            <BalkenVergleich
              heimName={heimName}
              auswaertsName={auswaertsName}
              kategorien={gruppe.kategorien.map(alsBalkenKategorie)}
              ariaLabel={`${gruppe.gruppe}: Gegenüberstellung ${heimName} gegen ${auswaertsName}, ${PERIODEN_LABELS[aktiv.periode]}`}
              datenbasis={`Match-Statistiken (${PERIODEN_LABELS[aktiv.periode]}, ${gruppe.gruppe}) aus dem aktiven Snapshot`}
              quelle={quellen.join(", ")}
            />
          </div>
        );
      })}
      {xg ? (
        <p className="text-meta text-text-muted">
          xG-Quelle: {xg.quelle}. xG-Werte stammen immer aus genau einer
          Quelle.
        </p>
      ) : null}
    </section>
  );
}
