import { ApiError, NetworkError, type KeyValueStore } from "@school/api-client";

import { buildReport, CrashReporter } from "@/src/crash";
import { loadWithCache } from "@/src/resource";

function memory(): KeyValueStore & { data: Map<string, string> } {
  const data = new Map<string, string>();
  return {
    data,
    getItem: async (k) => data.get(k) ?? null,
    setItem: async (k, v) => void data.set(k, v),
    removeItem: async (k) => void data.delete(k),
  };
}

describe("offline copy", () => {
  it("saves a good answer and shows it, marked as saved, when the connection drops", async () => {
    const store = memory();
    const fresh = await loadWithCache(store, "cache:u:t:exams", async () => [1, 2], () => 1000);
    expect(fresh).toEqual({ data: [1, 2], savedAt: null });
    const offline = await loadWithCache(store, "cache:u:t:exams", async () => {
      throw new NetworkError("offline");
    });
    expect(offline).toEqual({ data: [1, 2], savedAt: 1000 });
  });
  it("never shows the saved copy when the server refuses", async () => {
    const store = memory();
    await loadWithCache(store, "k", async () => "secret");
    await expect(loadWithCache(store, "k", async () => Promise.reject(new ApiError(403, "forbidden", "no")))).rejects.toBeInstanceOf(ApiError);
  });
  it("falls back on a server error but fails plainly with nothing saved", async () => {
    const store = memory();
    await expect(loadWithCache(store, "k", async () => Promise.reject(new NetworkError("down")))).rejects.toBeInstanceOf(NetworkError);
  });
});

describe("crash reports", () => {
  const report = (msg: string) => buildReport(new TypeError(msg), "js_error", { appVersion: "1.0.0", screen: "/exam/1?token=abc", fatal: false, now: new Date(0) });

  it("drops the query from the screen and keeps the fields the API takes", () => {
    const r = report("boom");
    expect(r.screen).toBe("/exam/1");
    expect(r.message).toBe("TypeError: boom");
    expect(r.occurred_at).toBe("1970-01-01T00:00:00.000Z");
  });

  it("queues while offline, sends later, and drops what the server rejects", async () => {
    const store = memory();
    const calls: string[] = [];
    let mode: "down" | "ok" | "bad" = "down";
    const send = (async (url: string) => {
      calls.push(String(url));
      if (mode === "down") throw new Error("offline");
      return { status: mode === "ok" ? 202 : 422 } as Response;
    }) as unknown as typeof fetch;
    const r = new CrashReporter(store, () => "https://school.example.ir", send);
    await r.report(report("a"));
    await r.report(report("b"));
    expect(await r.queued()).toHaveLength(2);
    mode = "bad";
    expect(await r.flush()).toBe(2);
    expect(await r.queued()).toHaveLength(0);
    expect(calls.every((u) => u === "https://school.example.ir/api/v1/client-reports")).toBe(true);
  });

  it("keeps at most 20 waiting reports and stops on a busy server", async () => {
    const store = memory();
    const r = new CrashReporter(store, () => null);
    for (let i = 0; i < 25; i++) await r.report(report(String(i)));
    const q = await r.queued();
    expect(q).toHaveLength(20);
    expect(q[0]!.message).toBe("TypeError: 5");
    const busy = new CrashReporter(store, () => "https://s", (async () => ({ status: 503 }) as Response) as unknown as typeof fetch);
    expect(await busy.flush()).toBe(0);
    expect(await busy.queued()).toHaveLength(20);
  });
});
