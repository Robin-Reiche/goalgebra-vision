import type { Metadata } from "next";

import { EmptyState } from "@/components/empty-state";

export const metadata: Metadata = { title: "Vergleich" };

export default function VergleichPage() {
  return (
    <>
      <h1 className="text-heading-page">Vergleich</h1>
      <p className="mt-s1 text-meta text-text-muted">
        2 bis 3 Spieler nebeneinander
      </p>
      <EmptyState
        className="mt-s6"
        title="Kein Vergleich angelegt"
        description="Hier stehen 2 bis 3 Spieler nebeneinander: Radar-Overlay, Statistik-Gegenüberstellung und Heatmaps. Der Vergleich startet aus Spieler-Profilen, sobald Spielerdaten vorliegen."
      />
    </>
  );
}
