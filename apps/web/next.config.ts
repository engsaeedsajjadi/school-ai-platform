import type { NextConfig } from "next";

// The browser only ever talks to this origin. /api/v1/* is proxied to the Core API, so the
// refresh cookie stays first-party and the API needs no CORS at all.
const apiOrigin = process.env.API_INTERNAL_URL ?? "http://localhost:8000";
// Next.js cuts proxied requests at 30 s by default. An AI answer may wait for the main model and
// then the fallback (SCHOOL_AI_TIMEOUT_SECONDS each, 60 s by default), so the proxy waits longer
// than the API does. Read when the app is built.
const proxyTimeout = Number(process.env.API_PROXY_TIMEOUT_MS ?? 150_000);

// Content Security Policy. Next.js puts its page data in inline scripts, so scripts need
// 'unsafe-inline' (no nonce, which would make every page dynamic); everything else is pinned to
// this origin. The live classroom talks to the LiveKit server over WebSocket and HTTPS:
// CSP_MEDIA_ORIGINS lists it (for example "wss://live.school.example"), read when the app is
// built. Unset, any TLS WebSocket is allowed so a live class still connects.
const mediaOrigins = (process.env.CSP_MEDIA_ORIGINS ?? "").split(/\s+/).filter(Boolean);
const mediaConnect = mediaOrigins.length
  ? mediaOrigins.flatMap((o) => [o, o.replace(/^ws(s?):/, "http$1:")])
  : ["wss:"];
const dev = process.env.NODE_ENV !== "production";
const contentSecurityPolicy = [
  "default-src 'self'",
  `script-src 'self' 'unsafe-inline'${dev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self' data:",
  "media-src 'self' blob:",
  `connect-src 'self' ${mediaConnect.join(" ")}${dev ? " ws:" : ""}`,
  "worker-src 'self' blob:",
  "manifest-src 'self'",
  "frame-src 'none'",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'self'",
  "frame-ancestors 'none'",
].join("; ");

const securityHeaders = [
  { key: "Content-Security-Policy", value: contentSecurityPolicy },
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
