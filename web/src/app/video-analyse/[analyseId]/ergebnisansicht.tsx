"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { EmptyState } from "@/components/empty-state";
import { Skeleton } from "@/components/skeleton";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { formatWert, FokusTooltip } from "@/components/charts/chart-basis";
import { FeldHeatmap } from "@/components/charts/feld-heatmap";
import { FeldReplay, gruppiereFrames } from "@/components/charts/feld-replay";
import { useVideoFrame, VideoOverlay } from "@/components/charts/video-overlay";
import {
  useTeamKorrektur,
  useVisionErgebnis,
  useVisionOverlay,
  useVisionPositionen,
  type Absence,
  type VisionGueteData,
  type VisionOverlayBox,
  type VisionOverlayQuelle,
  type VisionPosition,
  type VisionQualitaetParameters,
  type VisionTeamData,
  type VisionTrackKennzahl,
} from "@/lib/api/use-vision";
import { cn } from "@/lib/utils";

// Generische, anonyme Team-Bezeichnung (AR-5): das Encoding trägt nie einen
// Vereinsnamen. Die zwei Cluster-Ids ("a"/"b") sind lexikografisch sortiert,
// Index 0 -> Team A, Index 1 -> Team B.
function teamName(index: number): string {
  return `Team ${String.fromCharCode(65 + index)}`;
}

/** Anteil (0..1) als Prozent, null bleibt „–" (AR-11, nie 0). */
function prozent(anteil: number | null | undefined): string {
  if (anteil === null || anteil === undefined) {
    return "–";
  }
  return `${(anteil * 100).toLocaleString("de-DE", { maximumFractionDigits: 0 })} %`;
}

const ABSENZ_TITEL: Record<string, string> = {
  source_failed: "Daten nicht lesbar",
  not_covered: "Noch nicht verfügbar",
  below_threshold: "Eingeschränkt belastbar",
  no_prediction: "Keine Vorhersage",
};

// Kurzstatus für die Detail-Seite eines nicht abgeschlossenen Laufs, damit
// läuft/abgebrochen/fehlgeschlagen unterscheidbar sind. Der volle Grund plus
// Neustart liegt in der Analysenliste, hierhin führt nur eine Direkt-URL.
const NICHT_FERTIG_TITEL: Record<string, string> = {
  tracking_laeuft: "Voll-Lauf läuft",
  tracking_abgebrochen: "Voll-Lauf abgebrochen",
  tracking_fehlgeschlagen: "Voll-Lauf fehlgeschlagen",
};

/** Gapbox je Panel (UX-DR14): Titel nach absence.code, deutscher Erklärtext. */
function Gapbox({ absence }: { absence: Absence }) {
  return (
    <EmptyState
      title={ABSENZ_TITEL[absence.code] ?? "Keine Daten"}
      description={absence.erklaerung}
    />
  );
}

/** Mono-Uppercase-Tag: kennzeichnet heuristisch erkannte Werte (AC-2, UX-DR6). */
function HeuristikTag() {
  return (
    <span className="ml-s2 inline-block rounded-xs border border-hairline-strong px-s2 num text-label-micro uppercase text-text-muted">
      Heuristik
    </span>
  );
}

/** Tag „Eingeschränkt belastbar" (Story 8.5, Idiom HeuristikTag): die
 * Degradations-Entscheidung fällt im Backend, hier nur die Kennzeichnung. Die
 * Erklärung (Schwelle aus meta.parameters.qualitaet) hängt an FokusTooltip,
 * auch per Tastatur und Touch erreichbar. */
function BelastbarTag({ grund }: { grund: string }) {
  return (
    <FokusTooltip className="ml-s2 inline-flex align-middle" ariaLabel={grund} tooltip={grund}>
      <span className="inline-block cursor-help rounded-xs border border-hairline-strong px-s2 text-label-micro uppercase text-r-mid-text">
        Eingeschränkt belastbar
      </span>
    </FokusTooltip>
  );
}

/** Zell-Gapbox (Story 8.7, Idiom BelastbarTag): eine verweigerte Kennzahl steht
 * als gestrichelter Kurztext, nie als leere Zelle und nie als Fehler (UX-DR3).
 *
 * Der sichtbare Grund steht einmal über der Tabelle beziehungsweise über den
 * Team-Karten: bei 81 Fragmenten wären es sonst vier Tab-Stopps je Zeile mit
 * demselben Satz, und der Grund wäre unsichtbar, sobald gar keine Zeile
 * gerendert wird. Sichtbarer Text schlägt einen Tooltip, den man erst ansteuern
 * muss (UX-DR17). `grund` trägt den zeilengenauen Satz zusätzlich für
 * Screenreader, ohne einen Tab-Stopp zu erzeugen. */
function GapZelle({ kurz, grund }: { kurz: string; grund?: string }) {
  return (
    <span className="inline-block rounded-xs border border-dashed border-hairline-strong px-s2 num text-label-micro text-text-muted">
      {kurz}
      {grund ? <span className="sr-only"> {grund}</span> : null}
    </span>
  );
}

/** Der Grund einer Verweigerung, einmal sichtbar statt je Zelle im Tooltip.
 * Der Satz kommt aus dem Backend, das Frontend formuliert nichts nach. */
function GapGrund({ absence }: { absence: Absence }) {
  return <p className="mb-s3 text-meta text-text-secondary">{absence.erklaerung}</p>;
}

/** Tag „Manuell korrigiert" (Story 8.5): die Team-Zuordnung wurde manuell
 * gesetzt, die Team-Aggregate sind neu gerechnet (Roh-Artefakte unverändert). */
function ManuellTag() {
  return (
    <span className="ml-s2 inline-block rounded-xs border border-accent px-s2 text-label-micro uppercase text-accent-text">
      Manuell korrigiert
    </span>
  );
}

/** Reprojektionsfehler in Metern, null bleibt „–" (AR-11). */
function meter(wert: number | null | undefined): string {
  if (wert === null || wert === undefined) {
    return "–";
  }
  return `${wert.toLocaleString("de-DE", { maximumFractionDigits: 2 })} m`;
}

/** Deutsche Erklärtexte der Degradation, Schwellen aus meta.parameters.qualitaet
 * (kein Zahlenliteral im Code, AR-13). null-Qualität → generischer Text. */
function belastbarGrundAbdeckung(qualitaet: VisionQualitaetParameters | null): string {
  return qualitaet
    ? `Die Track-Abdeckung liegt unter der Belastbarkeitsschwelle von ${prozent(
        qualitaet.track_abdeckung_min
      )}. Distanz, Geschwindigkeiten und Sprints dieser Zeile sind entsprechend vorsichtig zu lesen.`
    : "Die Track-Abdeckung liegt unter der Belastbarkeitsschwelle.";
}

/** Grund der Verweigerung (Story 8.7), tabellenweit gültig: er nennt nur die
 * Schwelle, nie die Abdeckung einer einzelnen Zeile. Der zeilengenaue Satz aus
 * dem Backend hängt an der Zeile selbst, und die gemessene Abdeckung steht
 * ohnehin in ihrer eigenen Spalte. Gleiches Idiom wie `belastbarGrundAbdeckung`:
 * die Zahl kommt aus `meta.parameters`, nie als Literal (AR-13). */
function verweigerungsGrundAbdeckung(
  qualitaet: VisionQualitaetParameters | null
): string {
  return qualitaet
    ? `Fragmente unter einer Abdeckung von ${prozent(
        qualitaet.track_abdeckung_min
      )} liefern keine Distanz, Geschwindigkeiten und Sprints: diese Werte wären darunter geraten und werden deshalb nicht als Zahl ausgeliefert.`
    : "Fragmente unter der Belastbarkeitsschwelle liefern keine Distanz, Geschwindigkeiten und Sprints.";
}

/** Grund der Degradation der Kalibrierung. Er nennt nicht mehr das Reißen der
 * Schwelle als Ursache: der ausgewiesene Reprojektionsfehler ist über genau die
 * Passpunkte gerechnet, die den Fit erzeugt haben, und kann deshalb beliebig
 * klein sein, ohne dass die Projektion stimmt. Die Freigabe hängt seitdem an
 * einem unabhängig gemessenen Wert, den heute kein Lauf trägt (Backend
 * `_kalibrierung_unabhaengig_belegt`). Die quantifizierte Fassung dieses Satzes
 * steht am Projektions-Hinweis der 2D-Ansicht und kommt von dort aus dem
 * Backend, hier bleibt er zahlenfrei bis auf die Schwelle aus `meta.parameters`
 * (AR-13). */
function belastbarGrundKalibrierung(
  qualitaet: VisionQualitaetParameters | null
): string {
  const schwelle = qualitaet
    ? ` Die Belastbarkeitsschwelle liegt bei ${meter(
        qualitaet.reprojektionsfehler_max_meter
      )}, sie allein gibt die Kalibrierung aber nicht frei.`
    : "";
  return (
    "Der ausgewiesene Reprojektionsfehler ist über genau die Passpunkte gerechnet, " +
    "die die Kalibrierung erzeugt haben. Er beschreibt die Passung des Fits und nicht " +
    "die Genauigkeit der Projektion." +
    schwelle +
    " Alle positionsabgeleiteten Kennzahlen (Distanz, Geschwindigkeiten, Ballbesitz, " +
    "Heatmaps) sind eingeschränkt belastbar."
  );
}

// --- Kennzahlen-Tabelle (handgerollt, sortierbar) --------------------------

type SortKey =
  | "track_id"
  | "distanz_m"
  | "geschwindigkeit_schnitt_m_s"
  | "geschwindigkeit_spitze_m_s"
  | "sprints";

type Richtung = "asc" | "desc";

// Deutsche Sortier-Labels für die aria-live-Ansage (nie der Maschinen-Key).
const SORT_LABEL: Record<SortKey, string> = {
  track_id: "Fragment",
  distanz_m: "Distanz",
  geschwindigkeit_schnitt_m_s: "Durchschnittsgeschwindigkeit",
  geschwindigkeit_spitze_m_s: "Spitzengeschwindigkeit",
  sprints: "Sprint-Anzahl",
};

function teamLabel(team: string | null): string {
  return team === "a" ? teamName(0) : team === "b" ? teamName(1) : "–";
}

function KennzahlenTabelle({
  tracks,
  sprintSchwelle,
  qualitaet,
  kalibrierungDegradiert,
  onKorrektur,
  korrekturPending,
}: {
  tracks: VisionTrackKennzahl[];
  sprintSchwelle: number | null;
  qualitaet: VisionQualitaetParameters | null;
  kalibrierungDegradiert: boolean;
  onKorrektur: (track: VisionTrackKennzahl) => void;
  korrekturPending: boolean;
}) {
  const [sort, setSort] = useState<{ key: SortKey; dir: Richtung }>({
    key: "distanz_m",
    dir: "desc",
  });

  // Nur Spieler-Tracks: der Ball ist ein Track, trägt aber keine Laufleistung
  // (Distanz/Geschwindigkeit/Sprints), eine Ball-Zeile wäre reine „–"-Zeile.
  const spielerTracks = useMemo(
    () => tracks.filter((t) => t.klasse === "spieler"),
    [tracks]
  );

  const zeilen = useMemo(() => {
    const wert = (t: VisionTrackKennzahl) => t[sort.key] as number | null;
    // Stabiler Tiebreaker über die Track-Id, damit die Reihenfolge deterministisch bleibt.
    return [...spielerTracks].sort((a, b) => {
      const av = wert(a);
      const bv = wert(b);
      if (av === null && bv === null) {
        return a.track_id - b.track_id;
      }
      // null heißt unbekannt: immer ans Ende, unabhängig von der Richtung.
      if (av === null) {
        return 1;
      }
      if (bv === null) {
        return -1;
      }
      if (av === bv) {
        return a.track_id - b.track_id;
      }
      return sort.dir === "asc" ? av - bv : bv - av;
    });
  }, [spielerTracks, sort]);

  function toggle(key: SortKey) {
    setSort((s) =>
      s.key === key
        ? { key, dir: s.dir === "asc" ? "desc" : "asc" }
        : { key, dir: key === "track_id" ? "asc" : "desc" }
    );
  }

  function Kopf({
    label,
    k,
    kurz,
  }: {
    label: string;
    k: SortKey;
    kurz: string;
  }) {
    const aktiv = sort.key === k;
    return (
      <th
        scope="col"
        aria-sort={aktiv ? (sort.dir === "asc" ? "ascending" : "descending") : "none"}
        className={cn("py-s2 pr-s3 text-right", k === "track_id" && "text-left")}
      >
        <button
          type="button"
          onClick={() => toggle(k)}
          className="inline-flex items-center gap-s1 text-meta text-text-secondary hover:text-text-primary"
        >
          {label}
          <span aria-hidden className="text-text-muted">
            {aktiv ? (sort.dir === "asc" ? "▲" : "▼") : "↕"}
          </span>
          <span className="sr-only">, sortieren nach {kurz}</span>
        </button>
      </th>
    );
  }

  const sortAnsage = `Sortiert nach ${SORT_LABEL[sort.key]}, ${
    sort.dir === "asc" ? "aufsteigend" : "absteigend"
  }.`;

  if (spielerTracks.length === 0) {
    return (
      <EmptyState
        title="Keine Fragment-Kennzahlen"
        description="Der Lauf hat keine Spieler-Fragmente erzeugt, deren Laufleistung sich zeigen ließe."
      />
    );
  }

  // Der sichtbare Grund über der Tabelle gilt für alle Zeilen und nennt deshalb
  // nur die Schwelle. Der zeilengenaue Satz des Backends (er nennt die gemessene
  // Abdeckung) bleibt an seiner Zeile, sonst behauptete die Kopfzeile die
  // Abdeckung eines einzelnen Fragments für alle 81.
  const hatVerweigerung = spielerTracks.some((t) => t.kennzahlen_absenz);

  return (
    <div>
      <p role="status" aria-live="polite" className="sr-only">
        {sortAnsage}
      </p>
      {/* Fragmentzahl gegen die erwartete Personenzahl aus meta.parameters
          (kein Zahlenliteral im Code, AR-13). Der Satz erklärt, warum beide
          Zahlen weit auseinanderliegen dürfen. */}
      <p className="mb-s3 text-meta text-text-secondary">
        {`${spielerTracks.length} ${
          spielerTracks.length === 1 ? "Spieler-Fragment" : "Spieler-Fragmente"
        }`}
        {qualitaet
          ? ` bei ${qualitaet.erwartete_personen} erwarteten Spielern auf dem Feld.`
          : "."}{" "}
        Ein Fragment ist ein Stück Spur, kein Spieler: verliert die Erkennung
        eine Person kurz, beginnt ein neues Fragment mit neuer Nummer. Dieselbe
        Person kann deshalb in mehreren Zeilen stehen.
      </p>
      {hatVerweigerung ? (
        <p className="mb-s3 text-meta text-text-secondary">
          {verweigerungsGrundAbdeckung(qualitaet)}
        </p>
      ) : null}
      {kalibrierungDegradiert ? (
        // `div` statt `p`: der Träger von FokusTooltip ist ein `div`, und der
        // HTML-Parser schließt ein offenes `p` vor einem `div`. Server und
        // Client bauen den Baum dann verschieden, das ist ein Hydrierungs-
        // Fehler. Der Knoten ist ohnehin eine Flex-Zeile und kein Absatz.
        <div className="mb-s3 flex flex-wrap items-center gap-x-s1 gap-y-s2 text-meta text-text-secondary">
          Positionsabgeleitete Kennzahlen (Distanz, Geschwindigkeiten, Sprints)
          <BelastbarTag grund={belastbarGrundKalibrierung(qualitaet)} />
        </div>
      ) : null}
      <div className="overflow-x-auto">
        <table className="w-full min-w-[42rem] border-collapse text-body">
          <thead>
            <tr className="border-b border-hairline">
              <Kopf label="Fragment" k="track_id" kurz="Fragment" />
              <th scope="col" className="py-s2 pr-s3 text-left text-meta text-text-secondary">
                Team
              </th>
              <th scope="col" className="py-s2 pr-s3 text-right text-meta text-text-secondary">
                Abdeckung
              </th>
              <Kopf label="Distanz (m)" k="distanz_m" kurz="Distanz" />
              <Kopf label="Ø (m/s)" k="geschwindigkeit_schnitt_m_s" kurz="Durchschnittsgeschwindigkeit" />
              <Kopf label="Spitze (m/s)" k="geschwindigkeit_spitze_m_s" kurz="Spitzengeschwindigkeit" />
              <th
                scope="col"
                aria-sort={
                  sort.key === "sprints"
                    ? sort.dir === "asc"
                      ? "ascending"
                      : "descending"
                    : "none"
                }
                className="py-s2 text-right"
              >
                <div className="inline-flex items-center justify-end gap-s1">
                  <button
                    type="button"
                    onClick={() => toggle("sprints")}
                    className="inline-flex items-center gap-s1 text-meta text-text-secondary hover:text-text-primary"
                  >
                    Sprints
                    <span aria-hidden className="text-text-muted">
                      {sort.key === "sprints" ? (sort.dir === "asc" ? "▲" : "▼") : "↕"}
                    </span>
                    <span className="sr-only">, sortieren nach Sprint-Anzahl</span>
                  </button>
                  {/* Schwelle aus meta.parameters, kein Zahlenliteral im Code (AR-13).
                      FokusTooltip statt title: auch per Tastatur-Fokus und Touch erreichbar. */}
                  <FokusTooltip
                    className="inline-flex"
                    ariaLabel={
                      sprintSchwelle === null
                        ? "Die Sprint-Schwelle ist unbekannt."
                        : `Als Sprint zählt eine Episode ab ${formatWert(sprintSchwelle, "m/s", 1)}.`
                    }
                    tooltip={
                      sprintSchwelle === null
                        ? "Sprint-Schwelle unbekannt"
                        : `Sprint ab ${formatWert(sprintSchwelle, "m/s", 1)}`
                    }
                  >
                    <span aria-hidden className="cursor-help text-text-muted">
                      ⓘ
                    </span>
                  </FokusTooltip>
                </div>
              </th>
            </tr>
          </thead>
          <tbody>
            {zeilen.map((t) => (
              <tr key={t.track_id} className="border-b border-hairline last:border-b-0">
                <th scope="row" className="py-s2 pr-s3 text-left font-normal">
                  Fragment {t.track_id}
                  {t.manuell_korrigiert ? <ManuellTag /> : null}
                </th>
                <td className="py-s2 pr-s3 text-meta text-text-muted">
                  <div className="flex items-center gap-s2">
                    <span>{teamLabel(t.team)}</span>
                    <button
                      type="button"
                      onClick={() => onKorrektur(t)}
                      disabled={korrekturPending}
                      className="rounded-xs border border-hairline-strong px-s2 text-label-micro text-text-secondary hover:text-text-primary disabled:opacity-50"
                    >
                      Team ändern
                      <span className="sr-only"> für Fragment {t.track_id}</span>
                    </button>
                  </div>
                </td>
                <td className="num py-s2 pr-s3 text-right">
                  <span className="inline-flex items-center justify-end">
                    {prozent(t.abdeckung)}
                    {/* Verweigert die Zeile ihre Kennzahlen, ist der Tag
                        Rauschen: die Verweigerung ist die stärkere Aussage. */}
                    {t.abdeckung_degradiert && !t.kennzahlen_absenz ? (
                      <BelastbarTag grund={belastbarGrundAbdeckung(qualitaet)} />
                    ) : null}
                  </span>
                </td>
                <td className="num py-s2 pr-s3 text-right">
                  {t.kennzahlen_absenz ? (
                    // Der zeilengenaue Satz einmal je Zeile, nicht viermal.
                    <GapZelle kurz="zu wenig Spur" grund={t.kennzahlen_absenz.erklaerung} />
                  ) : (
                    formatWert(t.distanz_m, undefined, 0)
                  )}
                </td>
                <td className="num py-s2 pr-s3 text-right">
                  {t.kennzahlen_absenz ? (
                    <GapZelle kurz="zu wenig Spur" />
                  ) : (
                    formatWert(t.geschwindigkeit_schnitt_m_s, undefined, 1)
                  )}
                </td>
                <td className="num py-s2 pr-s3 text-right">
                  {t.kennzahlen_absenz ? (
                    <GapZelle kurz="zu wenig Spur" />
                  ) : (
                    formatWert(t.geschwindigkeit_spitze_m_s, undefined, 1)
                  )}
                </td>
                <td className="num py-s2 text-right">
                  {t.kennzahlen_absenz ? (
                    <GapZelle kurz="zu wenig Spur" />
                  ) : (
                    formatWert(t.sprints, undefined, 0)
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// --- Ballbesitz- und Ereignis-Panel ----------------------------------------

function TeamPanel({
  team,
  manuelleKorrektur,
  kalibrierungDegradiert,
  qualitaet,
}: {
  team: VisionTeamData;
  manuelleKorrektur: boolean;
  kalibrierungDegradiert: boolean;
  qualitaet: VisionQualitaetParameters | null;
}) {
  return (
    <div className="flex flex-col gap-s4">
      {/* `div` statt `p` aus demselben Grund wie in der Kennzahlen-Tabelle: die
          Tags tragen ein `div`, und ein offenes `p` würde davor geschlossen. */}
      <div className="flex flex-wrap items-center gap-x-s1 gap-y-s2 text-meta text-text-muted">
        Vom Ball-Tracking abgedeckt: {prozent(team.ball_abdeckung_anteil)} der Spielzeit.
        {/* Ballbesitz ist positionsabgeleitet: bei degradierter Kalibrierung
            eingeschränkt belastbar. Der „Manuell korrigiert"-Vermerk zeigt an,
            dass die Aggregate eine manuelle Team-Zuordnung widerspiegeln. */}
        {kalibrierungDegradiert ? (
          <BelastbarTag grund={belastbarGrundKalibrierung(qualitaet)} />
        ) : null}
        {manuelleKorrektur ? <ManuellTag /> : null}
      </div>
      {team.hinweis ? (
        <p className="text-meta text-text-secondary">{team.hinweis}</p>
      ) : null}
      {/* Der Grund steht auf Panel-Ebene, nicht je Zelle: sonst verschwände er,
          sobald der Lauf gar keine Team-Zeile erzeugt hat (Story 8.7). */}
      {team.ball_absenz ? <GapGrund absence={team.ball_absenz} /> : null}
      <div className="grid gap-s4 sm:grid-cols-2">
        {team.teams.map((zeile, index) => (
          <div key={zeile.team} className="rounded-md border border-hairline px-pad-panel py-s3">
            <h4 className="text-heading-panel">{teamName(index)}</h4>
            <dl className="mt-s2 space-y-s2 text-body">
              {/* Ohne belegte Ball-Genauigkeit verweigert das Backend alle drei
                  Zahlen (Story 8.7), der Erklärtext kommt von dort. */}
              <div className="flex items-baseline justify-between gap-s3">
                <dt className="text-meta text-text-secondary">Ballbesitz</dt>
                <dd className="num text-right">
                  {team.ball_absenz ? (
                    <GapZelle kurz="nicht belegt" />
                  ) : (
                    prozent(zeile.ballbesitz_anteil)
                  )}
                </dd>
              </div>
              <div className="flex items-baseline justify-between gap-s3">
                <dt className="text-meta text-text-secondary">
                  Pässe
                  <HeuristikTag />
                </dt>
                <dd className="num text-right">
                  {team.ball_absenz ? (
                    <GapZelle kurz="nicht belegt" />
                  ) : (
                    formatWert(zeile.paesse, undefined, 0)
                  )}
                </dd>
              </div>
              <div className="flex items-baseline justify-between gap-s3">
                <dt className="text-meta text-text-secondary">
                  Schüsse
                  <HeuristikTag />
                </dt>
                <dd className="num text-right">
                  {team.ball_absenz ? (
                    <GapZelle kurz="nicht belegt" />
                  ) : (
                    formatWert(zeile.schuesse, undefined, 0)
                  )}
                </dd>
              </div>
            </dl>
          </div>
        ))}
      </div>
    </div>
  );
}

// --- Heatmaps und Replay über die persistierten Positionen -----------------

function spielerTeamIds(positionen: VisionPosition[]): string[] {
  const ids = new Set<string>();
  for (const p of positionen) {
    if (p.klasse === "spieler" && p.team !== null) {
      ids.add(p.team);
    }
  }
  return [...ids].sort();
}

function HeatmapPanel({ positionen }: { positionen: VisionPosition[] }) {
  const teamIds = useMemo(() => spielerTeamIds(positionen), [positionen]);
  const trackIds = useMemo(() => {
    const ids = new Set<number>();
    for (const p of positionen) {
      if (p.klasse === "spieler") {
        ids.add(p.track_id);
      }
    }
    return [...ids].sort((a, b) => a - b);
  }, [positionen]);

  const punkte = (fuer: (p: VisionPosition) => boolean) =>
    positionen.filter(fuer).map((p) => ({ x: p.x_m, y: p.y_m }));

  return (
    <div className="flex flex-col gap-s5">
      <div>
        <h3 className="text-heading-panel">Heatmaps je Team</h3>
        <div className="mt-s3 grid gap-s5 lg:grid-cols-2">
          {teamIds.map((id, index) => (
            <FeldHeatmap
              key={id}
              punkte={punkte((p) => p.klasse === "spieler" && p.team === id)}
              ariaLabel={`Heatmap ${teamName(index)}`}
              legende={<p className="text-meta text-text-secondary">{teamName(index)}</p>}
            />
          ))}
        </div>
      </div>
      <div>
        <h3 className="text-heading-panel">Heatmaps je Fragment</h3>
        <div className="mt-s3 grid gap-s5 md:grid-cols-2 lg:grid-cols-3">
          {trackIds.map((id) => (
            <FeldHeatmap
              key={id}
              punkte={punkte((p) => p.klasse === "spieler" && p.track_id === id)}
              ariaLabel={`Heatmap Fragment ${id}`}
              legende={<p className="text-meta text-text-secondary">Fragment {id}</p>}
            />
          ))}
        </div>
      </div>
    </div>
  );
}

/** Team-Ids lauf-weit aus den Fragment-Kennzahlen (Story 8.13). Aus dem Fenster
 * gezogen kippte die Kanal-Zuordnung in einem Fenster, in dem nur ein Team
 * vorkommt: dort würde Team B zu Team A. */
function spielerTeamIdsAusTracks(tracks: VisionTrackKennzahl[]): string[] {
  const ids = new Set<string>();
  for (const t of tracks) {
    if (t.klasse === "spieler" && t.team !== null) {
      ids.add(t.team);
    }
  }
  return [...ids].sort();
}

/** Die 2D-Ansicht in Videozeit (Story 8.13): sie folgt dem Frame-Zeiger
 * desselben Players wie das Overlay und zieht ihre Positionen fensterweise,
 * nicht mehr aus dem ungefensterten Slot des Ergebnis-Endpunkts.
 *
 * Eigener `useVideoFrame`-Aufruf auf dem gehobenen Element statt eines Frames
 * aus dem Elternzustand: der Frame ändert sich bis zu 25 mal je Sekunde, und im
 * Elternknoten liefe der ganze Panel-Stapel samt Heatmap-Canvas je Bild neu. */
function ReplayPanel({
  analyseId,
  player,
  teamIds,
}: {
  analyseId: string;
  player: HTMLVideoElement | null;
  teamIds: string[];
}) {
  // Zeitanker, Fenstergröße, Ball-Absenz und Projektions-Hinweis sind Konstanten
  // der Analyse. Einmal gemerkt, überleben sie den Fensterwechsel: sonst fiele
  // der Stauchungs-Hinweis bei jedem kalten Abruf weg und die Bildunterschrift
  // kündigte für die Dauer des Ladens einen Ball an, den es nicht gibt. Die
  // Fenstergröße kommt aus der Antwort selbst und wird nicht aus fenster_s und
  // fps nachgerechnet: das wäre eine zweite Quelle derselben Zahl (AR-13), und
  // Python rundet Halbwerte zur geraden Zahl, `Math.round` immer auf.
  const [basis, setBasis] = useState<{
    quelle: VisionOverlayQuelle;
    fensterFrames: number;
    ballAbsenz: Absence | null;
    projektionHinweis: string | null;
  } | null>(null);

  const frame = useVideoFrame(
    player,
    basis?.quelle.fps ?? null,
    basis?.quelle.start_time_s ?? null
  );
  // Derselbe Raster wie beim Overlay und beim Server. Abgeleitet statt in einem
  // Effekt gesetzt: ein Effekt liefe erst nach dem Bild, und genau dieses Bild
  // zeigte dann ein leeres Feld.
  const fensterStart = basis
    ? Math.floor(Math.max(0, frame) / basis.fensterFrames) * basis.fensterFrames
    : 0;

  const fenster = useVisionPositionen(analyseId, fensterStart, true);
  const fensterDaten = fenster.data?.data.data ?? null;
  const fensterAbsenz = fenster.data?.data.absence ?? null;

  useEffect(() => {
    if (fensterDaten === null) {
      return;
    }
    if (basis === null) {
      setBasis({
        quelle: fensterDaten.quelle,
        fensterFrames: Math.max(
          1,
          fensterDaten.bis_frame - fensterDaten.von_frame + 1
        ),
        ballAbsenz: fensterDaten.ball_absenz ?? null,
        projektionHinweis: fensterDaten.projektion?.hinweis ?? null,
      });
    } else if (basis.ballAbsenz === null && fensterDaten.ball_absenz) {
      // Die Ball-Verweigerung gilt lauf-weit, gemeldet wird sie aber nur von
      // einem Fenster, aus dem tatsächlich Ball-Zeilen entfernt wurden. Trug
      // das erste Fenster keine, erschiene die Erklärung sonst nie und die
      // Bildunterschrift kündigte für den ganzen Besuch einen Ball an.
      setBasis({ ...basis, ballAbsenz: fensterDaten.ball_absenz });
    }
  }, [basis, fensterDaten]);

  // Vorlauf auf das Folgefenster, erst wenn die Basis steht: beim Übertritt liegt
  // es damit im Query-Cache statt in einem kalten Abruf. Das Ergebnis wird hier
  // nicht gelesen, der Cache ist der ganze Zweck.
  useVisionPositionen(
    analyseId,
    fensterStart + (basis?.fensterFrames ?? 0),
    basis !== null
  );

  // Die Team-Ids sind lauf-weit und damit über Fenstergrenzen stabil. Als
  // Einzelwerte in die Abhängigkeiten statt als Array: sonst würde jede neue
  // Array-Identität des Elternknotens die Gruppierung neu rechnen.
  const teamA = teamIds[0] ?? null;
  const teamB = teamIds[1] ?? null;
  const frames = useMemo(
    () => gruppiereFrames(fensterDaten?.positionen ?? [], teamA, teamB),
    [fensterDaten, teamA, teamB]
  );

  // Der laufende Abruf ist ein eigener Zustand: eine Null darf nicht als
  // gemessenes Ergebnis durchgehen (AR-11). Ein gescheiterter Abruf ist kein
  // laufender, sonst stünde „werden geladen …" dauerhaft über dem Fehlergrund.
  const laedt = fensterDaten === null && !fensterAbsenz && !fenster.isError;
  // Der Erklärtext einer Absenz kommt aus dem Backend und wird nie umformuliert
  // (AD-7, UX-DR15). Nur der reine Ladefehler ist eine Aussage der App.
  const grund = fensterAbsenz
    ? fensterAbsenz.erklaerung
    : fenster.isError
      ? `Die Positionen konnten nicht geladen werden: ${
          fenster.error instanceof TypeError
            ? "API nicht erreichbar"
            : fenster.error.message || "Unbekannter Fehler"
        }`
      : null;

  if (grund && basis === null) {
    // Ohne je gelesenen Zeitanker gibt es keine Ansicht, die dem Video folgen
    // könnte. Dann steht der Grund allein, nicht ein leeres Feld daneben.
    return (
      <EmptyState
        title={
          fensterAbsenz
            ? (ABSENZ_TITEL[fensterAbsenz.code] ?? "Keine Daten")
            : "Positionen nicht ladbar"
        }
        description={grund}
      />
    );
  }

  return (
    <div className="flex flex-col gap-s3">
      {/* Der Stauchungs-Hinweis steht sichtbar über der Fläche und kommt
          unverändert aus dem Backend (AD-7, UX-DR15): die Zahlen darin sind am
          Referenzvideo gemessen, nicht an diesem Lauf. */}
      {basis?.projektionHinweis ? (
        <p className="text-meta text-text-secondary">{basis.projektionHinweis}</p>
      ) : null}
      <FeldReplay
        frame={frame}
        frames={frames}
        // Ohne bekannte Team-Ids (der Kennzahlen-Slot trägt seine Absenz)
        // steht jede Markierung im neutralen Kanal. Eine Legende, die dann
        // weiter zwei Teams benennt, wäre ein Schlüssel ohne Schloss.
        teams={teamIds.length > 0 ? { a: teamName(0), b: teamName(1) } : null}
        // Ob der Lauf überhaupt einen Ball zeigt, ist eine lauf-weite Aussage.
        // Aus dem Fenster gezogen kippte sie von Fenster zu Fenster.
        hatBall={basis !== null && basis.ballAbsenz === null}
        laedt={laedt}
        // Absenz oder Ladefehler dieses Fensters: die Ansicht zeigt dann kein
        // Ergebnis, also darf die Statuszeile auch keins zählen (AR-11).
        ohneFenster={grund !== null}
        // Ohne Player gibt es keinen Frame-Zeiger mehr. `useVideoFrame` behält
        // seinen letzten Wert, und die Ansicht zeigte dessen Markierungen als
        // aktuellen Moment weiter, während das Video-Panel darüber bereits
        // meldet, dass es nichts abspielt.
        ohnePlayer={player === null}
      />
      {/* Die Ball-Zeilen fehlen im Fenster, das Replay kann keinen Ball zeigen
          (Story 8.7). Der Erklärtext dazu kommt aus dem Backend. */}
      {basis?.ballAbsenz ? (
        <p className="text-meta text-text-secondary">{basis.ballAbsenz.erklaerung}</p>
      ) : null}
      {grund ? <p className="text-meta text-text-secondary">{grund}</p> : null}
    </div>
  );
}

// --- Panel-Rahmen -----------------------------------------------------------

function Panel({
  titel,
  children,
}: {
  titel: string;
  children: ReactNode;
}) {
  return (
    <section className="rounded-lg border border-hairline">
      <header className="border-b border-hairline px-pad-panel py-s3">
        <h2 className="text-heading-panel">{titel}</h2>
      </header>
      <div className="px-pad-panel py-s4">{children}</div>
    </section>
  );
}

/** Das hochgeladene Original (Story 8.11): der Beleg neben den Zahlen.
 *
 * Kein Query-Hook: der Browser lädt über `src` und spricht dabei den
 * Range-Vertrag des Endpunkts. Ein `useQuery` zöge die Datei in den
 * Query-Cache und umginge genau diesen Vertrag. Kein Selbststart, keine
 * Schleife, kein Stummschalten: nichts bewegt sich ohne Auslösung durch die
 * Nutzerin (UX-DR13, UX-DR17).
 *
 * Mit `overlayAktiv` liegen die Track-Boxen des gerade gezeigten Frames darüber
 * (Story 8.12). Fällt das Overlay aus, bleibt der Player unverändert bedienbar
 * und der deutsche Grund steht darunter: das Video ist die Zusage aus Story
 * 8.11, ein fehlendes Overlay darf sie nicht zurücknehmen.
 *
 * Das `<video>`-Element selbst liegt seit Story 8.13 im Elternknoten, damit ein
 * Geschwister-Panel demselben Element folgen kann. Nur das Element wandert
 * hoch, es ändert sich genau einmal; der Frame-Zeiger bleibt hier.
 */
function VideoPanel({
  analyseId,
  overlayAktiv,
  player,
  setPlayer,
}: {
  analyseId: string;
  overlayAktiv: boolean;
  player: HTMLVideoElement | null;
  setPlayer: (element: HTMLVideoElement | null) => void;
}) {
  // Der Player meldet einen Ladefehler nur über `error`: der Fallback-Text im
  // Element greift ausschließlich bei Browsern ohne <video>-Unterstützung. Ohne
  // diesen Zustand bliebe ein 404 (Datei gelöscht) oder ein unlesbarer Container
  // ein leerer Rahmen ohne Grund, also genau die stumme Leerfläche, die UX-DR14
  // ausschließt.
  const [fehler, setFehler] = useState(false);
  // Quellgeometrie, Bildrate, Fenstergröße, Halte-Fenster, erwartete Personenzahl
  // und die Ball-Absenz sind Konstanten der Analyse. Einmal gemerkt, überleben sie
  // den Fensterwechsel: sonst fielen Overlay, Statusleiste und Legende bei jedem
  // kalten Abruf weg, der Halte-Satz verlöre seine Dauer und die Legende zeigte
  // für die Dauer des Ladens einen Ball-Eintrag, den es in diesem Lauf nicht gibt.
  // Die Fenstergröße kommt aus der Antwort selbst und wird nicht aus fenster_s
  // und fps nachgerechnet: das wäre eine zweite Quelle derselben Zahl (AR-13),
  // und Python rundet Halbwerte zur geraden Zahl, `Math.round` immer auf.
  const [basis, setBasis] = useState<{
    quelle: VisionOverlayQuelle;
    fensterFrames: number;
    halteFensterS: number | null;
    erwartetePersonen: number | null;
    ballAbsenz: Absence | null;
  } | null>(null);

  const frame = useVideoFrame(
    player,
    basis?.quelle.fps ?? null,
    basis?.quelle.start_time_s ?? null
  );
  // Der Fensteranfang rastet auf dieselben Blöcke ein wie der Server. Abgeleitet
  // statt in einem Effekt gesetzt: ein Effekt liefe erst nach dem Bild, und
  // genau dieses Bild zeigte dann keine Boxen und meldete "0 gemessene".
  const fensterStart = basis
    ? Math.floor(Math.max(0, frame) / basis.fensterFrames) * basis.fensterFrames
    : 0;

  const overlay = useVisionOverlay(analyseId, fensterStart, overlayAktiv);
  const overlayDaten = overlay.data?.data.data ?? null;
  const overlayAbsenz = overlay.data?.data.absence ?? null;
  const overlayParameter = overlay.data?.meta.parameters;
  const fenster =
    overlayParameter && "overlay" in overlayParameter ? overlayParameter.overlay : null;
  const erwartetePersonen =
    overlayParameter && "qualitaet" in overlayParameter
      ? overlayParameter.qualitaet.erwartete_personen
      : null;

  useEffect(() => {
    if (basis === null && overlayDaten) {
      setBasis({
        quelle: overlayDaten.quelle,
        fensterFrames: Math.max(
          1,
          overlayDaten.bis_frame - overlayDaten.von_frame + 1
        ),
        halteFensterS: fenster?.halte_fenster_s ?? null,
        erwartetePersonen,
        ballAbsenz: overlayDaten.ball_absenz ?? null,
      });
    }
  }, [basis, overlayDaten, fenster, erwartetePersonen]);

  // Vorlauf auf das Folgefenster, erst wenn die Basis steht: beim Übertritt liegt
  // es damit im Query-Cache statt in einem kalten Abruf. Das Ergebnis wird hier
  // nicht gelesen, der Cache ist der ganze Zweck.
  useVisionOverlay(
    analyseId,
    fensterStart + (basis?.fensterFrames ?? 0),
    overlayAktiv && basis !== null
  );

  const boxenJeFrame = useMemo(() => {
    const jeFrame = new Map<number, VisionOverlayBox[]>();
    for (const box of overlayDaten?.boxen ?? []) {
      const liste = jeFrame.get(box.frame);
      if (liste) {
        liste.push(box);
      } else {
        jeFrame.set(box.frame, [box]);
      }
    }
    return jeFrame;
  }, [overlayDaten]);

  if (fehler) {
    return (
      <Panel titel="Video">
        <EmptyState
          title="Video nicht abspielbar"
          description="Entweder liegt die Videodatei dieser Analyse nicht mehr vor, oder der Browser kann den hochgeladenen Container nicht wiedergeben."
        />
      </Panel>
    );
  }

  // Vor dem Versatz der Präsentations-Zeitachse liegt kein Bild des Laufs. Dort
  // die Boxen von Frame 0 zu zeigen behauptete eine Messung für ein Bild, das
  // der Job nie gesehen hat.
  const vorLauf = frame < 0;
  const boxen = vorLauf ? [] : (boxenJeFrame.get(frame) ?? []);
  // Der Ball zählt nicht gegen die erwartete Personenzahl (Story 8.7, er
  // erscheint ohnehin nur bei belegter Ball-Güte).
  const personen = boxen.filter((box) => box.klasse !== "ball");
  const gemessen = personen.filter((box) => !box.ueberbrueckt).length;
  const ueberbrueckt = personen.length - gemessen;
  const zeigtOverlay = overlayAktiv && basis !== null;
  // Der laufende Abruf ist ein eigener Zustand: eine Null darf nicht als
  // gemessenes Ergebnis durchgehen (AR-11). Ein gescheiterter Abruf ist kein
  // laufender: ohne diesen Ausschluss stünde „werden geladen …" dauerhaft über
  // dem Fehlergrund, der direkt darunter das Gegenteil sagt.
  const fensterLaedt =
    zeigtOverlay && overlayDaten === null && !overlayAbsenz && !overlay.isError;
  // Erstabruf: bis die Basis steht, ist noch nichts über die Überlagerung
  // bekannt. „Ohne Analyse-Überlagerung" wäre hier eine Aussage über einen
  // Zustand, der gerade lädt.
  const erstLaedt =
    overlayAktiv && basis === null && !overlayAbsenz && !overlay.isError;
  // Die Zahlen gelten für genau diesen Frame, nie über die Zeit aufsummiert, und
  // sie zählen Markierungen und keine Spieler: ob die Boxen verschiedene richtige
  // Personen sind, ist ohne Ground Truth nicht belegbar.
  const statusText = fensterLaedt
    ? "Markierungen werden geladen …"
    : vorLauf
      ? "Vor dem ersten Bild des Laufs: keine Markierungen."
      : `Frame ${frame}: ${gemessen} gemessene und ${ueberbrueckt} überbrückte Markierungen` +
        (basis?.erwartetePersonen == null
          ? "."
          : ` bei ${basis.erwartetePersonen} erwarteten Personen auf dem Feld.`);
  // Das Halte-Fenster kommt aus meta.parameters, nie als Zahlenliteral aus dem
  // Code (AR-13).
  const halteSatz =
    "Eine überbrückte Markierung hält die letzte bekannte Box" +
    (basis?.halteFensterS == null
      ? ""
      : ` für höchstens ${formatWert(basis.halteFensterS, "s", 1)}`) +
    " und belegt in diesem Frame keine Detektion. Sie ist an der dünneren, " +
    "gestrichelten Umrandung erkennbar.";
  // Der Erklärtext einer Absenz kommt aus dem Backend und wird nie umformuliert
  // (AD-7, UX-DR15). Nur der reine Ladefehler ist eine Aussage der App.
  const overlayGrund = !overlayAktiv
    ? null
    : overlayAbsenz
      ? overlayAbsenz.erklaerung
      : overlay.isError
        ? `Die Markierungen konnten nicht geladen werden: ${
            overlay.error instanceof TypeError
              ? "API nicht erreichbar"
              : overlay.error.message || "Unbekannter Fehler"
          }`
        : null;

  // Vollbild geht auf die Bühne, nie auf das <video>: der native Vollbild-Knopf
  // hebt allein das Element in den Top-Layer und ließe das Geschwister-SVG samt
  // Statusleiste und Legende zurück. Deshalb trägt der Player `nofullscreen` und
  // der Knopf daneben schaltet den ganzen Panel-Inhalt. Kennt der Browser kein
  // Container-Vollbild, erscheint der Knopf nicht und der Player bleibt, wie er ist.
  const buehne = useRef<HTMLDivElement | null>(null);
  const [vollbild, setVollbild] = useState(false);
  // Erst im Effekt gelesen: `document` existiert beim Server-Rendern nicht, und
  // ein direkt gelesener Wert wiche beim Hydrieren ab.
  const [vollbildMoeglich, setVollbildMoeglich] = useState(false);
  useEffect(() => {
    setVollbildMoeglich(document.fullscreenEnabled);
    const merke = () => setVollbild(document.fullscreenElement === buehne.current);
    document.addEventListener("fullscreenchange", merke);
    return () => document.removeEventListener("fullscreenchange", merke);
  }, []);
  // Der Browser darf den Wunsch ablehnen (Berechtigung, fehlende Nutzer-Geste).
  // Dann bleibt alles, wie es ist: der Zustand kommt ausschließlich aus dem
  // fullscreenchange-Ereignis und nie aus der Annahme, der Aufruf sei geglückt.
  const schalteVollbild = () => {
    const ziel = buehne.current;
    if (document.fullscreenElement) {
      void document.exitFullscreen().catch(() => undefined);
    } else if (ziel) {
      void ziel.requestFullscreen().catch(() => undefined);
    }
  };

  const videoKnoten = (
    <video
      controls
      // Zwei Vollbild-Wege mit verschiedenem Ergebnis wären eine Falle: der
      // native Knopf zeigt das Video ohne Markierungen, der eigene mit.
      controlsList="nofullscreen"
      preload="metadata"
      ref={setPlayer}
      src={`/api/vision/analyses/${encodeURIComponent(analyseId)}/video`}
      onError={() => setFehler(true)}
      className={cn(
        "w-full max-w-[48rem] rounded-lg",
        // Im Vollbild bestimmt die Höhe die Größe, die Breite folgt dem
        // Seitenverhältnis. Der Wrapper schrumpft dadurch exakt auf das Bild,
        // und das absolut gesetzte SVG deckt sich weiter mit ihm.
        vollbild && "max-h-[85vh] w-auto max-w-none rounded-none"
      )}
    >
      Dieser Browser kann das Video nicht wiedergeben.
    </video>
  );

  return (
    <Panel titel="Video">
      {/* Die Bühne trägt den ganzen Panel-Inhalt und nicht nur das Bild: im
          Vollbild müssen Statusleiste, Legende, Halte-Satz und ein etwaiger
          Absenz-Grund mitkommen. Ohne sie stünden gestrichelte und durchgezogene
          Boxen ohne Erklärung nebeneinander, und ein ausgefallenes Overlay wäre
          eine stumme Leerfläche (UX-DR14). */}
      <div
        ref={buehne}
        className={cn(
          vollbild &&
            "flex h-full w-full flex-col items-center justify-center gap-s3 overflow-auto bg-surface-1 p-s5"
        )}
      >
        {overlayAktiv ? (
          // `flex` statt eines reinen Blocks: als Inline-Element setzte das
          // <video> sonst eine Grundlinien-Lücke unter sich, und das absolut
          // gesetzte SVG wäre um genau diese Lücke höher als das Bild.
          <div
            className={cn(
              "relative flex w-full max-w-[48rem]",
              vollbild && "w-auto max-w-none"
            )}
          >
            {videoKnoten}
            {zeigtOverlay ? (
              <VideoOverlay
                breite={basis.quelle.breite}
                hoehe={basis.quelle.hoehe}
                boxen={boxen}
              />
            ) : null}
          </div>
        ) : (
          videoKnoten
        )}

      {zeigtOverlay ? (
        <div className="mt-s3 flex flex-col gap-s3">
          {/* Keine aria-live-Region: der Text ändert sich bis zu 25 mal je
              Sekunde und würde als Ansage nur lärmen. */}
          <p className="num text-meta text-text-muted">{statusText}</p>
          {/* Die ersten drei Einträge zeigen den Team-Kanal (Fußpunkt-Form plus
              Farbe), der vierte den davon unabhängigen Messstatus-Kanal
              (Strichmuster der Umrandung). */}
          <div className="flex flex-wrap items-center gap-s6 text-meta text-text-secondary">
            <span className="flex items-center gap-s2">
              <span aria-hidden className="inline-block size-[9px] rounded-full bg-accent" />
              {teamName(0)}
            </span>
            <span className="flex items-center gap-s2">
              <span
                aria-hidden
                className="inline-block size-[9px] rounded-full border-[1.5px] border-text-primary bg-surface-2"
              />
              {teamName(1)}
            </span>
            <span className="flex items-center gap-s2">
              <span
                aria-hidden
                className="inline-block size-[9px] rounded-full border-[1.5px] border-dashed border-text-muted bg-surface-2"
              />
              ohne Team
            </span>
            {basis?.ballAbsenz ? null : (
              <span className="flex items-center gap-s2">
                <span
                  aria-hidden
                  className="inline-block size-[9px] border-[1.5px] border-text-secondary"
                />
                Ball
              </span>
            )}
            <span className="flex items-center gap-s2">
              <span
                aria-hidden
                className="inline-block h-0 w-[14px] border-t border-dashed border-text-secondary"
              />
              überbrückt
            </span>
          </div>
          <p className="text-meta text-text-secondary">{halteSatz}</p>
          {/* Ohne belegte Ball-Genauigkeit entfernt die API die Ball-Zeilen
              (Story 8.7). Der Erklärtext dazu kommt aus dem Backend. */}
          {basis?.ballAbsenz ? (
            <p className="text-meta text-text-secondary">
              {basis.ballAbsenz.erklaerung}
            </p>
          ) : null}
        </div>
      ) : null}

        {overlayGrund ? (
          <p className="mt-s3 text-meta text-text-secondary">{overlayGrund}</p>
        ) : null}

        {vollbildMoeglich ? (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={schalteVollbild}
            className="mt-s3"
          >
            {vollbild ? "Vollbild verlassen" : "Vollbild mit Markierungen"}
          </Button>
        ) : null}

        <p className="mt-s3 text-meta text-text-muted">
          {zeigtOverlay
            ? "Die Wiedergabe zeigt das hochgeladene Original mit den Markierungen des Laufs darüber. Der Knopf „Vollbild mit Markierungen“ nimmt sie mit, der Vollbild-Knopf des Players ist deshalb abgeschaltet."
            : erstLaedt
              ? "Die Wiedergabe zeigt das hochgeladene Original, die Markierungen des Laufs werden geladen."
              : "Die Wiedergabe zeigt das hochgeladene Original ohne Analyse-Überlagerung."}{" "}
          Ob sich der Container abspielen lässt, entscheidet der Browser.
        </p>
      </div>
    </Panel>
  );
}

function ErgebnisSkeleton() {
  return (
    <div className="mt-s5 flex flex-col gap-s5">
      <p role="status" className="sr-only">
        Ergebnisse werden geladen …
      </p>
      <Skeleton className="h-[200px] w-full rounded-lg" />
      <Skeleton className="h-[160px] w-full rounded-lg" />
      <Skeleton className="aspect-[105/68] w-full max-w-[48rem] rounded-lg" />
    </div>
  );
}

export function Ergebnisansicht({ analyseId }: { analyseId: string }) {
  const query = useVisionErgebnis(analyseId);

  // Das <video>-Element als State und nicht als Ref: erst dadurch rendern die
  // Panels neu, sobald es im DOM steht, und ihre Frame-Zeiger laufen an. Es
  // liegt hier, damit Video-Panel und 2D-Ansicht demselben Element folgen. Nur
  // das Element wandert hoch, es ändert sich genau einmal — der Frame bleibt in
  // den Panels, sonst liefe der ganze Stapel bis zu 25 mal je Sekunde neu.
  const [player, setPlayer] = useState<HTMLVideoElement | null>(null);

  // aria-live-Ansage je Korrektur (UX-DR16, Muster pruef-queue): die laufende
  // Nummer macht identische Texte erneut ansagbar.
  const [ansage, setAnsage] = useState<string | null>(null);
  const ansageNr = useRef(0);
  const announce = (text: string) => {
    ansageNr.current += 1;
    setAnsage(`${text} (${ansageNr.current})`);
  };
  const korrektur = useTeamKorrektur(analyseId, announce);
  // Der Track, dessen Team der Dialog gerade ändert (null = Dialog zu).
  const [korrekturKandidat, setKorrekturKandidat] = useState<VisionTrackKennzahl | null>(
    null
  );

  const zurueck = (
    <Link href="/video-analyse" className="text-meta text-accent-text hover:underline">
      ← Zur Analysenliste
    </Link>
  );

  const kopf = (
    <div className="flex flex-col gap-s1">
      {zurueck}
      <h1 className="text-heading-page">Ergebnisse der Analyse</h1>
      <p className="num text-meta text-text-muted">{analyseId}</p>
    </div>
  );

  if (query.isPending) {
    return (
      <div>
        {kopf}
        <ErgebnisSkeleton />
      </div>
    );
  }

  if (query.isError) {
    const text =
      query.error instanceof TypeError
        ? "API nicht erreichbar"
        : query.error instanceof Error && query.error.message
          ? query.error.message
          : "Unbekannter Fehler";
    return (
      <div>
        {kopf}
        <div className="mt-s5">
          <p className="text-meta text-r-bad-text">{text}</p>
          <Button className="mt-s2" size="sm" variant="outline" onClick={() => void query.refetch()}>
            Erneut laden
          </Button>
        </div>
      </div>
    );
  }

  const daten = query.data.data;
  const parameters = query.data.meta.parameters;
  const sprintSchwelle =
    parameters && "aggregation" in parameters
      ? parameters.aggregation.sprint_min_geschwindigkeit_m_s
      : null;
  const qualitaet: VisionQualitaetParameters | null =
    parameters && "qualitaet" in parameters ? parameters.qualitaet : null;
  const guete: VisionGueteData | null = daten.guete.data ?? null;
  const kalibrierungDegradiert = guete?.kalibrierung_degradiert ?? false;
  const manuelleKorrektur = daten.manuelle_korrektur;

  const kandidatTeam = korrekturKandidat?.team ?? null;
  const setzeKorrektur = (team: "a" | "b" | null) => {
    if (!korrekturKandidat) {
      return;
    }
    korrektur.mutate(
      { trackId: korrekturKandidat.track_id, team },
      { onSuccess: () => setKorrekturKandidat(null) }
    );
  };
  // Beim Öffnen für einen neuen Track einen alten Fehler wegräumen, sonst hinge
  // er stale am Dialog. Der Fehler wird sichtbar im Dialog gezeigt (nicht nur an
  // die aria-live-Region gemeldet), sonst bliebe der Dialog nach einem Fehler
  // stumm offen und sehende Nutzer klickten erneut.
  const oeffneKorrektur = (track: VisionTrackKennzahl) => {
    korrektur.reset();
    setKorrekturKandidat(track);
  };
  const korrekturFehler = korrektur.isError
    ? korrektur.error instanceof TypeError
      ? "API nicht erreichbar"
      : korrektur.error.message || "Unbekannter Fehler"
    : null;

  if (daten.zustand !== "tracking_fertig") {
    // Kein fertiger Lauf: Status plus Neustart-Affordanz statt der Panels.
    // Alle drei Slots tragen denselben not_covered-Text. Das Video liegt seit
    // dem Upload und ist auch während des Laufs abspielbar (Story 8.11), es
    // steht deshalb vor dem Leerzustand statt hinter diesem Ausstieg.
    const grund = daten.kennzahlen.absence?.erklaerung ?? "Der Voll-Lauf ist nicht abgeschlossen.";
    return (
      <div>
        {kopf}
        <div className="mt-s5 flex flex-col gap-s5">
          {/* Vor tracking_fertig gibt es kein Track-Artefakt: Player wie in
              Story 8.11, kein Overlay und kein Abruf. */}
          <VideoPanel
            analyseId={analyseId}
            overlayAktiv={false}
            player={player}
            setPlayer={setPlayer}
          />
          <EmptyState
            title={NICHT_FERTIG_TITEL[daten.zustand] ?? "Ergebnisse noch nicht verfügbar"}
            description={grund}
            hint={
              <Link href="/video-analyse" className="text-accent-text hover:underline">
                Zur Analysenliste, dort lässt sich der Voll-Lauf starten oder neu starten
              </Link>
            }
          />
        </div>
      </div>
    );
  }

  return (
    <div>
      {kopf}
      <div className="mt-s5 flex flex-col gap-s5">
        <VideoPanel
          analyseId={analyseId}
          overlayAktiv
          player={player}
          setPlayer={setPlayer}
        />

        <GuetePanel
          guete={guete}
          absence={daten.guete.absence ?? null}
          qualitaet={qualitaet}
          veralteteKorrekturen={daten.veraltete_korrekturen}
        />

        <Panel titel="Track-Fragmente">
          {daten.kennzahlen.data ? (
            <KennzahlenTabelle
              tracks={daten.kennzahlen.data.tracks}
              sprintSchwelle={sprintSchwelle}
              qualitaet={qualitaet}
              kalibrierungDegradiert={kalibrierungDegradiert}
              onKorrektur={oeffneKorrektur}
              korrekturPending={korrektur.isPending}
            />
          ) : daten.kennzahlen.absence ? (
            <Gapbox absence={daten.kennzahlen.absence} />
          ) : null}
        </Panel>

        <Panel titel="Ballbesitz und Ereignisse">
          {daten.team.data ? (
            <TeamPanel
              team={daten.team.data}
              manuelleKorrektur={manuelleKorrektur}
              kalibrierungDegradiert={kalibrierungDegradiert}
              qualitaet={qualitaet}
            />
          ) : daten.team.absence ? (
            <Gapbox absence={daten.team.absence} />
          ) : null}
        </Panel>

        <Panel titel="Heatmaps">
          {daten.positionen.data ? (
            daten.positionen.data.positionen.length > 0 ? (
              <HeatmapPanel positionen={daten.positionen.data.positionen} />
            ) : (
              <EmptyState
                title="Keine Positionsdaten"
                description="Der Lauf hat keine Feldpositionen erzeugt, aus denen sich Heatmaps bilden ließen."
              />
            )
          ) : daten.positionen.absence ? (
            <Gapbox absence={daten.positionen.absence} />
          ) : null}
        </Panel>

        <Panel titel="2D-Feld-Replay">
          {/* Hängt seit Story 8.13 nicht mehr am ungefensterten Positionen-Slot,
              sondern am eigenen Fenster-Endpunkt: die Ansicht zeigt den Moment
              des Videos, nicht den ganzen Lauf. Die Team-Ids kommen lauf-weit
              aus den Fragment-Kennzahlen, damit die Kanal-Zuordnung über
              Fenstergrenzen stabil bleibt. */}
          <ReplayPanel
            analyseId={analyseId}
            player={player}
            teamIds={spielerTeamIdsAusTracks(daten.kennzahlen.data?.tracks ?? [])}
          />
        </Panel>
      </div>

      {/* Live-Region immer gemountet, damit jede Korrektur-Ansage zuverlässig
          vorgelesen wird (aria-live reagiert nur auf Textänderung). */}
      <p role="status" aria-live="polite" className="sr-only">
        {ansage}
      </p>

      <Dialog
        open={korrekturKandidat !== null}
        onOpenChange={(offen) => {
          if (!offen && !korrektur.isPending) {
            setKorrekturKandidat(null);
          }
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {korrekturKandidat
                ? `Team ändern: Fragment ${korrekturKandidat.track_id}`
                : "Team ändern"}
            </DialogTitle>
            <DialogDescription>
              {/* Bei verweigerten Ball-Zahlen wäre „rechnet Ballbesitz neu" eine
                  Zusage, die die Ansicht nicht einlöst (Story 8.7). */}
              Aktuell zugeordnet: {teamLabel(kandidatTeam)}. Die Korrektur rechnet die
              Team-Aggregate{" "}
              {daten.team.data?.ball_absenz
                ? "(Heatmaps; Ballbesitz, Pässe und Schüsse bleiben ohne belegte Ball-Genauigkeit verweigert)"
                : "(Ballbesitz, Pässe, Schüsse, Heatmaps)"}{" "}
              neu; die Roh-Tracks und die Spielermetriken bleiben unverändert.
            </DialogDescription>
          </DialogHeader>
          {korrekturFehler ? (
            <p className="text-meta text-r-bad-text">{korrekturFehler}</p>
          ) : null}
          <DialogFooter className="sm:justify-between">
            <Button
              size="sm"
              variant="ghost"
              disabled={korrektur.isPending}
              onClick={() => setzeKorrektur(null)}
            >
              Zurücksetzen
            </Button>
            <div className="flex gap-s2">
              <Button
                size="sm"
                variant={kandidatTeam === "a" ? "default" : "outline"}
                disabled={korrektur.isPending}
                onClick={() => setzeKorrektur("a")}
              >
                {teamName(0)}
              </Button>
              <Button
                size="sm"
                variant={kandidatTeam === "b" ? "default" : "outline"}
                disabled={korrektur.isPending}
                onClick={() => setzeKorrektur("b")}
              >
                {teamName(1)}
              </Button>
            </div>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}

// --- Qualitäts-Kennzeichnung (Story 8.5) ------------------------------------

/** Track-Abdeckung gesamt und Kalibrierungsgüte des Laufs plus der Vermerk für
 * veraltete Korrekturen. Die Degradations-Flags kommen aus dem Backend
 * (guete-Slot), die Schwellen aus meta.parameters.qualitaet — kein
 * Zahlenliteral im Code (AR-13). */
function GuetePanel({
  guete,
  absence,
  qualitaet,
  veralteteKorrekturen,
}: {
  guete: VisionGueteData | null;
  absence: Absence | null;
  qualitaet: VisionQualitaetParameters | null;
  veralteteKorrekturen: number;
}) {
  const veraltetVermerk =
    veralteteKorrekturen > 0 ? (
      <p className="text-meta text-text-secondary">
        {veralteteKorrekturen === 1
          ? "Eine gespeicherte Team-Korrektur stammt aus einem früheren Lauf und ist nach dem Neu-Lauf nicht mehr anwendbar. Sie wird nur vermerkt, nicht angewandt."
          : `${veralteteKorrekturen} gespeicherte Team-Korrekturen stammen aus einem früheren Lauf und sind nach dem Neu-Lauf nicht mehr anwendbar. Sie werden nur vermerkt, nicht angewandt.`}
      </p>
    ) : null;

  return (
    <Panel titel="Qualität">
      {guete ? (
        <dl className="grid gap-s4 sm:grid-cols-2">
          <div className="flex items-baseline justify-between gap-s3">
            <dt className="flex flex-wrap items-center gap-x-s1 text-meta text-text-secondary">
              Track-Abdeckung gesamt
              {guete.track_abdeckung_degradiert ? (
                <BelastbarTag grund={belastbarGrundAbdeckung(qualitaet)} />
              ) : null}
            </dt>
            <dd className="num text-right">{prozent(guete.track_abdeckung_gesamt)}</dd>
          </div>
          <div className="flex items-baseline justify-between gap-s3">
            <dt className="flex flex-wrap items-center gap-x-s1 text-meta text-text-secondary">
              Reprojektionsfehler auf den eigenen Passpunkten
              {guete.kalibrierung_degradiert ? (
                <BelastbarTag grund={belastbarGrundKalibrierung(qualitaet)} />
              ) : null}
            </dt>
            <dd className="num text-right">{meter(guete.reprojektionsfehler_meter)}</dd>
          </div>
        </dl>
      ) : absence ? (
        <Gapbox absence={absence} />
      ) : null}
      {veraltetVermerk ? <div className="mt-s4">{veraltetVermerk}</div> : null}
    </Panel>
  );
}
