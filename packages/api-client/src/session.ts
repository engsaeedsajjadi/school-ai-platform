/**
 * A signed-in session for the native apps (ADR-0023).
 *
 * - The access token lives only in memory. The refresh token lives in the OS keystore
 *   (iOS Keychain / Android Keystore through expo-secure-store, or the desktop's keyring),
 *   behind the small `SecretStore` interface so this file has no platform code.
 * - Every request carries the access token. A 401 refreshes once at /auth/native/refresh and
 *   retries; concurrent 401s share one refresh, because a second use of a rotated token is
 *   treated by the server as theft and ends the session.
 * - When the refresh is refused the stored token is wiped and `onSignedOut` runs.
 */

import createClient, { type Client } from "openapi-fetch";

import type { components, paths } from "./schema";

export type Schemas = components["schemas"];
export type User = Schemas["UserOut"];
export type TokenResponse = Schemas["TokenResponse"];
export type MfaChallenge = Schemas["MfaChallenge"];

export interface SecretStore {
  get(): Promise<string | null>;
  set(value: string | null): Promise<void>;
}

/** A store that forgets everything when the process ends (tests, "do not remember me"). */
export function memoryStore(initial: string | null = null): SecretStore {
  let value = initial;
  return {
    get: async () => value,
    set: async (v) => {
      value = v;
    },
  };
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** The network itself failed (no route, DNS, timeout): the request may be tried again. */
export class NetworkError extends Error {
  constructor(cause: unknown) {
    super("The server could not be reached", { cause });
    this.name = "NetworkError";
  }
}

export type SessionOptions = {
  /** The API origin, for example https://school.example.com (no trailing /api/v1). */
  baseUrl: string;
  store: SecretStore;
  fetch?: typeof fetch;
  /** Abort a request that has not answered in this many milliseconds. */
  timeoutMs?: number;
  onSignedOut?: (reason: "refused" | "logout") => void;
  /** Sent as User-Agent where the platform lets us, so the session list names the device. */
  userAgent?: string;
};

export type LoginResult = { kind: "signed_in"; user: User } | { kind: "mfa"; challenge: MfaChallenge };

async function errorFrom(res: Response): Promise<ApiError> {
  let code = "http_error";
  let message = `HTTP ${res.status}`;
  let details: unknown;
  try {
    const body = (await res.clone().json()) as { error?: { code?: string; message?: string; details?: unknown } };
    if (body.error) {
      code = body.error.code ?? code;
      message = body.error.message ?? message;
      details = body.error.details;
    }
  } catch {
    // not JSON: keep the status line
  }
  return new ApiError(res.status, code, message, details);
}

export class Session {
  readonly api: Client<paths>;
  private access: string | null = null;
  private accessExpiresAt = 0;
  private refreshing: Promise<boolean> | null = null;
  private readonly raw: typeof fetch;

  constructor(private readonly opts: SessionOptions) {
    this.raw = opts.fetch ?? globalThis.fetch.bind(globalThis);
    this.api = createClient<paths>({ baseUrl: opts.baseUrl.replace(/\/+$/, ""), fetch: (req) => this.send(req) });
  }

  get signedIn(): boolean {
    return this.access !== null;
  }

  /** Restores a session from the stored refresh token. False when there is none or it is refused. */
  async resume(): Promise<boolean> {
    return (await this.opts.store.get()) ? this.refresh() : false;
  }

  async login(email: string, password: string): Promise<LoginResult> {
    const res = await this.call("/api/v1/auth/login", { email, password, client: "native" });
    const body = (await res.json()) as TokenResponse | MfaChallenge;
    if ("mfa_token" in body) return { kind: "mfa", challenge: body };
    await this.accept(body);
    return { kind: "signed_in", user: body.user };
  }

  async verifyMfa(challenge: MfaChallenge, code: string): Promise<User> {
    const res = await this.call("/api/v1/auth/mfa/verify", { mfa_token: challenge.mfa_token, code, client: "native" });
    const body = (await res.json()) as TokenResponse;
    await this.accept(body);
    return body.user;
  }

  /** Ends the session on the server too; a failure there still forgets it on this device. */
  async logout(): Promise<void> {
    try {
      if (this.access) await this.api.POST("/api/v1/auth/logout");
    } catch {
      // offline: the server session expires on its own; the token is gone from here below
    }
    this.access = null;
    await this.opts.store.set(null);
    this.opts.onSignedOut?.("logout");
  }

  /** Forgets the session on this device only (for example after a refused refresh). */
  private async drop(): Promise<void> {
    this.access = null;
    await this.opts.store.set(null);
    this.opts.onSignedOut?.("refused");
  }

  private async accept(body: TokenResponse): Promise<void> {
    if (!body.refresh_token) throw new ApiError(500, "no_refresh_token", "The server did not issue a native session");
    await this.opts.store.set(body.refresh_token);
    this.access = body.access_token;
    this.accessExpiresAt = Date.now() + body.expires_in * 1000;
  }

  /** One refresh at a time: everyone waiting shares the answer. */
  refresh(): Promise<boolean> {
    this.refreshing ??= this.doRefresh().finally(() => {
      this.refreshing = null;
    });
    return this.refreshing;
  }

  private async doRefresh(attempt = 0): Promise<boolean> {
    const token = await this.opts.store.get();
    if (!token) return false;
    let res: Response;
    try {
      res = await this.fetchRaw(this.url("/api/v1/auth/native/refresh"), {
        method: "POST",
        headers: this.headers({ "Content-Type": "application/json" }),
        body: JSON.stringify({ refresh_token: token }),
      });
    } catch (err) {
      throw new NetworkError(err);
    }
    if (res.ok) {
      await this.accept((await res.json()) as TokenResponse);
      return true;
    }
    if (res.status === 409 && attempt < 3) {
      // Another process of this app rotated the token a moment ago; it stored the new one.
      await new Promise((r) => setTimeout(r, 250 * (attempt + 1)));
      if ((await this.opts.store.get()) !== token) return this.doRefresh(attempt + 1);
    }
    if (res.status >= 500) throw await errorFrom(res); // the server is unwell: keep the token
    await this.drop();
    return false;
  }

  private url(path: string): string {
    return `${this.opts.baseUrl.replace(/\/+$/, "")}${path}`;
  }

  private headers(extra: Record<string, string> = {}): Headers {
    const h = new Headers(extra);
    if (this.opts.userAgent) h.set("User-Agent", this.opts.userAgent);
    return h;
  }

  private async fetchRaw(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), this.opts.timeoutMs ?? 20_000);
    try {
      return await this.raw(input, { ...init, signal: ctl.signal });
    } finally {
      clearTimeout(timer);
    }
  }

  /** A JSON POST outside the typed client, for the sign-in calls that come before a session. */
  private async call(path: string, body: unknown): Promise<Response> {
    let res: Response;
    try {
      res = await this.fetchRaw(this.url(path), {
        method: "POST",
        headers: this.headers({ "Content-Type": "application/json" }),
        body: JSON.stringify(body),
      });
    } catch (err) {
      throw new NetworkError(err);
    }
    if (!res.ok) throw await errorFrom(res);
    return res;
  }

  /** The fetch behind the typed client: adds the token, refreshes once on 401, maps errors. */
  private async send(req: Request): Promise<Response> {
    if (this.access && Date.now() > this.accessExpiresAt - 15_000) await this.refresh().catch(() => false);
    const retry = req.clone();
    const attempt = async (r: Request): Promise<Response> => {
      const headers = new Headers(r.headers);
      if (this.access) headers.set("Authorization", `Bearer ${this.access}`);
      if (this.opts.userAgent) headers.set("User-Agent", this.opts.userAgent);
      try {
        return await this.fetchRaw(new Request(r, { headers }));
      } catch (err) {
        throw new NetworkError(err);
      }
    };
    let res = await attempt(req);
    if (res.status === 401 && (await this.refresh())) res = await attempt(retry);
    if (!res.ok) throw await errorFrom(res);
    return res;
  }
}

/** Unwraps a typed call: the data, or the error the server sent. */
export async function must<T>(p: Promise<{ data?: T; error?: unknown; response: Response }>): Promise<T> {
  const { data, response } = await p;
  if (data === undefined) {
    if (response.status === 204) return undefined as T;
    throw await errorFrom(response);
  }
  return data;
}
