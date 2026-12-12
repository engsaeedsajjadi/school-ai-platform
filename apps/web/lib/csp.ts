// Content Security Policy (SEC-05). proxy.ts builds a fresh policy for every page request with
// a random nonce; Next.js reads the nonce from the request's policy and puts it on every
// script it renders, and the root layout puts it on the theme boot script. Scripts therefore
// need neither 'unsafe-inline' nor a list of hosts: 'strict-dynamic' lets a script that carries
// the nonce load the app's chunks.
//
// Styles keep 'unsafe-inline': React writes style="" attributes (progress bars, the live
// classroom's video layout), and a nonce cannot cover attributes. Inline styles cannot run
// code, so this is the documented remainder of SEC-05.
//
// The live classroom talks to the LiveKit server over WebSocket and HTTPS: CSP_MEDIA_ORIGINS
// lists it (for example "wss://live.school.example"). Unset, any TLS WebSocket is allowed so a
// live class still connects.

export type CspOptions = { nonce: string; dev: boolean; mediaOrigins: string[] };

export function mediaOriginsFromEnv(value: string | undefined): string[] {
  return (value ?? "").split(/\s+/).filter(Boolean);
}

export function contentSecurityPolicy({ nonce, dev, mediaOrigins }: CspOptions): string {
  if (!/^[A-Za-z0-9+/=_-]{16,}$/.test(nonce)) throw new Error("CSP nonce must be 16+ base64 characters");
  const mediaConnect = mediaOrigins.length
    ? mediaOrigins.flatMap((o) => [o, o.replace(/^ws(s?):/, "http$1:")])
    : ["wss:"];
  return [
    "default-src 'self'",
    // React needs eval only in development, to rebuild server error stacks.
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${dev ? " 'unsafe-eval'" : ""}`,
    "script-src-attr 'none'",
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
}

// For responses the proxy does not see (static files): nothing inline may run at all.
export const STATIC_CONTENT_SECURITY_POLICY =
  "default-src 'self'; script-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'";

export function newNonce(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  return btoa(String.fromCharCode(...bytes));
}
