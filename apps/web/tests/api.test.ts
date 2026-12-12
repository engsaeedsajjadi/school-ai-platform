import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  ApiError,
  api,
  login,
  onSessionExpired,
  REFRESH_LOCK,
  refreshSession,
  request,
  setAccessToken,
} from "@/lib/api";

function json(status: number, body: unknown, headers: Record<string, string> = {}) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", ...headers } });
}

const tokenBody = (token: string) => ({
  access_token: token,
  token_type: "bearer",
  expires_in: 600,
  user: { id: "u", email: "a@b.example.com", display_name: "A", platform_role: null, permissions: [], memberships: [], mfa_enabled: false, must_change_password: false, locale: "fa", theme: "system", phone: null },
});

describe("api client", () => {
  beforeEach(() => setAccessToken(null));

  it("parses the error envelope", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(
      json(401, { error: { code: "unauthorized", message: "bad", details: null, correlation_id: "cid-1" } }),
    ));
    const err = await login("a@b.example.com", "x").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 401, code: "unauthorized", correlationId: "cid-1" });
  });

  it("maps network failures to network_error", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    await expect(api.me()).rejects.toMatchObject({ code: "network_error" });
  });

  it("sends the bearer token and the CSRF header on refresh", async () => {
    const fetchMock = vi.fn().mockResolvedValueOnce(json(200, tokenBody("t1"))).mockResolvedValueOnce(json(200, {}));
    vi.stubGlobal("fetch", fetchMock);
    await login("a@b.example.com", "pw");
    await request("/auth/me");
    const headers = fetchMock.mock.calls[1]![1].headers as Headers;
    expect(headers.get("Authorization")).toBe("Bearer t1");

    fetchMock.mockResolvedValueOnce(json(200, tokenBody("t2")));
    await refreshSession();
    const refreshHeaders = fetchMock.mock.calls[2]![1].headers as Headers;
    expect(refreshHeaders.get("X-Requested-With")).toBe("fetch");
  });

  it("refreshes under a cross-tab Web Lock, so tabs never send a superseded cookie", async () => {
    const order: string[] = [];
    const request = vi.fn(async (name: string, cb: () => Promise<unknown>) => {
      order.push(`lock:${name}`);
      const result = await cb();
      order.push("unlock");
      return result;
    });
    vi.stubGlobal("navigator", { ...navigator, locks: { request } });
    vi.stubGlobal("fetch", vi.fn(async () => {
      order.push("fetch");
      return json(200, tokenBody("locked"));
    }));
    await refreshSession();
    expect(order).toEqual([`lock:${REFRESH_LOCK}`, "fetch", "unlock"]);
    vi.unstubAllGlobals();
  });

  it("retries once when another tab rotated the cookie first", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json(409, { error: { code: "refresh_superseded" } }))
      .mockResolvedValueOnce(json(200, tokenBody("after-race")));
    vi.stubGlobal("fetch", fetchMock);
    const data = await refreshSession();
    expect(data?.access_token).toBe("after-race");
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("asks to recover when the retry still sends the superseded cookie", async () => {
    const superseded = () => json(409, { error: { code: "refresh_superseded" } });
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(superseded())
      .mockResolvedValueOnce(superseded())
      .mockResolvedValueOnce(json(200, tokenBody("recovered")));
    vi.stubGlobal("fetch", fetchMock);
    const data = await refreshSession();
    expect(data?.access_token).toBe("recovered");
    expect(fetchMock).toHaveBeenCalledTimes(3);
    const headersOf = (call: number) => new Headers((fetchMock.mock.calls[call]?.[1] as RequestInit | undefined)?.headers);
    expect(headersOf(0).get("X-Refresh-Recover")).toBeNull();
    expect(headersOf(1).get("X-Refresh-Recover")).toBeNull();
    expect(headersOf(2).get("X-Refresh-Recover")).toBe("1");
  });

  it("keeps the session when a refresh fails for a transient reason", async () => {
    setAccessToken("expired");
    const lost = vi.fn();
    const off = onSessionExpired(lost);
    vi.stubGlobal("fetch", vi.fn(async (url: string) =>
      url.endsWith("/auth/refresh")
        ? json(503, { error: { code: "service_unavailable" } })
        : json(401, { error: { code: "unauthorized" } }),
    ));
    await expect(request("/a")).rejects.toMatchObject({ status: 503, code: "service_unavailable" });
    expect(lost).not.toHaveBeenCalled();
    off();
  });

  it("refreshes once for concurrent 401s and retries", async () => {
    setAccessToken("expired");
    let refreshes = 0;
    vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
      if (url.endsWith("/auth/refresh")) {
        refreshes += 1;
        return json(200, tokenBody("fresh"));
      }
      const auth = (init.headers as Headers).get("Authorization");
      return auth === "Bearer fresh" ? json(200, { ok: true }) : json(401, { error: { code: "unauthorized" } });
    }));
    const results = await Promise.all([request("/a"), request("/b"), request("/c")]);
    expect(results).toEqual([{ ok: true }, { ok: true }, { ok: true }]);
    expect(refreshes).toBe(1);
  });

  it("returns the readiness body on 503", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(
      json(503, { status: "not_ready", version: "0.1.0", checks: { database: "ok", redis: "fail" } }),
    ));
    await expect(api.readiness()).resolves.toMatchObject({ status: "not_ready" });
  });

  it("reports a lost session when refresh cannot restore it", async () => {
    setAccessToken("expired");
    const lost = vi.fn();
    const unsubscribe = onSessionExpired(lost);
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(401, { error: { code: "unauthorized" } })));
    await expect(request("/auth/me")).rejects.toMatchObject({ status: 401 });
    expect(lost).toHaveBeenCalledTimes(1);
    unsubscribe();
  });
});
