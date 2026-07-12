"use client";

import { useQuery } from "@tanstack/react-query";
import type { components, operations } from "./types.gen";

export type MetaResponse = components["schemas"]["MetaResponse"];

type Problem =
  operations["get_meta_api_meta_get"]["responses"][500]["content"]["application/problem+json"];

async function fetchMeta(): Promise<MetaResponse> {
  const res = await fetch("/api/meta");
  // 502/503/504 kommen vom Rewrite/Gateway, wenn FastAPI nicht antwortet.
  if (res.status === 502 || res.status === 503 || res.status === 504) {
    throw new Error("API nicht erreichbar");
  }
  if (!res.ok) {
    const problem = (await res.json().catch(() => null)) as Problem | null;
    throw new Error(
      problem?.detail ??
        problem?.title ??
        `GET /api/meta antwortete mit Status ${res.status}`
    );
  }
  return (await res.json().catch(() => {
    throw new Error("Antwort der API nicht lesbar");
  })) as MetaResponse;
}

export function useMeta() {
  return useQuery({
    queryKey: ["meta"],
    queryFn: fetchMeta,
    // Chip soll bei toter API schnell in den Fehlerzustand, nicht ~7s laden.
    retry: 1,
    // Kein Refetch bei Fokuswechsel: verhindert Live-Region-Spam im Chip.
    refetchOnWindowFocus: false,
  });
}
