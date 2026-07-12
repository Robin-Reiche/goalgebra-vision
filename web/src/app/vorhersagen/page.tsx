import type { Metadata } from "next";

import { EmptyState } from "@/components/empty-state";

export const metadata: Metadata = { title: "Vorhersagen" };

export default function VorhersagenPage() {
  return (
    <>
      <h1 className="text-heading-page">Vorhersagen</h1>
      <p className="mt-s1 text-meta text-text-muted">
        Vorhersage-Tabelle und Modell-Report
      </p>
      <EmptyState
        className="mt-s6"
        title="Noch keine Vorhersagen"
        description="Hier erscheint die Vorhersage-Tabelle der kommenden Spiele mit 1X2-Wahrscheinlichkeiten und Begründung, dazu der Modell-Report mit Kalibrierung und Baselines. Beides entsteht, sobald ein Snapshot und ein trainiertes Modell vorliegen."
      />
    </>
  );
}
