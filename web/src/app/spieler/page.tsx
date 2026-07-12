import type { Metadata } from "next";

import { EmptyState } from "@/components/empty-state";

export const metadata: Metadata = { title: "Spieler" };

export default function SpielerPage() {
  return (
    <>
      <h1 className="text-heading-page">Spieler</h1>
      <p className="mt-s1 text-meta text-text-muted">
        Namenssuche mit Filtern und sortierbarer Ergebnisliste
      </p>
      <EmptyState
        className="mt-s6"
        title="Noch keine Spielerdaten"
        description="Hier erscheint die Spieler-Suche: Namenssuche plus Filter nach Liga, Alter, Position und Marktwert, darunter die sortierbare Ergebnisliste. Sie entsteht mit dem ersten aktiven Snapshot."
      />
    </>
  );
}
