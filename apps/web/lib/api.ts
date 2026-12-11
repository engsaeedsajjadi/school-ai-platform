/**
 * Typed client for the Core API. The access token lives only in memory; the refresh token is
 * an HttpOnly cookie the browser sends to /api/v1/auth/* (same origin via Next.js rewrites).
 */

export type Membership = {
  tenant_id: string;
  tenant_name: string;
  tenant_slug: string;
  role: string;
};

export type User = {
  id: string;
  email: string;
  display_name: string;
  platform_role: string | null;
  permissions: string[];
  memberships: Membership[];
};

export type TokenResponse = {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: User;
};

export type Readiness = {
  status: "ready" | "not_ready";
  version: string;
  checks: Record<string, "ok" | "fail">;
};

export type Tenant = {
  id: string;
  organization_id: string;
  name: string;
  slug: string;
  status: "active" | "suspended";
  created_at: string;
};

export type TenantPage = { items: Tenant[]; total: number; limit: number; offset: number };

export type TenantBootstrapInput = {
  organization_name: string;
  tenant_name: string;
  tenant_slug: string;
  owner_email: string;
  owner_display_name: string;
  owner_initial_password: string | null;
};

export type TenantBootstrapResult = { tenant: Tenant; owner_user_id: string; owner_created: boolean };

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly correlationId: string | null,
    readonly details: unknown = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

const BASE = "/api/v1";
let accessToken: string | null = null;
let refreshInFlight: Promise<TokenResponse | null> | null = null;

const sessionLostListeners = new Set<() => void>();

/** Called when an authenticated request fails and the refresh cookie cannot restore the session. */
export function onSessionExpired(listener: () => void): () => void {
  sessionLostListeners.add(listener);
  return () => {
    sessionLostListeners.delete(listener);
  };
}

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

async function toApiError(res: Response): Promise<ApiError> {
  try {
    const body = (await res.json()) as {
      error?: { code?: string; message?: string; correlation_id?: string; details?: unknown };
    };
    const e = body.error ?? {};
    return new ApiError(
      res.status,
      e.code ?? "internal_error",
      e.message ?? res.statusText,
      e.correlation_id ?? res.headers.get("x-correlation-id"),
      e.details ?? null,
    );
  } catch {
    return new ApiError(res.status, "internal_error", res.statusText, res.headers.get("x-correlation-id"));
  }
}

async function send(path: string, init: RequestInit, withAuth: boolean): Promise<Response> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (init.body !== undefined) headers.set("Content-Type", "application/json");
  if (withAuth && accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  try {
    return await fetch(`${BASE}${path}`, { ...init, headers, credentials: "same-origin" });
  } catch {
    throw new ApiError(0, "network_error", "Network error", null);
  }
}

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

async function refreshNow(): Promise<TokenResponse | null> {
  let res = await send("/auth/refresh", { method: "POST", headers: { "X-Requested-With": "fetch" } }, false);
  if (res.status === 409) {
    // Another tab rotated the shared cookie a moment ago (browsers without Web Locks, e.g.
    // plain-HTTP on-prem installs). The browser now holds the new cookie: retry once.
    await sleep(250);
    res = await send("/auth/refresh", { method: "POST", headers: { "X-Requested-With": "fetch" } }, false);
  }
  if (res.status === 401) {
    // Only a refused refresh cookie ends the session.
    setAccessToken(null);
    return null;
  }
  // A transient failure (5xx, 429, network) keeps the session; the caller sees the error.
  if (!res.ok) throw await toApiError(res);
  const data = (await res.json()) as TokenResponse;
  setAccessToken(data.access_token);
  return data;
}

/** Name of the Web Lock that serialises refreshes across this origin's tabs. */
export const REFRESH_LOCK = "school-auth-refresh";

/**
 * Refresh once even if many requests notice an expired token at the same time. Tabs share
 * one refresh cookie, so refreshes from different tabs also run one after another (Web
 * Locks): the second tab then sends the cookie the first one just rotated, instead of the
 * superseded one, which the API would treat as token theft and revoke the whole session.
 */
export function refreshSession(): Promise<TokenResponse | null> {
  refreshInFlight ??= (async () => {
    try {
      const locks = typeof navigator === "undefined" ? undefined : navigator.locks;
      return locks ? await locks.request(REFRESH_LOCK, refreshNow) : await refreshNow();
    } finally {
      refreshInFlight = null;
    }
  })();
  return refreshInFlight;
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res = await send(path, init, true);
  if (res.status === 401 && accessToken !== null) {
    const refreshed = await refreshSession();
    if (refreshed) res = await send(path, init, true);
    else sessionLostListeners.forEach((listener) => listener());
  }
  if (!res.ok) throw await toApiError(res);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export async function login(email: string, password: string): Promise<TokenResponse> {
  const res = await send("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }, false);
  if (!res.ok) throw await toApiError(res);
  const data = (await res.json()) as TokenResponse;
  setAccessToken(data.access_token);
  return data;
}

export async function logout(): Promise<void> {
  try {
    await request<void>("/auth/logout", { method: "POST" });
  } finally {
    setAccessToken(null);
  }
}

export const api = {
  readiness: async (): Promise<Readiness> => {
    // 503 still carries a Readiness body; show it rather than a generic error.
    const res = await send("/platform/health/ready", { method: "GET" }, false);
    if (res.status === 200 || res.status === 503) return (await res.json()) as Readiness;
    throw await toApiError(res);
  },
  me: () => request<User>("/auth/me"),
  listTenants: (limit = 20, offset = 0) =>
    request<TenantPage>(`/platform/tenants?limit=${limit}&offset=${offset}`),
  bootstrapTenant: (input: TenantBootstrapInput) =>
    request<TenantBootstrapResult>("/platform/tenants", { method: "POST", body: JSON.stringify(input) }),
};
