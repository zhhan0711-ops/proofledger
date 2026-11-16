import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  distDir: "build-output",
  // ProofLedger is run locally from frequently rebuilt Docker images during
  // sandbox evaluation. Avoid serving a stale client runtime whose chunk hash
  // belongs to a previous image build.
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [{ key: "Cache-Control", value: "no-store, max-age=0" }]
      },
      {
        source: "/_next/static/:path*",
        headers: [{ key: "Cache-Control", value: "no-store, max-age=0" }]
      }
    ];
  }
};

export default nextConfig;
