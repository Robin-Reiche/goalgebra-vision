import type { Metadata } from "next";

import { Ergebnisansicht } from "./ergebnisansicht";

// Server-seitige Titelquelle: dieselbe FastAPI wie der /api-Rewrite. Ohne
// erreichbare API oder bei unbekannter ID bleibt der generische Titel, die
// Fehlerdarstellung übernimmt der Client.
const API_BASE = process.env.SQUADVECTOR_API_BASE ?? "http://localhost:8000";

type PageProps = {
  params: Promise<{ analyseId: string }>;
};

type AnalyseBody = {
  data?: { dateiname?: string | null } | null;
};

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const { analyseId } = await params;
  const fallback: Metadata = { title: "Ergebnisse · Video-Analyse" };
  try {
    const res = await fetch(
      `${API_BASE}/api/vision/analyses/${encodeURIComponent(analyseId)}`,
      { cache: "no-store" }
    );
    if (!res.ok) {
      return fallback;
    }
    const body = (await res.json()) as AnalyseBody;
    const dateiname = body.data?.dateiname;
    if (dateiname) {
      return { title: `${dateiname} · Ergebnisse` };
    }
  } catch {
    // API nicht erreichbar: der generische Titel reicht.
  }
  return fallback;
}

export default async function ErgebnisPage({ params }: PageProps) {
  const { analyseId } = await params;
  return <Ergebnisansicht analyseId={analyseId} />;
}
