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

/** Anzeige-Zusätze je Kategorie: Einheit und feste Nachkommastellen,
 * getippt gegen die generierte Kategorie-Union (kein freier String). */
const KATEGORIE_FORMAT: Partial<
  Record<
    StatsKategorie["kategorie"],
    { einheit?: string; nachkommastellen?: number }
  >
> = {
  ballbesitz_pct: { einheit: "%" },
  xg: { nachkommastellen: 2 },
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
  const format = KATEGORIE_FORMAT[kategorie.kategorie] ?? {};
  return {
    key: kategorie.kategorie,
    label: kategorie.label,
    heim: kategorie.heim ?? null,
    auswaerts: kategorie.auswaerts ?? null,
    einheit: format.einheit,
    nachkommastellen: format.nachkommastellen,
    quelle: kategorie.quelle,
  };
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
  const xg = aktiv.kategorien.find((kategorie) => kategorie.kategorie === "xg");
  const quellen = [
    ...new Set(aktiv.kategorien.map((kategorie) => kategorie.quelle)),
  ];

  return (
    <section aria-label="Match-Statistiken" className="flex flex-col gap-s6">
      <PeriodenFilter
        perioden={perioden}
        auswahl={aktiv.periode}
        onWechsel={setAuswahl}
      />
      <BalkenVergleich
        heimName={heimName}
        auswaertsName={auswaertsName}
        kategorien={aktiv.kategorien.map(alsBalkenKategorie)}
        ariaLabel={`Statistik-Gegenüberstellung ${heimName} gegen ${auswaertsName}, ${PERIODEN_LABELS[aktiv.periode]}`}
        datenbasis={`Match-Statistiken (${PERIODEN_LABELS[aktiv.periode]}) aus dem aktiven Snapshot`}
        quelle={quellen.join(", ")}
      />
      {xg ? (
        <p className="text-meta text-text-muted">
          xG-Quelle: {xg.quelle}. xG-Werte stammen immer aus genau einer
          Quelle.
        </p>
      ) : null}
    </section>
  );
}
