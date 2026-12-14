import type { NextConfig } from "next";

import { STATIC_CONTENT_SECURITY_POLICY } from "./lib/csp";

// The browser only ever talks to this origin. /api/v1/* is proxied to the Core API, so the
// refresh cookie stays first-party and the API needs no CORS at all.
const apiOrigin = process.env.API_INTERNAL_URL ?? "http://localhost:8000";
// Next.js cuts proxied requests at 30 s by default. An AI answer may wait for the main model and
// then the fallback (SCHOOL_AI_TIMEOUT_SECONDS each, 60 s by default), so the proxy waits longer
// than the API does. Read when the app is built.
const proxyTimeout = Number(process.env.API_PROXY_TIMEOUT_MS ?? 150_000);

// The Content-Security-Policy of pages is set per request, with a nonce, by proxy.ts (lib/csp.ts).
// Files the proxy does not see get a policy under which nothing inline can run.
const securityHeaders = [
  { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  reactStrictMode: true,
  experimental: { proxyTimeout },
  async rewrites() {
    return [{ source: "/api/v1/:path*", destination: `${apiOrigin}/api/v1/:path*` }];
  },
  async headers() {
    return [
      { source: "/:path*", headers: securityHeaders },
      ...["/_next/static/:path*", "/_next/image", "/sw.js", "/icon.svg", "/manifest.webmanifest"].map((source) => ({
        source,
        headers: [{ key: "Content-Security-Policy", value: STATIC_CONTENT_SECURITY_POLICY }],
      })),
      // The live class page alone may ask for the camera, microphone and screen (same origin only).
      {
        source: "/t/:tenantId/live/:sessionId",
        headers: [{ key: "Permissions-Policy", value: "camera=(self), microphone=(self), display-capture=(self), geolocation=()" }],
      },
      // The workspace's AI tutor may record a voice question (REM-007); the browser still asks.
      {
        source: "/t/:tenantId",
        headers: [{ key: "Permissions-Policy", value: "camera=(), microphone=(self), geolocation=()" }],
      },
      // A live-class guest (REM-008) gets audio and video only, never the screen.
      {
        source: "/live-guest",
        headers: [{ key: "Permissions-Policy", value: "camera=(self), microphone=(self), display-capture=(), geolocation=()" }],
      },
      // The service worker must be re-checked on every visit so a fix reaches every device.
      { source: "/sw.js", headers: [{ key: "Cache-Control", value: "no-cache" }] },
    ];
  },
};

export default nextConfig;
