import type { Metadata } from "next";

import { Spieldetail } from "./spieldetail";

// Server-seitige Quelle für den Dokumenttitel: dieselbe FastAPI wie der
// /api-Rewrite in next.config.ts. generateMetadata läuft auf dem Server,
// dort gibt es keine relativen Pfade. Lokaler Dev-Default, das Deployment
// setzt die Env-Variable.
const API_BASE = process.env.SQUADVECTOR_API_BASE ?? "http://localhost:8000";

type PageProps = {
  params: Promise<{ gameId: string }>;
};

type DetailBody = {
  data?: {
    spiel?: { home_name?: string | null; away_name?: string | null } | null;
  } | null;
};

/**
 * Dokumenttitel "{Begegnung} · Spiele · SquadVector": das Layout-Template
 * hängt "· SquadVector" an. Ohne erreichbare API oder bei unbekannter ID
 * bleibt der generische Titel, die Fehlerdarstellung übernimmt der Client.
 */
export async function generateMetadata({
  params,
}: PageProps): Promise<Metadata> {
  const { gameId } = await params;
  const fallback: Metadata = { title: "Spieldetail · Spiele" };
  try {
    const res = await fetch(
      `${API_BASE}/api/games/${encodeURIComponent(gameId)}`,
      { cache: "no-store" }
    );
    if (!res.ok) {
      return fallback;
    }
    const body = (await res.json()) as DetailBody;
    const heim = body.data?.spiel?.home_name;
    const gast = body.data?.spiel?.away_name;
    if (heim && gast) {
      return { title: `${heim} – ${gast} · Spiele` };
    }
  } catch {
    // API nicht erreichbar: der generische Titel reicht.
  }
  return fallback;
}

export default async function SpieldetailPage({ params }: PageProps) {
  const { gameId } = await params;
  return <Spieldetail gameId={gameId} />;
}
