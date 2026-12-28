import type { NextConfig } from "next";

const api = process.env.QUOTESHOP_API_URL ?? "http://127.0.0.1:8000";

const config: NextConfig = {
  // Reading a drawing can take longer than the 30 second default.
  experimental: { proxyTimeout: 120_000, agentUpgrade: false },
  agentRules: false,
  devIndicators: false,
  turbopack: { root: __dirname },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${api}/api/:path*` }];
  },
};

export default config;
