import type { Metadata } from "next";
import Link from "next/link";

import { EmptyState } from "@/components/empty-state";

/*
 * Platzhalterroute (Story 2.4): Timeline-Spielerlinks führen auf die
 * kanonische Profil-URL /spieler/{player_id} statt in einen nackten 404.
 * Epic 3 füllt die Route mit echten Profil-Inhalten, ohne Umbau.
 */

type PageProps = {
  params: Promise<{ playerId: string }>;
};

export async function generateMetadata({
  params,
}: PageProps): Promise<Metadata> {
  const { playerId } = await params;
  return { title: `Spieler ${playerId} · Spieler` };
}

export default async function SpielerProfilPage({ params }: PageProps) {
  const { playerId } = await params;
  return (
    <>
      <h1 className="text-heading-page">Spieler-Profil</h1>
      <p className="num mt-s1 text-meta text-text-muted">
        Spieler-ID {playerId}
      </p>
      <EmptyState
        className="mt-s6"
        title="Noch kein Spieler-Profil"
        description="Spieler-Profil folgt in einer späteren Ausbaustufe."
        hint={
          <Link
            href="/spieler"
            className="text-accent-text underline-offset-2 hover:underline"
          >
            Zur Spieler-Übersicht
          </Link>
        }
      />
    </>
  );
}
