import type { Metadata } from "next";

import { Tagesliste } from "./tagesliste";

export const metadata: Metadata = { title: "Spiele" };

export default function SpielePage() {
  return (
    <div className="mx-auto max-w-3xl">
      <h1 className="text-heading-page">Spiele</h1>
      <p className="mt-s1 text-meta text-text-muted">
        Spielübersicht des Tages · Status gemäß letztem Refresh
      </p>
      <Tagesliste />
    </div>
  );
}
