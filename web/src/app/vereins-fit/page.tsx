import type { Metadata } from "next";

import { EmptyState } from "@/components/empty-state";

export const metadata: Metadata = { title: "Vereins-Fit" };

export default function VereinsFitPage() {
  return (
    <>
      <h1 className="text-heading-page">Vereins-Fit</h1>
      <p className="mt-s1 text-meta text-text-muted">
        Vereinsprofile und Kandidatenlisten
      </p>
      <EmptyState
        className="mt-s6"
        title="Noch kein Vereinsprofil"
        description="Hier wohnen Vereinsprofile mit Spielstil, Budgetrahmen und Positionsbedarf, dazu die Fit-Bewertung und die manuell kuratierte Kandidatenliste je Profil. Der Bereich entsteht in einer späteren Baustufe."
      />
    </>
  );
}
