/**
 * Typed client for the Core API. The access token lives only in memory; the refresh token is
 * an HttpOnly cookie the browser sends to /api/v1/auth/* (same origin via Next.js rewrites).
 */

export type Membership = {
  tenant_id: string;
  tenant_name: string;
  tenant_slug: string;
  role: string;
  school_id: string | null;
};

export type User = {
  id: string;
  email: string;
  display_name: string;
  platform_role: string | null;
  permissions: string[];
  memberships: Membership[];
  mfa_enabled: boolean;
};

export type TokenResponse = {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: User;
};

/** Password was right but the account has TOTP: a second step is needed, no session yet. */
export type MfaChallenge = { mfa_required: true; mfa_token: string; expires_in: number };

export type LoginResult = TokenResponse | MfaChallenge;

export function isMfaChallenge(r: LoginResult): r is MfaChallenge {
  return "mfa_required" in r && r.mfa_required === true;
}

export type TotpSetup = { secret: string; otpauth_uri: string };

export type TenantAccess = {
  tenant: Tenant;
  roles: string[];
  permissions: string[];
  school_ids: string[];
  /** Schools where the caller may manage members; null = the whole tenant. */
  member_school_ids: string[] | null;
  via_support_grant: boolean;
};

export type School = {
  id: string;
  name: string;
  code: string;
  timezone: string;
  status: "active" | "archived";
  created_at: string;
};

export type SchoolInput = { name: string; code: string; timezone: string };

export type Member = {
  membership_id: string;
  user_id: string;
  email: string;
  display_name: string;
  role: string;
  school_id: string | null;
  status: "active" | "suspended";
};

/** Server-side filters for the member list (search is a literal substring of name or email). */
export type MemberFilter = { role?: string; schoolId?: string; q?: string };

export type MemberPage = { items: Member[]; total: number; limit: number; offset: number };

export type MemberInput = {
  email: string;
  display_name: string;
  role: string;
  school_id: string | null;
  initial_password: string | null;
};

export type MemberCreated = { member: Member; user_created: boolean };

export type GuardianRelationship = "mother" | "father" | "legal_guardian" | "other";

export type GuardianRelation = {
  id: string;
  guardian_user_id: string;
  guardian_name: string;
  student_user_id: string;
  student_name: string;
  relationship: GuardianRelationship;
  status: "active" | "revoked";
  created_at: string;
};

export type Child = {
  student_user_id: string;
  display_name: string;
  relationship: GuardianRelationship;
  school_ids: string[];
};

export type SupportGrant = {
  id: string;
  support_user_id: string;
  support_user_email: string;
  reason: string;
  created_at: string;
  expires_at: string;
  revoked_at: string | null;
  active: boolean;
};

export type SupportGrantInput = { support_user_email: string; reason: string; duration_hours: number };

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

export async function login(email: string, password: string): Promise<LoginResult> {
  const res = await send("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }, false);
  if (!res.ok) throw await toApiError(res);
  const data = (await res.json()) as LoginResult;
  if (!isMfaChallenge(data)) setAccessToken(data.access_token);
  return data;
}

/** Second login step: exchange the short-lived challenge and a TOTP code for a session. */
export async function verifyMfa(mfaToken: string, code: string): Promise<TokenResponse> {
  const res = await send(
    "/auth/mfa/verify",
    { method: "POST", body: JSON.stringify({ mfa_token: mfaToken, code }) },
    false,
  );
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

  totpSetup: () => request<TotpSetup>("/auth/mfa/totp/setup", { method: "POST" }),
  // Changing a factor needs the account password too, so a stolen session cannot do it.
  totpEnable: (code: string, password: string) =>
    request<User>("/auth/mfa/totp/enable", { method: "POST", body: JSON.stringify({ code, password }) }),
  totpDisable: (code: string, password: string) =>
    request<User>("/auth/mfa/totp/disable", { method: "POST", body: JSON.stringify({ code, password }) }),

  tenantAccess: (tenantId: string) => request<TenantAccess>(`${t(tenantId)}/access`),
  listSchools: (tenantId: string) => request<School[]>(`${t(tenantId)}/schools`),
  createSchool: (tenantId: string, input: SchoolInput) =>
    request<School>(`${t(tenantId)}/schools`, { method: "POST", body: JSON.stringify(input) }),
  listMembers: (tenantId: string, limit = 50, offset = 0, filter: MemberFilter = {}) => {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (filter.role) params.set("role", filter.role);
    if (filter.schoolId) params.set("school_id", filter.schoolId);
    if (filter.q?.trim()) params.set("q", filter.q.trim());
    return request<MemberPage>(`${t(tenantId)}/members?${params.toString()}`);
  },
  addMember: (tenantId: string, input: MemberInput) =>
    request<MemberCreated>(`${t(tenantId)}/members`, { method: "POST", body: JSON.stringify(input) }),
  setMemberStatus: (tenantId: string, membershipId: string, status: Member["status"]) =>
    request<Member>(`${t(tenantId)}/members/${encodeURIComponent(membershipId)}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),
  listGuardianRelations: (tenantId: string) => request<GuardianRelation[]>(`${t(tenantId)}/guardian-relations`),
  createGuardianRelation: (
    tenantId: string,
    input: { guardian_user_id: string; student_user_id: string; relationship: GuardianRelationship },
  ) =>
    request<GuardianRelation>(`${t(tenantId)}/guardian-relations`, {
      method: "POST",
      body: JSON.stringify(input),
    }),
  revokeGuardianRelation: (tenantId: string, id: string) =>
    request<GuardianRelation>(`${t(tenantId)}/guardian-relations/${encodeURIComponent(id)}/revoke`, {
      method: "POST",
    }),
  myChildren: (tenantId: string) => request<Child[]>(`${t(tenantId)}/my-children`),
  listSupportGrants: (tenantId: string) => request<SupportGrant[]>(`${t(tenantId)}/support-grants`),
  createSupportGrant: (tenantId: string, input: SupportGrantInput) =>
    request<SupportGrant>(`${t(tenantId)}/support-grants`, { method: "POST", body: JSON.stringify(input) }),
  revokeSupportGrant: (tenantId: string, id: string) =>
    request<SupportGrant>(`${t(tenantId)}/support-grants/${encodeURIComponent(id)}/revoke`, { method: "POST" }),
};

function t(tenantId: string): string {
  return `/tenants/${encodeURIComponent(tenantId)}`;
}
