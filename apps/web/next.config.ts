import type { NextConfig } from "next";

function extractOrigin(rawUrl: string | undefined): string | null {
  if (!rawUrl) return null;
  try {
    const parsed = new URL(rawUrl.trim());
    return `${parsed.protocol}//${parsed.host}`;
  } catch {
    return null;
  }
}

const apiOrigin = extractOrigin(process.env.NEXT_PUBLIC_API_URL);
const wsOrigin =
  extractOrigin(process.env.NEXT_PUBLIC_WS_URL) ??
  (apiOrigin ? apiOrigin.replace(/^http/, "ws") : null);

const mediaSources = Array.from(
  new Set([
    "'self'",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "http://127.0.0.1:8010",
    ...(apiOrigin ? [apiOrigin] : []),
    "blob:",
  ])
).join(" ");

const connectSources = Array.from(
  new Set([
    "'self'",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "http://127.0.0.1:8010",
    "ws://localhost:8000",
    "ws://127.0.0.1:8000",
    "ws://127.0.0.1:8010",
    ...(apiOrigin ? [apiOrigin] : []),
    ...(wsOrigin ? [wsOrigin] : []),
  ])
).join(" ");

const nextConfig: NextConfig = {
  reactStrictMode: true,
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "Strict-Transport-Security", value: "max-age=63072000; includeSubDomains; preload" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          {
            key: "Content-Security-Policy",
            value: `default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https://*.basemaps.cartocdn.com https://*.tile.openstreetmap.org; media-src ${mediaSources}; connect-src ${connectSources};`,
          },
        ],
      },
      {
        source: "/sw.js",
        headers: [
          { key: "Content-Type", value: "application/javascript; charset=utf-8" },
          { key: "Cache-Control", value: "no-cache, no-store, must-revalidate" },
          { key: "Content-Security-Policy", value: "default-src 'self'; script-src 'self'" },
        ],
      },
    ];
  },
};

export default nextConfig;
