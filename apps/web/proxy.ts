import { NextResponse, type NextRequest } from "next/server";

import { contentSecurityPolicy, mediaOriginsFromEnv, newNonce } from "@/lib/csp";

// Every page gets its own Content-Security-Policy with a fresh nonce (SEC-05, lib/csp.ts).
// Next.js finds the nonce in the request's policy and adds it to the scripts it renders.
export function proxy(request: NextRequest) {
  const nonce = newNonce();
  const policy = contentSecurityPolicy({
    nonce,
    dev: process.env.NODE_ENV !== "production",
    mediaOrigins: mediaOriginsFromEnv(process.env.CSP_MEDIA_ORIGINS),
  });
  const headers = new Headers(request.headers);
  headers.set("x-nonce", nonce);
  headers.set("Content-Security-Policy", policy);
  const response = NextResponse.next({ request: { headers } });
  response.headers.set("Content-Security-Policy", policy);
  return response;
}

export const config = {
  // Pages only: the API proxy (/api/v1) sets its own headers, and built files and the files in
  // public/ get the static policy from next.config.ts.
  matcher: [
    "/((?!api/|_next/static|_next/image|sw\\.js|icon\\.svg|manifest\\.webmanifest).*)",
  ],
};
