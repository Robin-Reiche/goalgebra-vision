"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { fetchApi } from "./use-data";
import type { components } from "./types.gen";

export type VisionAnalyseData = components["schemas"]["VisionAnalyseData"];
export type VisionAnalyseResponse = components["schemas"]["VisionAnalyseResponse"];
export type VisionAnalysenListResponse =
  components["schemas"]["VisionAnalysenListResponse"];
export type VisionParameters = components["schemas"]["VisionParameters"];
export type VisionZustand = VisionAnalyseData["zustand"];

// Story 8.4: Ergebnisansicht. Die Slots tragen genau eines von data/absence.
export type VisionErgebnisResponse = components["schemas"]["VisionErgebnisResponse"];
export type VisionErgebnisData = components["schemas"]["VisionErgebnisData"];
export type VisionKennzahlenSlot = components["schemas"]["VisionKennzahlenSlot"];
export type VisionTeamSlot = components["schemas"]["VisionTeamSlot"];
export type VisionPositionenSlot = components["schemas"]["VisionPositionenSlot"];
export type VisionTrackKennzahl = components["schemas"]["VisionTrackKennzahl"];
export type VisionTeamData = components["schemas"]["VisionTeamData"];
export type VisionTeamZeile = components["schemas"]["VisionTeamZeile"];
export type VisionPosition = components["schemas"]["VisionPosition"];
export type Absence = components["schemas"]["Absence"];
// Story 8.5: Qualitäts-Kennzeichnung und Degradations-Schwellen.
export type VisionGueteData = components["schemas"]["VisionGueteData"];
export type VisionQualitaetParameters =
  components["schemas"]["VisionQualitaetParameters"];
// Story 8.12: Overlay über dem Video. Quellgeometrie und Boxen liegen in
// einem gemeinsamen Slot, ohne Geometrie ist keine Box platzierbar.
export type VisionOverlayResponse = components["schemas"]["VisionOverlayResponse"];
export type VisionOverlaySlot = components["schemas"]["VisionOverlaySlot"];
export type VisionOverlayData = components["schemas"]["VisionOverlayData"];
export type VisionOverlayQuelle = components["schemas"]["VisionOverlayQuelle"];
export type VisionOverlayBox = components["schemas"]["VisionOverlayBox"];
export type VisionOverlayParameters =
  components["schemas"]["VisionOverlayParameters"];
// Story 8.13: gefenstertes Positions-Fenster für die 2D-Ansicht. Zeitanker und
// Positionen liegen in einem gemeinsamen Slot, ohne Anker ist keine Videozeit
// einem Frame zuzuordnen.
export type VisionPositionenFensterResponse =
  components["schemas"]["VisionPositionenFensterResponse"];
export type VisionPositionenFensterSlot =
  components["schemas"]["VisionPositionenFensterSlot"];
export type VisionPositionenFensterData =
  components["schemas"]["VisionPositionenFensterData"];
export type VisionFensterPosition = components["schemas"]["VisionFensterPosition"];
export type VisionProjektion = components["schemas"]["VisionProjektion"];

/** Ein Kriterium aus befund.json: gemessener Wert plus Schwelle plus
 * deutscher Erklärtext. Das Backend liefert den Satz, das Frontend
 * formatiert nur (AD-7, UX-DR15). `befund` ist im Vertrag ein offenes
 * Objekt, deshalb hier die gelesene Form. */
export type BefundKriterium = {
  name: string;
  erfuellt: boolean;
  gemessen: number | null;
  schwelle: number | null;
  einheit: string;
  erklaerung: string;
};

export function befundKriterien(analyse: VisionAnalyseData): BefundKriterium[] {
  const roh = analyse.befund?.["kriterien"];
  return Array.isArray(roh) ? (roh as BefundKriterium[]) : [];
}

export const VISION_QUERY_KEY = ["vision"] as const;

type ProblemLike = { detail?: string; title?: string } | null;

/** Analysen-Liste. Kurz-Polling nur solange ein Eignungs-Check oder ein
 * Voll-Lauf läuft (Muster useJob): danach steht die Query still. */
export function useVisionAnalysen() {
  return useQuery({
    queryKey: [...VISION_QUERY_KEY, "analysen"],
    queryFn: () =>
      fetchApi<VisionAnalysenListResponse>("/api/vision/analyses"),
    refetchInterval: (query) => {
      const analysen = query.state.data?.data.analysen ?? [];
      return analysen.some(
        (a) => a.zustand === "preflight_laeuft" || a.zustand === "tracking_laeuft"
      )
        ? 2000
        : false;
    },
    retry: 1,
    refetchOnWindowFocus: false,
  });
}

/** Ergebnisse einer Analyse (Story 8.4): Kennzahlen, Team und Positionen je
 * als data oder typisierte Absenz. Nutzer-Store-Ressource, keyt ohne
 * snapshot_id. Kein Polling: das Ergebnis eines fertigen Laufs ist statisch,
 * die Abfrage steht nach dem Laden still. `enabled` nur bei vorhandener ID. */
export function useVisionErgebnis(analyseId: string | null) {
  return useQuery({
    queryKey: [...VISION_QUERY_KEY, "ergebnis", analyseId],
    queryFn: () =>
      fetchApi<VisionErgebnisResponse>(
        `/api/vision/analyses/${analyseId}/ergebnis`
      ),
    enabled: Boolean(analyseId),
    retry: 1,
    refetchOnWindowFocus: false,
  });
}

/** Ein Frame-Fenster der Track-Boxen (Story 8.12). Der Query-Key trägt den
 * Fensteranfang: das Zurückspringen im Video wird damit zum Cache-Treffer statt
 * zu einem zweiten Abruf. `staleTime: Infinity`, denn das Fenster eines
 * fertigen Laufs ändert sich nicht mehr. `aktiv` hält den Abruf an, solange
 * kein fertiger Lauf vorliegt. */
export function useVisionOverlay(
  analyseId: string | null,
  vonFrame: number,
  aktiv: boolean
) {
  return useQuery({
    queryKey: [...VISION_QUERY_KEY, "overlay", analyseId, vonFrame],
    queryFn: () =>
      fetchApi<VisionOverlayResponse>(
        `/api/vision/analyses/${analyseId}/overlay?von_frame=${vonFrame}`
      ),
    enabled: aktiv && Boolean(analyseId),
    retry: 1,
    refetchOnWindowFocus: false,
    // Nur ein Fenster MIT Boxen ist endgültig. Eine Absenz kann transient sein
    // (ffprobe-Zeitüberschreitung, kurz gesperrtes Artefakt), und mit
    // `Infinity` bliebe genau dieses Fenster den ganzen Besuch lang leer.
    staleTime: (query) => (query.state.data?.data.absence ? 0 : Infinity),
  });
}

/** Ein Frame-Fenster der Positionen für die 2D-Ansicht (Story 8.13). Gleiche
 * Key-Form und gleiche staleTime-Regel wie `useVisionOverlay`: dieselbe
 * Fenstergröße, derselbe Moment, dieselbe Begründung. Der ungefensterte
 * Positionen-Slot des Ergebnis-Endpunkts speist daneben weiter die Heatmaps. */
export function useVisionPositionen(
  analyseId: string | null,
  vonFrame: number,
  aktiv: boolean
) {
  return useQuery({
    queryKey: [...VISION_QUERY_KEY, "positionen", analyseId, vonFrame],
    queryFn: () =>
      fetchApi<VisionPositionenFensterResponse>(
        `/api/vision/analyses/${analyseId}/positionen?von_frame=${vonFrame}`
      ),
    enabled: aktiv && Boolean(analyseId),
    retry: 1,
    refetchOnWindowFocus: false,
    // Wie beim Overlay: nur ein Fenster MIT Daten ist endgültig, eine Absenz
    // kann transient sein (ffprobe-Zeitüberschreitung, kurz gesperrtes
    // Artefakt) und bliebe mit `Infinity` den ganzen Besuch lang leer.
    staleTime: (query) => (query.state.data?.data.absence ? 0 : Infinity),
  });
}

async function problemFehler(res: Response, beschreibung: string): Promise<never> {
  if (res.status === 502 || res.status === 503 || res.status === 504) {
    throw new Error("API nicht erreichbar");
  }
  const problem = (await res.json().catch(() => null)) as ProblemLike;
  throw new Error(
    problem?.detail ??
      problem?.title ??
      `${beschreibung} antwortete mit Status ${res.status}`
  );
}

/** Upload als FormData: darf NICHT durch postApi laufen, das setzt
 * Content-Type: application/json und zerstört die multipart-Grenze.
 *
 * Der Upload geht über den Route Handler `/api/vision/upload`, nicht über
 * den `/api/*`-Rewrite: der klont den Request-Body im Speicher und kappt
 * ihn per Default bei 10 MiB. Der Handler streamt ihn stattdessen an
 * `POST /api/vision/analyses` der FastAPI weiter, siehe
 * `web/src/app/api/vision/upload/route.ts`. */
export async function uploadVideo(datei: File): Promise<VisionAnalyseResponse> {
  const koerper = new FormData();
  koerper.append("datei", datei);
  const res = await fetch("/api/vision/upload", { method: "POST", body: koerper });
  if (!res.ok) {
    return problemFehler(res, "Der Upload");
  }
  return (await res.json().catch(() => {
    throw new Error("Antwort der API nicht lesbar");
  })) as VisionAnalyseResponse;
}

async function visionPost(
  pfad: string,
  beschreibung: string,
  koerper?: unknown
): Promise<VisionAnalyseResponse> {
  const res = await fetch(pfad, {
    method: "POST",
    ...(koerper === undefined
      ? {}
      : {
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(koerper),
        }),
  });
  if (!res.ok) {
    return problemFehler(res, beschreibung);
  }
  return (await res.json().catch(() => {
    throw new Error("Antwort der API nicht lesbar");
  })) as VisionAnalyseResponse;
}

/** Warnung bestätigen (AC-4). Startet keinen Lauf. */
export function confirmAnalyse(analyseId: string): Promise<VisionAnalyseResponse> {
  return visionPost(
    `/api/vision/analyses/${analyseId}/confirm`,
    "Das Bestätigen"
  );
}

/** Fehlgeschlagenen Eignungs-Check neu starten (AC-6). */
export function restartPreflight(analyseId: string): Promise<VisionAnalyseResponse> {
  return visionPost(
    `/api/vision/analyses/${analyseId}/preflight`,
    "Der Neustart"
  );
}

/** Voll-Lauf starten (AC-2). Ohne `kandidat` entscheidet der Gate-Eintrag
 * aus configs/domain.yaml; steht der noch aus, antwortet die API mit 409
 * und deutschem Grund — der wird angezeigt, nicht abgefangen. */
export function startTracking(
  analyseId: string,
  kandidat?: string
): Promise<VisionAnalyseResponse> {
  return visionPost(
    `/api/vision/analyses/${analyseId}/tracking`,
    "Der Voll-Lauf",
    kandidat === undefined ? undefined : { kandidat }
  );
}

/** Laufenden Voll-Lauf abbrechen (AC-3). Löscht nichts: Analyse, Video und
 * Eignungs-Befund bleiben, der Lauf ist neu startbar. */
export function cancelTracking(analyseId: string): Promise<VisionAnalyseResponse> {
  return visionPost(
    `/api/vision/analyses/${analyseId}/tracking/cancel`,
    "Der Abbruch"
  );
}

/** Analyse löschen: bricht einen laufenden Job ab, entfernt Zeile und
 * Video (AC-7). */
export async function deleteAnalyse(analyseId: string): Promise<void> {
  const res = await fetch(`/api/vision/analyses/${analyseId}`, { method: "DELETE" });
  if (!res.ok) {
    await problemFehler(res, "Das Löschen");
  }
}

/** Team eines Tracks manuell korrigieren (Story 8.5). `team === null` setzt die
 * Korrektur zurück. Antwortet mit der frisch in-memory re-aggregierten
 * Ergebnisansicht (Roh-Artefakte bleiben unangetastet, AR-7). */
export async function korrigiereTeam(
  analyseId: string,
  trackId: number,
  team: "a" | "b" | null
): Promise<VisionErgebnisResponse> {
  const res = await fetch(`/api/vision/analyses/${analyseId}/korrektur`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ track_id: trackId, team }),
  });
  if (!res.ok) {
    return problemFehler(res, "Die Team-Korrektur");
  }
  return (await res.json().catch(() => {
    throw new Error("Antwort der API nicht lesbar");
  })) as VisionErgebnisResponse;
}

/** Mutation für die Team-Korrektur (Muster pruef-queue): await-invalidate der
 * Ergebnis-Query plus aria-live-Ansage über `announce`, keine optimistic
 * updates — die korrigierten Werte kommen aus dem Refetch. `announce` trägt die
 * Ansage im aufrufenden Component (dort lebt die Live-Region). */
export function useTeamKorrektur(
  analyseId: string,
  announce: (text: string) => void
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ trackId, team }: { trackId: number; team: "a" | "b" | null }) =>
      korrigiereTeam(analyseId, trackId, team),
    onSuccess: async (_daten, { team }) => {
      // Invalidierung abwarten, bevor die Ansage fällt: die Panels zeigen erst
      // die re-aggregierten Werte, dann meldet die Live-Region den Erfolg.
      await queryClient.invalidateQueries({
        queryKey: [...VISION_QUERY_KEY, "ergebnis", analyseId],
      });
      // Auch die Overlay-Fenster tragen das Team je Box. Ohne diese zweite
      // Invalidierung behielten die Markierungen ihre alte Farbe bis zum
      // Neuladen, obwohl der Server sie längst umgetaggt hat.
      await queryClient.invalidateQueries({
        queryKey: [...VISION_QUERY_KEY, "overlay", analyseId],
      });
      // Dasselbe gilt für die Positions-Fenster der 2D-Ansicht: ohne diese
      // dritte Invalidierung behielte das gefensterte Replay die alte Farbe bis
      // zum Neuladen.
      await queryClient.invalidateQueries({
        queryKey: [...VISION_QUERY_KEY, "positionen", analyseId],
      });
      announce(
        team === null
          ? "Team-Korrektur zurückgesetzt. Ballbesitz und Heatmaps aktualisiert."
          : `Team auf ${team === "a" ? "Team A" : "Team B"} geändert. ` +
              "Ballbesitz und Heatmaps aktualisiert."
      );
    },
    onError: (error, { team }) => {
      const nachricht =
        error instanceof TypeError
          ? "API nicht erreichbar"
          : error.message || "Unbekannter Fehler";
      announce(
        team === null
          ? `Zurücksetzen nicht gespeichert: ${nachricht}`
          : `Team-Korrektur nicht gespeichert: ${nachricht}`
      );
    },
  });
}
