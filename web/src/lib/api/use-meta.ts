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

/** Bild-Hotlink-Vorlagen aus meta.parameters (Story 10.4, AR-12): der einzige
 * Ort, an dem das Frontend den Bild-Host kennt. aktiv=false oder eine fehlende
 * Vorlage schaltet den jeweiligen Hotlink ab (Foto -> Initialen, Wappen ->
 * leere Box). */
export type BildTemplates = {
  aktiv?: boolean;
  spielerfoto?: string;
  wappen?: string;
};

// Kopplung an /api/meta ist harmlos (M3): der persistente Datenstand-Chip in
// der Sidebar (app/layout.tsx -> DatenstandChip) ruft useMeta auf JEDER Seite
// beim ersten Render auf. Wappen und Foto teilen sich denselben Query-Cache
// (queryKey ["meta"]), lösen also keinen zweiten und keinen späteren Request
// aus — meta ist bereits in Flight, bevor die Tagesliste ihre Bilder rendert.
export function useBildTemplates(): BildTemplates | null {
  const { data } = useMeta();
  const templates = data?.data?.bild_templates as BildTemplates | null | undefined;
  return templates ?? null;
}

/** {id}/{groesse}-Platzhalter einer Vorlage füllen; null, wenn die Vorlage
 * fehlt, abgeschaltet ist oder keine Quell-ID vorliegt (Degradation). */
export function fuelleBildVorlage(
  vorlage: string | undefined,
  ersetzungen: Record<string, string | number>
): string | null {
  if (!vorlage) {
    return null;
  }
  let url = vorlage;
  for (const [schluessel, wert] of Object.entries(ersetzungen)) {
    url = url.split(`{${schluessel}}`).join(String(wert));
  }
  return url;
}
