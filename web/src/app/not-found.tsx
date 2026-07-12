import type { Metadata } from "next";
import Link from "next/link";

import { EmptyState } from "@/components/empty-state";

export const metadata: Metadata = { title: "Nicht gefunden" };

// Root-not-found fängt alle unbekannten Routen (Next-Konvention) und
// rendert im Root-Layout: Shell bleibt sichtbar, Gapbox statt Default-404.
export default function NotFound() {
  return (
    <>
      <h1 className="text-heading-page">Seite nicht gefunden</h1>
      <p className="mt-s1 text-meta text-text-muted">
        Die aufgerufene Adresse existiert nicht
      </p>
      <EmptyState
        className="mt-s6"
        title="Seite nicht gefunden"
        description="Unter dieser Adresse liegt keine Seite. Der Einstieg ist die Spielübersicht des Tages."
        hint={
          <Link
            href="/spiele"
            className="text-accent-text underline-offset-2 hover:underline"
          >
            Zur Spielübersicht
          </Link>
        }
      />
    </>
  );
}
