"use client";

import { useQuery } from "@tanstack/react-query";
import type { components } from "./types.gen";

export type SourcesResponse = components["schemas"]["SourcesResponse"];
export type CoverageResponse = components["schemas"]["CoverageResponse"];
export type CoverageRow = components["schemas"]["CoverageRow"];
export type SourceRow = components["schemas"]["SourceRow"];
export type DqResponse = components["schemas"]["DqResponse"];
export type DqFindingRow = components["schemas"]["DqFindingRow"];
export type DqScopeRow = components["schemas"]["DqScopeRow"];
export type MappingQueueResponse = components["schemas"]["MappingQueueResponse"];
export type MappingQueueCase = components["schemas"]["MappingQueueCase"];
export type MappingField = components["schemas"]["MappingField"];
export type MappingDecisionRequest = components["schemas"]["MappingDecisionRequest"];
export type MappingDecisionResponse = components["schemas"]["MappingDecisionResponse"];
export type MappingReportResponse = components["schemas"]["MappingReportResponse"];
export type MappingReportRow = components["schemas"]["MappingReportRow"];
export type MappingSampleRow = components["schemas"]["MappingSampleRow"];
export type JobResponse = components["schemas"]["JobResponse"];
export type JobListResponse = components["schemas"]["JobListResponse"];
export type JobData = components["schemas"]["JobData"];
export type JobSourceRow = components["schemas"]["JobSourceRow"];

type ProblemLike = { detail?: string; title?: string } | null;

// Gleiches Fehlerbild wie fetchMeta (use-meta.ts): 502/503/504 vom
// Rewrite/Gateway heißt "API nicht erreichbar", problem+json liefert die
// deutsche detail-Meldung. Exportiert für Feature-Hooks (z. B. use-games).
export async function fetchApi<T>(path: string): Promise<T> {
  const res = await fetch(path);
  if (res.status === 502 || res.status === 503 || res.status === 504) {
    throw new Error("API nicht erreichbar");
  }
  if (!res.ok) {
    const problem = (await res.json().catch(() => null)) as ProblemLike;
    throw new Error(
      problem?.detail ??
        problem?.title ??
        `GET ${path} antwortete mit Status ${res.status}`
    );
  }
  return (await res.json().catch(() => {
    throw new Error("Antwort der API nicht lesbar");
  })) as T;
}

export function useSources() {
  return useQuery({
    queryKey: ["data", "sources"],
    queryFn: () => fetchApi<SourcesResponse>("/api/data/sources"),
    retry: 1,
    refetchOnWindowFocus: false,
  });
}

export function useCoverage() {
  return useQuery({
    queryKey: ["data", "coverage"],
    queryFn: () => fetchApi<CoverageResponse>("/api/data/coverage"),
    retry: 1,
    refetchOnWindowFocus: false,
  });
}

export function useDq() {
  return useQuery({
    queryKey: ["data", "dq"],
    queryFn: () => fetchApi<DqResponse>("/api/data/dq"),
    retry: 1,
    refetchOnWindowFocus: false,
  });
}

/** Prüf-Queue mit Seitengröße: offene_gesamt zählt über den vollen
 * Overlay, cases trägt die ersten `limit` Fälle ("Mehr anzeigen" erhöht). */
export function useMappingQueue(limit = 200) {
  return useQuery({
    queryKey: ["mapping", "queue", limit],
    queryFn: () =>
      fetchApi<MappingQueueResponse>(`/api/mapping/queue?limit=${limit}`),
    retry: 1,
    refetchOnWindowFocus: false,
  });
}

export function useMappingReport() {
  return useQuery({
    queryKey: ["mapping", "report"],
    queryFn: () => fetchApi<MappingReportResponse>("/api/mapping/report"),
    retry: 1,
    refetchOnWindowFocus: false,
  });
}

/** Jobs aus dem Dateisystem (Re-Discovery), neueste zuerst. Kein
 * Dauer-Polling (das Kurz-Polling-Gebot gilt nur aktiven Läufen), aber
 * Fokus-Refetch: wer zum Tab zurückkehrt, sieht den aktuellen Stand. */
export function useJobs() {
  return useQuery({
    queryKey: ["jobs", "liste"],
    queryFn: () => fetchApi<JobListResponse>("/api/jobs"),
    retry: 1,
    refetchOnWindowFocus: true,
  });
}

/** Kurz-Polling (AD-6): 2s-Intervall nur solange der Job queued/running ist,
 * kein WebSocket, kein SSE. Nach dem Endzustand steht die Query still.
 * Fehler ohne Daten pollen weiter: ein frisch gestarteter Job kann sein
 * status.json noch schreiben (der Endzustand stoppt das Polling). */
export function useJob(jobId: string | null) {
  return useQuery({
    queryKey: ["jobs", "detail", jobId],
    queryFn: () => fetchApi<JobResponse>(`/api/jobs/${jobId}`),
    enabled: jobId !== null,
    refetchInterval: (query) => {
      const state = query.state.data?.data.state;
      if (state === "queued" || state === "running") {
        return 2000;
      }
      if (!query.state.data && query.state.status === "error") {
        return 2000;
      }
      return false;
    },
    retry: 1,
    refetchOnWindowFocus: false,
  });
}

async function postApi<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (res.status === 502 || res.status === 503 || res.status === 504) {
    throw new Error("API nicht erreichbar");
  }
  if (!res.ok) {
    const problem = (await res.json().catch(() => null)) as ProblemLike;
    throw new Error(
      problem?.detail ??
        problem?.title ??
        `POST ${path} antwortete mit Status ${res.status}`
    );
  }
  return (await res.json().catch(() => {
    throw new Error("Antwort der API nicht lesbar");
  })) as T;
}

/** Refresh-Job detacht starten; `source` filtert auf eine Quelle (Einzel-Retry). */
export function postJobRefresh(source?: string): Promise<JobResponse> {
  return postApi<JobResponse>("/api/jobs/refresh", source ? { source } : {});
}

/** Kooperativer Abbruch: setzt die Cancel-Datei, der Job endet an der
 * nächsten Phasengrenze (nach dem DQ-Gate wirkungslos). */
export function postJobCancel(jobId: string): Promise<JobResponse> {
  return postApi<JobResponse>(`/api/jobs/${jobId}/cancel`, {});
}

/** Entscheidung speichern (append-only im Nutzer-Store, AR-6). */
export async function postMappingDecision(
  request: MappingDecisionRequest
): Promise<MappingDecisionResponse> {
  const res = await fetch("/api/mapping/decisions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
  });
  if (res.status === 502 || res.status === 503 || res.status === 504) {
    throw new Error("API nicht erreichbar");
  }
  if (!res.ok) {
    const problem = (await res.json().catch(() => null)) as ProblemLike;
    throw new Error(
      problem?.detail ??
        problem?.title ??
        `POST /api/mapping/decisions antwortete mit Status ${res.status}`
    );
  }
  return (await res.json().catch(() => {
    throw new Error("Antwort der API nicht lesbar");
  })) as MappingDecisionResponse;
}
