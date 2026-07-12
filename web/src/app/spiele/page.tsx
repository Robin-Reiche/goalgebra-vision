import type { Metadata } from "next";
import Link from "next/link";

import { EmptyState } from "@/components/empty-state";

export const metadata: Metadata = { title: "Spiele" };

export default function SpielePage() {
  return (
    <>
      <h1 className="text-heading-page">Spiele</h1>
      <p className="mt-s1 text-meta text-text-muted">
        Spielübersicht des Tages · Status gemäß letztem Refresh
      </p>
      <EmptyState
        className="mt-s6"
        title="Noch keine Spieldaten"
        description="Hier erscheint die Tagesliste aller Spiele, gruppiert nach Wettbewerb, Top-Ligen zuerst. Sie füllt sich mit dem ersten aktiven Snapshot."
        hint={
          <Link
            href="/daten"
            className="text-accent-text underline-offset-2 hover:underline"
          >
            Zum Daten-Bereich
          </Link>
        }
      />
    </>
  );
}
