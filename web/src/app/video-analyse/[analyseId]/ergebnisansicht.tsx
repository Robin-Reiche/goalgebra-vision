"use client";

import Link from "next/link";
import { useMemo, useRef, useState, type ReactNode } from "react";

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
import {
  useTeamKorrektur,
  useVisionErgebnis,
  type Absence,
  type VisionGueteData,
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

function belastbarGrundKalibrierung(
  qualitaet: VisionQualitaetParameters | null
): string {
  return qualitaet
    ? `Der Reprojektionsfehler der Feldkalibrierung überschreitet ${meter(
        qualitaet.reprojektionsfehler_max_meter
      )}. Alle positionsabgeleiteten Kennzahlen (Distanz, Geschwindigkeiten, Ballbesitz, Heatmaps) sind eingeschränkt belastbar.`
    : "Der Reprojektionsfehler der Feldkalibrierung überschreitet die Belastbarkeitsschwelle.";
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
  track_id: "Track",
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
        title="Keine Track-Kennzahlen"
        description="Der Lauf hat keine Spieler-Tracks erzeugt, deren Laufleistung sich zeigen ließe."
      />
    );
  }

  return (
    <div>
      <p role="status" aria-live="polite" className="sr-only">
        {sortAnsage}
      </p>
      {kalibrierungDegradiert ? (
        <p className="mb-s3 flex flex-wrap items-center gap-x-s1 gap-y-s2 text-meta text-text-secondary">
          Positionsabgeleitete Kennzahlen (Distanz, Geschwindigkeiten, Sprints)
          <BelastbarTag grund={belastbarGrundKalibrierung(qualitaet)} />
        </p>
      ) : null}
      <div className="overflow-x-auto">
        <table className="w-full min-w-[42rem] border-collapse text-body">
          <thead>
            <tr className="border-b border-hairline">
              <Kopf label="Track" k="track_id" kurz="Track" />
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
                  Track {t.track_id}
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
                      <span className="sr-only"> für Track {t.track_id}</span>
                    </button>
                  </div>
                </td>
                <td className="num py-s2 pr-s3 text-right">
                  <span className="inline-flex items-center justify-end">
                    {prozent(t.abdeckung)}
                    {t.abdeckung_degradiert ? (
                      <BelastbarTag grund={belastbarGrundAbdeckung(qualitaet)} />
                    ) : null}
                  </span>
                </td>
                <td className="num py-s2 pr-s3 text-right">{formatWert(t.distanz_m, undefined, 0)}</td>
                <td className="num py-s2 pr-s3 text-right">
                  {formatWert(t.geschwindigkeit_schnitt_m_s, undefined, 1)}
                </td>
                <td className="num py-s2 pr-s3 text-right">
                  {formatWert(t.geschwindigkeit_spitze_m_s, undefined, 1)}
                </td>
                <td className="num py-s2 text-right">{formatWert(t.sprints, undefined, 0)}</td>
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
      <p className="flex flex-wrap items-center gap-x-s1 gap-y-s2 text-meta text-text-muted">
        Vom Ball-Tracking abgedeckt: {prozent(team.ball_abdeckung_anteil)} der Spielzeit.
        {/* Ballbesitz ist positionsabgeleitet: bei degradierter Kalibrierung
            eingeschränkt belastbar. Der „Manuell korrigiert"-Vermerk zeigt an,
            dass die Aggregate eine manuelle Team-Zuordnung widerspiegeln. */}
        {kalibrierungDegradiert ? (
          <BelastbarTag grund={belastbarGrundKalibrierung(qualitaet)} />
        ) : null}
        {manuelleKorrektur ? <ManuellTag /> : null}
      </p>
      {team.hinweis ? (
        <p className="text-meta text-text-secondary">{team.hinweis}</p>
      ) : null}
      <div className="grid gap-s4 sm:grid-cols-2">
        {team.teams.map((zeile, index) => (
          <div key={zeile.team} className="rounded-md border border-hairline px-pad-panel py-s3">
            <h4 className="text-heading-panel">{teamName(index)}</h4>
            <dl className="mt-s2 space-y-s2 text-body">
              <div className="flex items-baseline justify-between gap-s3">
                <dt className="text-meta text-text-secondary">Ballbesitz</dt>
                <dd className="num text-right">{prozent(zeile.ballbesitz_anteil)}</dd>
              </div>
              <div className="flex items-baseline justify-between gap-s3">
                <dt className="text-meta text-text-secondary">
                  Pässe
                  <HeuristikTag />
                </dt>
                <dd className="num text-right">{formatWert(zeile.paesse, undefined, 0)}</dd>
              </div>
              <div className="flex items-baseline justify-between gap-s3">
                <dt className="text-meta text-text-secondary">
                  Schüsse
                  <HeuristikTag />
                </dt>
                <dd className="num text-right">{formatWert(zeile.schuesse, undefined, 0)}</dd>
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
        <h3 className="text-heading-panel">Heatmaps je Track</h3>
        <div className="mt-s3 grid gap-s5 md:grid-cols-2 lg:grid-cols-3">
          {trackIds.map((id) => (
            <FeldHeatmap
              key={id}
              punkte={punkte((p) => p.klasse === "spieler" && p.track_id === id)}
              ariaLabel={`Heatmap Track ${id}`}
              legende={<p className="text-meta text-text-secondary">Track {id}</p>}
            />
          ))}
        </div>
      </div>
    </div>
  );
}

function ReplayPanel({ positionen }: { positionen: VisionPosition[] }) {
  const teamIds = useMemo(() => spielerTeamIds(positionen), [positionen]);
  const frames = useMemo(
    () => gruppiereFrames(positionen, teamIds[0] ?? null, teamIds[1] ?? null),
    [positionen, teamIds]
  );
  return <FeldReplay frames={frames} teams={{ a: teamName(0), b: teamName(1) }} />;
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
    // Alle drei Slots tragen denselben not_covered-Text.
    const grund = daten.kennzahlen.absence?.erklaerung ?? "Der Voll-Lauf ist nicht abgeschlossen.";
    return (
      <div>
        {kopf}
        <div className="mt-s5">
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
        <GuetePanel
          guete={guete}
          absence={daten.guete.absence ?? null}
          qualitaet={qualitaet}
          veralteteKorrekturen={daten.veraltete_korrekturen}
        />

        <Panel titel="Track-Kennzahlen">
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
          {daten.positionen.data ? (
            daten.positionen.data.positionen.length > 0 ? (
              <ReplayPanel positionen={daten.positionen.data.positionen} />
            ) : (
              <EmptyState
                title="Keine Positionsdaten"
                description="Ohne aufgezeichnete Feldpositionen gibt es kein Replay."
              />
            )
          ) : daten.positionen.absence ? (
            <Gapbox absence={daten.positionen.absence} />
          ) : null}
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
              Team ändern{korrekturKandidat ? ` — Track ${korrekturKandidat.track_id}` : ""}
            </DialogTitle>
            <DialogDescription>
              Aktuell zugeordnet: {teamLabel(kandidatTeam)}. Die Korrektur rechnet die
              Team-Aggregate (Ballbesitz, Pässe, Schüsse, Heatmaps) neu; die
              Roh-Tracks und die Spielermetriken bleiben unverändert.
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
              Kalibrierungsgüte (Reprojektionsfehler)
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
