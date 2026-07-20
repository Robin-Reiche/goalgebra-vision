import type { NextConfig } from "next";

// Dieselbe Quelle wie der Server-seitige Titel-Fetch in
// app/spiele/[gameId]/page.tsx: scripts/dev.sh leitet die Variable aus
// SQUADVECTOR_API_PORT ab, damit Port und URL nie auseinanderlaufen.
const API_BASE = process.env.SQUADVECTOR_API_BASE ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  // Bewusst KEIN experimental.proxyClientMaxBodySize: Next klont den
  // Request-Body im Rewrite-Pfad und puffert ihn im Speicher. Die Option
  // hochzusetzen funktioniert zwar, kostet aber gemessene 7,25 GB RSS für
  // eine 6,69-GB-Datei. Große Uploads laufen deshalb über den Route Handler
  // web/src/app/api/vision/upload/route.ts, der den Body durchstreamt.
  // Alle übrigen Requests bleiben weit unter dem 10-MiB-Default.
  //
  // Ein Origin, kein CORS: das Frontend spricht die FastAPI ausschließlich
  // über diesen Rewrite (AD-8).
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${API_BASE}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
