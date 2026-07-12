"use client";

import Link from "next/link";
import { ArrowLeftRight } from "lucide-react";

import { EmptyState } from "@/components/empty-state";
import { Pitch, type PitchSpieler } from "@/components/charts/pitch";
import type {
  AufstellungenData,
  AufstellungSpieler,
  BankSpieler,
  GameDetailData,
} from "@/lib/api/use-games";

/** Herkunfts-Label der Datenbasis-Zeile (AR-15): technische quelle-Kennung
 * aus dem Snapshot in lesbares Deutsch. */
const AUFSTELLUNG_HERKUNFT: Record<string, string> = {
  transfermarkt: "Transfermarkt",
};

/** Die API kann mehrere Quellen mit ", " verbinden: jede Kennung einzeln
 * durchs Herkunfts-Mapping schicken, unbekannte bleiben wie geliefert. */
function herkunftLabel(quelle: string): string {
  return quelle
    .split(",")
    .map((teil) => teil.trim())
    .filter((kennung) => kennung.length > 0)
    .map((kennung) => AUFSTELLUNG_HERKUNFT[kennung] ?? kennung)
    .join(", ");
}

function alsPitchSpieler(spieler: AufstellungSpieler): PitchSpieler {
  return {
    playerId: spieler.player_id ?? null,
    name: spieler.name ?? null,
    nummer: spieler.nummer ?? null,
    kapitaen: spieler.kapitaen,
    positionLabel: spieler.position_label ?? null,
    x: spieler.x ?? null,
    y: spieler.y ?? null,
  };
}

/** Spielername als Link auf /spieler/{player_id}, nur mit kanonischer ID
 * (AR-5: nie falsch verlinken, nie raten). */
function BankName({ spieler }: { spieler: BankSpieler }) {
  const name =
    spieler.name ??
    (spieler.player_id !== null ? `Spieler ${spieler.player_id}` : "Unbekannt");
  if (spieler.player_id === null) {
    return <span>{name}</span>;
  }
  return (
    <Link
      href={`/spieler/${spieler.player_id}`}
      className="text-accent-text underline-offset-2 hover:underline"
    >
      {name}
    </Link>
  );
}

function BankZeile({ spieler }: { spieler: BankSpieler }) {
  return (
    <li className="flex items-center justify-between gap-s4 border-b border-hairline py-s2">
      <span className="flex min-w-0 items-baseline gap-s3 text-body text-text-primary">
        <span className="num min-w-6 text-right text-meta text-text-secondary">
          {spieler.nummer ?? "–"}
        </span>
        <span className="truncate">
          <BankName spieler={spieler} />
          {spieler.kapitaen ? (
            <span className="text-meta text-text-muted"> (Kapitän)</span>
          ) : null}
        </span>
      </span>
      {spieler.einwechsel_minute !== null ? (
        // Zweikanal-Regel: Wechsel-Symbol plus Minute als Text.
        <span className="flex shrink-0 items-center gap-s2 text-meta text-text-secondary">
          <ArrowLeftRight aria-hidden className="size-3.5" />
          <span className="num" aria-hidden>
            {spieler.einwechsel_minute}&apos;
          </span>
          <span className="sr-only">
            eingewechselt in Minute {spieler.einwechsel_minute}
          </span>
        </span>
      ) : null}
    </li>
  );
}

function BankSpalte({ titel, bank }: { titel: string; bank: BankSpieler[] }) {
  return (
    <div>
      <h3 className="text-body font-medium text-text-primary">{titel}</h3>
      {bank.length > 0 ? (
        <ul className="m-0 mt-s2 list-none p-0">
          {bank.map((spieler, index) => (
            <BankZeile key={spieler.player_id ?? `bank-${index}`} spieler={spieler} />
          ))}
        </ul>
      ) : (
        <p className="mt-s2 text-meta text-text-muted">
          Keine Bank-Spieler im Datenbestand.
        </p>
      )}
    </div>
  );
}

function GeladeneAufstellung({
  aufstellung,
  heimName,
  auswaertsName,
}: {
  aufstellung: AufstellungenData;
  heimName: string;
  auswaertsName: string;
}) {
  // Angriffsrichtung kommt je Zeile aus dem Snapshot (AR-14): die Grafik
  // zeigt nur an, was der Ingest ausgewiesen hat — nichts wird umgerechnet.
  const angriffsrichtungHeim =
    aufstellung.startelf_heim.find((s) => s.angriffsrichtung !== null)
      ?.angriffsrichtung ?? null;
  const formationen = [
    aufstellung.formation_heim
      ? `${heimName}: ${aufstellung.formation_heim}`
      : null,
    aufstellung.formation_auswaerts
      ? `${auswaertsName}: ${aufstellung.formation_auswaerts}`
      : null,
  ].filter((text): text is string => text !== null);
  return (
    <div className="flex flex-col gap-s7">
      <Pitch
        heimName={heimName}
        auswaertsName={auswaertsName}
        startelfHeim={aufstellung.startelf_heim.map(alsPitchSpieler)}
        startelfAuswaerts={aufstellung.startelf_auswaerts.map(alsPitchSpieler)}
        angriffsrichtungHeim={angriffsrichtungHeim}
        legendeZusatz={
          formationen.length > 0 ? (
            <p className="num text-meta text-text-secondary">
              {formationen.join(" · ")}
            </p>
          ) : null
        }
        ariaLabel={`Aufstellungen ${heimName} gegen ${auswaertsName}: Startelf beider Teams auf der Spielfeld-Grafik`}
        datenbasis="Aufstellungen aus dem aktiven Snapshot"
        quelle={herkunftLabel(aufstellung.quelle)}
      />
      <section aria-label="Bank und Wechsel">
        <h2 className="border-b border-hairline-strong pb-s2 text-heading-panel">
          Bank
          <span className="ml-s3 text-meta font-normal text-text-muted">
            Einwechslungen mit Minute
          </span>
        </h2>
        <div className="mt-s2 grid gap-s6 sm:grid-cols-2">
          <BankSpalte titel={heimName} bank={aufstellung.bank_heim} />
          <BankSpalte titel={auswaertsName} bank={aufstellung.bank_auswaerts} />
        </div>
      </section>
    </div>
  );
}

/**
 * Aufstellungen-Tab (Story 2.5): Spielfeld-Grafik mit beiden Startelfen,
 * darunter Bank beider Teams mit Einwechselminuten. Absencen rendern als
 * Gapbox mit der deutschen Backend-Erklärung und der Zeile "Verfügbar: …"
 * (UX-DR3) — nie Fehler, nie eine leere Grafik.
 */
export function AufstellungenTab({ data }: { data: GameDetailData }) {
  const slot = data.aufstellungen;
  if (!slot.data) {
    if (!slot.absence) {
      // Nach dem Slot-Vertrag (genau eines von data/absence, im Backend-
      // Schema erzwungen) unerreichbar: nichts erfinden (AD-7).
      return null;
    }
    // source_failed heißt: Bestand vorhanden, aber nicht lesbar — ehrlicher
    // Titel statt "noch keine" (das wäre not_covered/no_prediction).
    const titel =
      slot.absence.code === "source_failed"
        ? "Aufstellungen nicht lesbar"
        : "Noch keine Aufstellungen";
    return (
      <EmptyState
        className="mt-s4"
        title={titel}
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
  return (
    <GeladeneAufstellung
      aufstellung={slot.data}
      heimName={data.spiel.home_name ?? "Heim"}
      auswaertsName={data.spiel.away_name ?? "Auswärts"}
    />
  );
}
