import type { Metadata } from "next";

import { DatenUebersicht } from "./daten-uebersicht";

export const metadata: Metadata = { title: "Daten" };

export default function DatenPage() {
  return (
    <>
      <h1 className="text-heading-page">Daten</h1>
      <p className="mt-s1 text-meta text-text-muted">
        Datenstand, Reports und Refresh
      </p>
      <DatenUebersicht />
    </>
  );
}
