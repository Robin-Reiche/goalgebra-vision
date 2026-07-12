import type { Metadata } from "next";

import { EmptyState } from "@/components/empty-state";

export const metadata: Metadata = { title: "Video-Analyse" };

export default function VideoAnalysePage() {
  return (
    <>
      <h1 className="text-heading-page">Video-Analyse</h1>
      <p className="mt-s1 text-meta text-text-muted">
        Analysen aus eigenem Videomaterial
      </p>
      <EmptyState
        className="mt-s6"
        title="Noch keine Analysen"
        description="Hier erscheint die Liste bisheriger Video-Analysen mit Status und Ergebnisansicht, dazu der Upload mit den Aufnahme-Anforderungen. Der Bereich entsteht in einer späteren Baustufe."
      />
    </>
  );
}
