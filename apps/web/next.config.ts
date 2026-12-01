import type { NextConfig } from "next";

const apiOrigin = process.env.CHURNBRIEF_API_ORIGIN?.trim().replace(/\/+$/, "");
const apiRoutes = ["/api/v1/:path*", "/ready"];

const nextConfig: NextConfig = {
  agentRules: false,
  cacheComponents: true,
  partialPrefetching: true,
  async rewrites() {
    return apiOrigin
      ? apiRoutes.map((source) => ({ source, destination: `${apiOrigin}${source}` }))
      : [];
  },
  async headers() {
    return apiOrigin
      ? apiRoutes.map((source) => ({
          source,
          headers: [
            { key: "Cache-Control", value: "private, no-store" },
            { key: "x-vercel-enable-rewrite-caching", value: "0" },
          ],
        }))
      : [];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
