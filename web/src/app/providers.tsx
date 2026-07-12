"use client";

import {
  QueryCache,
  QueryClient,
  QueryClientProvider,
} from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

/**
 * Globale Query-Invalidierung bei Snapshot-Wechsel (AD-8, AR-12): jede
 * API-Response trägt meta.snapshot_id. Weicht sie von der zuletzt gesehenen
 * ab, werden alle Queries invalidiert — so wirken auch CLI-getriggerte
 * Wechsel (neuer Build während die App läuft) ohne Reload.
 */
function createQueryClient(): QueryClient {
  let lastSnapshotId: string | undefined;
  const queryClient: QueryClient = new QueryClient({
    queryCache: new QueryCache({
      onSuccess: (data) => {
        const meta = (data as { meta?: { snapshot_id?: string | null } } | null)
          ?.meta;
        if (!meta || !("snapshot_id" in meta)) {
          return;
        }
        const snapshotId = meta.snapshot_id ?? null;
        if (snapshotId === null) {
          // Transiente null-Responses (kein Snapshot aktiv oder Laden
          // definiert verweigert) setzen die zuletzt gesehene ID nie zurück
          // und lösen keine Invalidierung aus.
          return;
        }
        if (lastSnapshotId === undefined) {
          lastSnapshotId = snapshotId;
          return;
        }
        if (snapshotId !== lastSnapshotId) {
          // Nur ein echter Wechsel id → andere id invalidiert alle Queries.
          lastSnapshotId = snapshotId;
          void queryClient.invalidateQueries();
        }
      },
    }),
  });
  return queryClient;
}

export function Providers({ children }: { children: ReactNode }) {
  const [queryClient] = useState(createQueryClient);
  return (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
}
