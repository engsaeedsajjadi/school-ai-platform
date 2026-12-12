/**
 * Crash reporting to the school's own server (POST /api/v1/client-reports), not a third party.
 * The server strips emails, tokens and phone numbers again before it logs (ADR-0023), but the app
 * already sends only the error, the stack and the screen name: never form contents or answers.
 * Reports that cannot be sent wait in storage (at most 20) and go with the next start.
 */
import type { KeyValueStore } from "@school/api-client";
import { Platform } from "react-native";

export type ClientReport = {
  app: "mobile";
  platform: "android" | "ios" | "web";
  app_version: string;
  os_version: string;
  kind: "js_error" | "unhandled_rejection" | "render_error" | "native_crash";
  message: string;
  stack: string;
  screen: string;
  occurred_at: string;
  fatal: boolean;
};

const QUEUE = "crash-queue.v1";
const MAX_QUEUED = 20;

export function buildReport(
  error: unknown,
  kind: ClientReport["kind"],
  ctx: { appVersion: string; screen: string; fatal: boolean; now?: Date },
): ClientReport {
  const e = error instanceof Error ? error : new Error(String(error));
  const os = Platform.OS === "android" || Platform.OS === "ios" ? Platform.OS : "web";
  return {
    app: "mobile",
    platform: os,
    app_version: ctx.appVersion.slice(0, 32),
    os_version: String(Platform.Version ?? "").slice(0, 64),
    kind,
    message: `${e.name}: ${e.message}`.slice(0, 1000),
    stack: (e.stack ?? "").slice(0, 16000),
    screen: ctx.screen.split("?")[0]!.slice(0, 200),
    occurred_at: (ctx.now ?? new Date()).toISOString(),
    fatal: ctx.fatal,
  };
}

export class CrashReporter {
  constructor(
    private readonly store: KeyValueStore,
    private readonly server: () => string | null,
    private readonly send: typeof fetch = (...a) => fetch(...a),
  ) {}

  async report(r: ClientReport): Promise<void> {
    const queued = await this.queued();
    queued.push(r);
    await this.store.setItem(QUEUE, JSON.stringify(queued.slice(-MAX_QUEUED)));
    await this.flush();
  }

  async queued(): Promise<ClientReport[]> {
    try {
      return JSON.parse((await this.store.getItem(QUEUE)) ?? "[]") as ClientReport[];
    } catch {
      return [];
    }
  }

  /** Sends what is waiting; stops at the first failure and keeps the rest. A 4xx is dropped. */
  async flush(): Promise<number> {
    const server = this.server();
    if (!server) return 0;
    const queued = await this.queued();
    let sent = 0;
    for (const r of queued) {
      try {
        const res = await this.send(`${server}/api/v1/client-reports`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(r),
        });
        if (res.status >= 500 || res.status === 429) break;
      } catch {
        break;
      }
      sent++;
    }
    await this.store.setItem(QUEUE, JSON.stringify(queued.slice(sent)));
    return sent;
  }
}

type GlobalErrorUtils = {
  getGlobalHandler: () => (error: unknown, isFatal?: boolean) => void;
  setGlobalHandler: (fn: (error: unknown, isFatal?: boolean) => void) => void;
};

/** Reports uncaught errors, then hands them to React Native's own handler (the red box / crash). */
export function installGlobalHandler(onError: (error: unknown, fatal: boolean) => void): void {
  const eu = (globalThis as { ErrorUtils?: GlobalErrorUtils }).ErrorUtils;
  if (!eu) return;
  const previous = eu.getGlobalHandler();
  eu.setGlobalHandler((error, isFatal) => {
    try {
      onError(error, Boolean(isFatal));
    } finally {
      previous(error, isFatal);
    }
  });
}
