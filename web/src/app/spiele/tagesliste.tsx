"use client";

import Link from "next/link";
import { useState } from "react";

import { EmptyState } from "@/components/empty-state";
import { Skeleton } from "@/components/skeleton";
import { formatStichtag } from "@/components/shell/datenstand-chip";
import { Button } from "@/components/ui/button";
import { Wappen } from "@/components/wappen";
import {
  useGames,
  type GameRow,
  type GamesGroup,
  type GameStatus,
} from "@/lib/api/use-games";
import { cn } from "@/lib/utils";

import { DatumsNavigation } from "./datums-navigation";
import { StatusFilter, STATUS_LABELS } from "./status-filter";

// Einzige Uhr-Nutzung dieser Seite: das Default-Datum "heute" in
// Europe/Berlin (UX-Vorgabe). Status und Spielminute kommen ausschließlich
// aus der API-Response, nie aus der Systemuhr.
const heuteBerlinFormat = new Intl.DateTimeFormat("en-CA", {
  timeZone: "Europe/Berlin",
});

function heuteBerlin(): string {
  return heuteBerlinFormat.format(new Date());
}

// Anstoßzeit-Anzeige: UTC aus dem Snapshot, gerendert als Berlin-Uhrzeit
// (dieselbe Zeitzone wie das Tages-Bucketing der API).
const anstosszeitFormat = new Intl.DateTimeFormat("de-DE", {
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "Europe/Berlin",
});

function formatAnstosszeit(isoUtc: string): string | null {
  const date = new Date(isoUtc);
  if (Number.isNaN(date.getTime())) {
    return null;
  }
  return anstosszeitFormat.format(date);
}

function formatMinute(minute: NonNullable<GameRow["minute"]>): string {
  if (minute.minute === null) {
    return "live";
  }
  return `${minute.minute}'${minute.added !== null ? `+${minute.added}'` : ""}`;
}

/** Schmale Status-Zelle links: live-Punkt plus Minute, "Ende" für
 * beendete Spiele, Anstoßzeit für anstehende — nie ein nackter
 * Strich, ohne bekannte Uhrzeit bleibt die Zelle leer. */
function StatusZelle({ spiel }: { spiel: GameRow }) {
  if (spiel.status === "live") {
    return (
      <span className="flex items-center gap-s2">
        {/* Zweikanal-Regel: Punkt in --color-live plus Minute als Text. */}
        <span aria-hidden className="text-[8px] leading-none text-live">
          ●
        </span>
        <span className="num text-meta font-medium text-live-text">
          {spiel.minute ? formatMinute(spiel.minute) : "live"}
        </span>
        <span className="sr-only">live</span>
      </span>
    );
  }
  if (spiel.status === "beendet") {
    return <span className="text-meta text-text-muted">Ende</span>;
  }
  const zeit = spiel.kickoff_utc ? formatAnstosszeit(spiel.kickoff_utc) : null;
  if (zeit) {
    return <span className="num text-meta text-text-secondary">{zeit}</span>;
  }
  // Kickoff unbekannt (TM-historisch): Zelle bleibt leer, nie 00:00.
  return <span aria-hidden />;
}

function SpielZeile({ spiel }: { spiel: GameRow }) {
  const mitErgebnis = spiel.home_goals !== null && spiel.away_goals !== null;
  return (
    // Zeilen-Link aufs Spieldetail (Story 2.2): als Anker öffnet Enter die
    // fokussierte Zeile nativ, der Fokus-Ring kommt global (UX-DR16).
    <li className="border-b border-hairline">
      <Link
        href={`/spiele/${spiel.game_id}`}
        className="grid grid-cols-[3.25rem_1fr_auto_1fr] items-center gap-s4 py-s2 transition-colors duration-fast hover:bg-recess"
      >
        <StatusZelle spiel={spiel} />
        {/* Zentriertes Fixture (Sofascore-Muster): Heim rechtsbündig mit
            Wappen an der Ergebnis-Seite, Auswärts spiegelbildlich. */}
        <span className="flex min-w-0 items-center justify-end gap-s3">
          <span className="truncate text-body text-text-primary">
            {spiel.home_name ?? "Unbekannt"}
          </span>
          <Wappen clubId={spiel.home_club_id} groesse={20} />
        </span>
        <span
          className={cn(
            "num min-w-9 text-center text-body",
            mitErgebnis ? "font-semibold text-text-primary" : "text-text-muted"
          )}
        >
          {mitErgebnis ? `${spiel.home_goals}:${spiel.away_goals}` : "–:–"}
        </span>
        <span className="flex min-w-0 items-center gap-s3">
          <Wappen clubId={spiel.away_club_id} groesse={20} />
          <span className="truncate text-body text-text-primary">
            {spiel.away_name ?? "Unbekannt"}
          </span>
        </span>
        <span className="sr-only">Status: {STATUS_LABELS[spiel.status]}</span>
      </Link>
    </li>
  );
}

/** Liga-Gruppe mit Header (kuratierte Reihenfolge kommt aus der API);
 * bewusst nur Text plus kräftigere Trennung, keine Wettbewerbs-Logos. */
function WettbewerbsGruppe({ gruppe }: { gruppe: GamesGroup }) {
  return (
    <section aria-label={gruppe.name} className="mt-s7">
      <h2 className="flex items-baseline gap-s3 border-b border-hairline-strong pb-s2 text-heading-panel">
        {gruppe.name}
        {gruppe.country ? (
          <span className="text-meta font-normal text-text-muted">
            {gruppe.country}
          </span>
        ) : null}
      </h2>
      <ul className="m-0 list-none p-0">
        {gruppe.spiele.map((spiel) => (
          <SpielZeile key={spiel.game_id} spiel={spiel} />
        ))}
      </ul>
    </section>
  );
}

/** Skeleton in Ziel-Geometrie der Liste (Header + Zeilenraster), damit der
 * Wechsel zu echten Daten ohne Layout-Sprung passiert. */
function TageslisteSkeleton() {
  return (
    <div className="mt-s6">
      <p role="status" className="sr-only">
        Spiele werden geladen …
      </p>
      {[0, 1].map((gruppe) => (
        <div key={gruppe} aria-hidden className={cn(gruppe > 0 && "mt-s7")}>
          <Skeleton className="h-[17px] w-44" />
          <div className="mt-s3 space-y-s2">
            {[0, 1, 2, 3].map((zeile) => (
              <Skeleton key={zeile} className="h-[28px] w-full" />
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

function fehlerText(error: unknown): string {
  if (error instanceof TypeError) {
    return "API nicht erreichbar";
  }
  return error instanceof Error && error.message
    ? error.message
    : "Unbekannter Fehler";
}

/**
 * Tagesliste (Story 2.1): alle Spiele eines Europe/Berlin-Tages, gruppiert
 * je Wettbewerb in kuratierter Reihenfolge. Datum default heute,
 * Status-Chips filtern sofort clientseitig und kombinieren sich mit der
 * Datums-Navigation.
 */
export function Tagesliste() {
  const [datum, setDatum] = useState(heuteBerlin);
  const [statusAuswahl, setStatusAuswahl] = useState<ReadonlySet<GameStatus>>(
    new Set()
  );
  const games = useGames(datum);

  const toggleStatus = (status: GameStatus) => {
    setStatusAuswahl((bisher) => {
      const naechste = new Set(bisher);
      if (naechste.has(status)) {
        naechste.delete(status);
      } else {
        naechste.add(status);
      }
      return naechste;
    });
  };

  const navigation = (
    <div className="mt-s4 flex flex-col gap-s4">
      <DatumsNavigation datum={datum} onDatumChange={setDatum} />
      <StatusFilter auswahl={statusAuswahl} onToggle={toggleStatus} />
    </div>
  );

  if (games.isPending) {
    return (
      <div className="mx-auto max-w-3xl">
        {navigation}
        <TageslisteSkeleton />
      </div>
    );
  }

  if (games.isError) {
    return (
      <div className="mx-auto max-w-3xl">
        {navigation}
        <EmptyState
          className="mt-s6"
          title="Spiele nicht erreichbar"
          description={`Die Tagesliste lässt sich gerade nicht laden: ${fehlerText(games.error)}.`}
        />
      </div>
    );
  }

  if (!games.data.data) {
    const meta = games.data.meta;
    // Alle Verweigerungspfade der API tragen snapshot_id null; der Zustand
    // wird deshalb über data_status unterschieden: nur der definierte
    // Kein-Snapshot-Status heißt auch so, alles andere (Alt-Snapshot,
    // Lesefehler) ist "Spiele nicht ladbar".
    const keinSnapshot =
      !meta.data_status || meta.data_status === "Kein Snapshot aktiv";
    const title = keinSnapshot ? "Kein Snapshot aktiv" : "Spiele nicht ladbar";
    const description =
      meta.data_status && meta.data_status !== title
        ? meta.data_status
        : "Die App liest alle Spieldaten aus einem versionierten Snapshot. Es ist noch keiner aktiv.";
    return (
      <div className="mx-auto max-w-3xl">
        {navigation}
        <EmptyState
          className="mt-s6"
          title={title}
          description={description}
          hint={
            <Link
              href="/daten"
              className="text-accent-text underline-offset-2 hover:underline"
            >
              Zum Daten-Bereich
            </Link>
          }
        />
      </div>
    );
  }

  const { gruppen, juengster_spieltag } = games.data.data;
  // Status-Filter: sofort clientseitig, leere Auswahl heißt alle.
  const gefiltert = gruppen
    .map((gruppe) => ({
      ...gruppe,
      spiele:
        statusAuswahl.size === 0
          ? gruppe.spiele
          : gruppe.spiele.filter((spiel) => statusAuswahl.has(spiel.status)),
    }))
    .filter((gruppe) => gruppe.spiele.length > 0);

  const meta = games.data.meta;
  const datenstand = meta.cutoff_utc ? (
    <p className="mt-s6 text-meta text-text-muted">
      Datenstand: {formatStichtag(meta.cutoff_utc)} · Snapshot{" "}
      <span className="font-mono text-text-secondary">{meta.snapshot_id}</span>
    </p>
  ) : null;

  if (gruppen.length === 0) {
    return (
      <div className="mx-auto max-w-3xl">
        {navigation}
        <EmptyState
          className="mt-s6"
          title="Keine Spiele an diesem Tag"
          description="Für dieses Datum liegen im aktiven Snapshot keine Spiele der abgedeckten Wettbewerbe vor."
          hint={
            juengster_spieltag ? (
              <Button
                size="sm"
                variant="outline"
                onClick={() => setDatum(juengster_spieltag)}
              >
                Zum jüngsten Spieltag
              </Button>
            ) : undefined
          }
        />
        {datenstand}
      </div>
    );
  }

  if (gefiltert.length === 0) {
    return (
      <div className="mx-auto max-w-3xl">
        {navigation}
        <EmptyState
          className="mt-s6"
          title="Keine Spiele mit diesem Status"
          description="An diesem Tag gibt es Spiele, aber keines passt zum gewählten Status-Filter."
          hint={
            <Button
              size="sm"
              variant="outline"
              onClick={() => setStatusAuswahl(new Set())}
            >
              Filter zurücksetzen
            </Button>
          }
        />
        {datenstand}
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl">
      {navigation}
      {gefiltert.map((gruppe) => (
        <WettbewerbsGruppe key={gruppe.code} gruppe={gruppe} />
      ))}
      {datenstand}
    </div>
  );
}
