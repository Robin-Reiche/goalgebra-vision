import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Ein Origin, kein CORS: das Frontend spricht die FastAPI ausschließlich
  // über diesen Rewrite (AD-8).
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: "http://localhost:8000/api/:path*",
      },
    ];
  },
};

export default nextConfig;
