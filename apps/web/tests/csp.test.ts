import { describe, expect, it } from "vitest";

import { contentSecurityPolicy, mediaOriginsFromEnv, newNonce, STATIC_CONTENT_SECURITY_POLICY } from "@/lib/csp";

function directive(policy: string, name: string): string {
  return policy.split("; ").find((d) => d.startsWith(`${name} `)) ?? "";
}

describe("content security policy (SEC-05)", () => {
  it("allows scripts only with the nonce, never inline or eval in production", () => {
    const nonce = newNonce();
    const policy = contentSecurityPolicy({ nonce, dev: false, mediaOrigins: [] });
    const script = directive(policy, "script-src");
    expect(script).toBe(`script-src 'self' 'nonce-${nonce}' 'strict-dynamic'`);
    expect(script).not.toContain("unsafe-inline");
    expect(script).not.toContain("unsafe-eval");
    expect(directive(policy, "script-src-attr")).toBe("script-src-attr 'none'");
    expect(directive(policy, "object-src")).toBe("object-src 'none'");
    expect(directive(policy, "frame-ancestors")).toBe("frame-ancestors 'none'");
    expect(directive(policy, "connect-src")).toBe("connect-src 'self' wss:");
  });

  it("adds eval and the dev-server socket only in development", () => {
    const policy = contentSecurityPolicy({ nonce: newNonce(), dev: true, mediaOrigins: [] });
    expect(directive(policy, "script-src")).toContain("'unsafe-eval'");
    expect(directive(policy, "connect-src")).toContain(" ws:");
  });

  it("pins the live classroom to the configured LiveKit origins", () => {
    const origins = mediaOriginsFromEnv(" wss://live.school.example  ");
    const policy = contentSecurityPolicy({ nonce: newNonce(), dev: false, mediaOrigins: origins });
    expect(directive(policy, "connect-src")).toBe(
      "connect-src 'self' wss://live.school.example https://live.school.example",
    );
  });

  it("makes a different, unguessable nonce each time and refuses a weak one", () => {
    const seen = new Set(Array.from({ length: 50 }, newNonce));
    expect(seen.size).toBe(50);
    for (const n of seen) expect(atob(n)).toHaveLength(16);
    expect(() => contentSecurityPolicy({ nonce: "abc", dev: false, mediaOrigins: [] })).toThrow();
    expect(() => contentSecurityPolicy({ nonce: "x'; script-src *", dev: false, mediaOrigins: [] })).toThrow();
  });

  it("lets nothing inline run in static files", () => {
    expect(STATIC_CONTENT_SECURITY_POLICY).toContain("script-src 'self'");
    expect(STATIC_CONTENT_SECURITY_POLICY).not.toContain("unsafe");
  });
});
