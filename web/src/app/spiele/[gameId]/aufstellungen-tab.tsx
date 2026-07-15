"use client";

import Link from "next/link";
import { ArrowLeftRight } from "lucide-react";

import { EmptyState } from "@/components/empty-state";
import {
  Pitch,
  type PitchKarte,
  type PitchSpieler,
} from "@/components/charts/pitch";
import type {
  AufstellungenData,
  AufstellungSpieler,
  BankSpieler,
  GameDetailData,
  TimelineEvent,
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

/** Karten und Auswechsel-Minute je Spieler, gejoint über die player_id aus
 * den Timeline-Events, die schon im selben API-Response liegen (Story 10.4,
 * kein zweiter Request, keine API-Änderung). ``ausMinute`` ist der Wechsel,
 * bei dem der Spieler das Feld verlässt (``spieler`` der Wechsel-Zeile). */
type SpielerMarkerEreignis = {
  karten: PitchKarte[];
  ausMinute: { minute: number | null; minuteAdded: number | null } | null;
};

function baueEreignisse(
  events: TimelineEvent[]
): Map<number, SpielerMarkerEreignis> {
  const je = new Map<number, SpielerMarkerEreignis>();
  const eintrag = (pid: number): SpielerMarkerEreignis => {
    let e = je.get(pid);
    if (!e) {
      e = { karten: [], ausMinute: null };
      je.set(pid, e);
    }
    return e;
  };
  for (const event of events) {
    const pid = event.spieler?.player_id ?? null;
    if (pid === null) {
      continue;
    }
    if (event.typ === "karte" && event.karten_typ !== null) {
      eintrag(pid).karten.push({
        typ: event.karten_typ,
        minute: event.minute ?? null,
        minuteAdded: event.minute_added ?? null,
      });
    } else if (event.typ === "wechsel") {
      // Bei Wechsel-Zeilen ist ``spieler`` der abgehende Spieler (der
      // eingewechselte steht in spieler_ein und wird auf der Bank gezeigt).
      const e = eintrag(pid);
      if (e.ausMinute === null) {
        e.ausMinute = {
          minute: event.minute ?? null,
          minuteAdded: event.minute_added ?? null,
        };
      }
    }
  }
  return je;
}

function alsPitchSpieler(
  spieler: AufstellungSpieler,
  ereignisse: Map<number, SpielerMarkerEreignis>
): PitchSpieler {
  const pid = spieler.player_id ?? null;
  const e = pid !== null ? ereignisse.get(pid) : undefined;
  return {
    playerId: pid,
    name: spieler.name ?? null,
    nummer: spieler.nummer ?? null,
    kapitaen: spieler.kapitaen,
    positionLabel: spieler.position_label ?? null,
    x: spieler.x ?? null,
    y: spieler.y ?? null,
    fotoId: spieler.foto_id ?? null,
    karten: e?.karten ?? [],
    ausMinute: e?.ausMinute ?? null,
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
  events,
  heimName,
  auswaertsName,
}: {
  aufstellung: AufstellungenData;
  events: TimelineEvent[];
  heimName: string;
  auswaertsName: string;
}) {
  // Angriffsrichtung kommt je Zeile aus dem Snapshot (AR-14): die Grafik
  // zeigt nur an, was der Ingest ausgewiesen hat — nichts wird umgerechnet.
  const angriffsrichtungHeim =
    aufstellung.startelf_heim.find((s) => s.angriffsrichtung !== null)
      ?.angriffsrichtung ?? null;
  const ereignisse = baueEreignisse(events);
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
        startelfHeim={aufstellung.startelf_heim.map((s) =>
          alsPitchSpieler(s, ereignisse)
        )}
        startelfAuswaerts={aufstellung.startelf_auswaerts.map((s) =>
          alsPitchSpieler(s, ereignisse)
        )}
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
      events={data.timeline.data?.events ?? []}
      heimName={data.spiel.home_name ?? "Heim"}
      auswaertsName={data.spiel.away_name ?? "Auswärts"}
    />
  );
}
