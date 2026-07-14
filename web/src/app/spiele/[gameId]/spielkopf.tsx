"use client";

import type { Ref } from "react";

import { Wappen } from "@/components/wappen";
import { cn } from "@/lib/utils";
import type { GameDetailData, GameRow } from "@/lib/api/use-games";

import { formatDatum } from "./format";

// Anzeige-Formate: Zahlen deutsch, Anstoßzeit als Berlin-Uhrzeit (dieselbe
// Zeitzone wie das Tages-Bucketing der API), Datum über das gemeinsame
// format-Modul.
const zahlFormat = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 1 });
const anstosszeitFormat = new Intl.DateTimeFormat("de-DE", {
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "Europe/Berlin",
});

function formatAnstosszeit(isoUtc: string): string | null {
  const date = new Date(isoUtc);
  return Number.isNaN(date.getTime()) ? null : anstosszeitFormat.format(date);
}

function formatMinute(minute: NonNullable<GameRow["minute"]>): string {
  if (minute.minute === null) {
    return "live";
  }
  return `${minute.minute}'${minute.added !== null ? `+${minute.added}'` : ""}`;
}

/** Wetter zum Anpfiff: nur vorhandene Werte, fehlende Einzelwerte entfallen
 * kommentarlos (NULL heißt unbekannt, nie 0). Forecast-Werte tragen einen
 * sichtbaren "(Prognose)"-Hinweis, damit sie nie als Messung gelesen werden. */
function wetterTeile(wetter: NonNullable<GameDetailData["wetter"]>): string[] {
  const teile: string[] = [];
  if (wetter.temperatur_c !== null) {
    teile.push(`${zahlFormat.format(wetter.temperatur_c)} °C`);
  }
  if (wetter.niederschlag_mm !== null) {
    teile.push(`${zahlFormat.format(wetter.niederschlag_mm)} mm Niederschlag`);
  }
  if (wetter.wind_kmh !== null) {
    teile.push(`${zahlFormat.format(wetter.wind_kmh)} km/h Wind`);
  }
  if (teile.length > 0 && wetter.quelle === "open-meteo-forecast") {
    teile[teile.length - 1] += " (Prognose)";
  }
  return teile;
}

/** Mittelspalte: Ergebnis (beendet/live) bzw. Anstoßzeit (anstehend). */
function ErgebnisZelle({ spiel }: { spiel: GameRow }) {
  const mitErgebnis = spiel.home_goals !== null && spiel.away_goals !== null;
  if (spiel.status === "live") {
    return (
      <span className="flex flex-col items-center gap-s1">
        <span className="num text-heading-entity text-text-primary">
          {mitErgebnis ? `${spiel.home_goals}:${spiel.away_goals}` : "–:–"}
        </span>
        {/* Zweikanal-Regel: Punkt in --color-live plus Minute als Text. */}
        <span className="flex items-center gap-s2">
          <span aria-hidden className="text-[8px] leading-none text-live">
            ●
          </span>
          <span className="num text-meta font-medium text-live-text">
            {spiel.minute ? formatMinute(spiel.minute) : "live"}
          </span>
          <span className="sr-only">live</span>
        </span>
      </span>
    );
  }
  if (spiel.status === "beendet") {
    return (
      <span className="num text-heading-entity text-text-primary">
        {mitErgebnis ? `${spiel.home_goals}:${spiel.away_goals}` : "–:–"}
      </span>
    );
  }
  // Anstehend: Anstoßzeit statt Ergebnis; ohne Uhrzeit nie 00:00.
  const zeit = spiel.kickoff_utc ? formatAnstosszeit(spiel.kickoff_utc) : null;
  return (
    <span
      className={cn(
        "num text-heading-entity",
        zeit ? "text-text-secondary" : "text-text-muted"
      )}
    >
      {zeit ?? "–:–"}
    </span>
  );
}

/**
 * Spielkopf (Story 2.2): Wettbewerb, Spieltag, Datum, Begegnung mit
 * Ergebnis bzw. Anstoßzeit, Stadion und Wetter. Die Überschrift trägt
 * tabIndex -1 als Fokus-Ziel nach Navigation (Muster #hauptinhalt).
 */
export function Spielkopf({
  data,
  headingRef,
}: {
  data: GameDetailData;
  headingRef: Ref<HTMLHeadingElement>;
}) {
  const spiel = data.spiel;
  const metaTeile = [
    data.wettbewerb_name ?? data.wettbewerb_code,
    data.spieltag,
    data.datum ? formatDatum(data.datum) : null,
  ].filter((teil): teil is string => Boolean(teil));
  const wetter = data.wetter ? wetterTeile(data.wetter) : [];
  const ortTeile = [data.stadion, ...wetter].filter(
    (teil): teil is string => Boolean(teil)
  );
  const heim = spiel.home_name ?? "Unbekannt";
  const gast = spiel.away_name ?? "Unbekannt";
  return (
    <header className="border-b border-hairline-strong pb-s6">
      {metaTeile.length > 0 ? (
        <p className="text-meta text-text-muted">{metaTeile.join(" · ")}</p>
      ) : null}
      <h1
        ref={headingRef}
        tabIndex={-1}
        className="mt-s3 grid grid-cols-[1fr_auto_1fr] items-center gap-s5 outline-none"
      >
        {/* Wappen flankieren die Begegnung (Sofascore-Muster), das
            Ergebnis bleibt die dominante Mitte. */}
        <span className="flex min-w-0 items-center justify-end gap-s4">
          <span className="truncate text-heading-entity text-text-primary">
            {heim}
          </span>
          <Wappen clubId={spiel.home_club_id} groesse={44} />
        </span>
        <ErgebnisZelle spiel={spiel} />
        <span className="flex min-w-0 items-center gap-s4">
          <Wappen clubId={spiel.away_club_id} groesse={44} />
          <span className="truncate text-heading-entity text-text-primary">
            {gast}
          </span>
        </span>
      </h1>
      {/* Stadion- und Wetterzeile: entfällt komplett ohne Inhalte, kein
          Platzhalter und kein Fehler (Vertrag). */}
      {ortTeile.length > 0 ? (
        <p className="mt-s3 text-center text-meta text-text-muted">
          {ortTeile.join(" · ")}
        </p>
      ) : null}
    </header>
  );
}
