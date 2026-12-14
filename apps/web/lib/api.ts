/**
 * Typed client for the Core API. The access token lives only in memory; the refresh token is
 * an HttpOnly cookie the browser sends to /api/v1/auth/* (same origin via Next.js rewrites).
 */

import type { Locale, Theme } from "./i18n";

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
  phone: string | null;
  platform_role: string | null;
  permissions: string[];
  memberships: Membership[];
  mfa_enabled: boolean;
  must_change_password: boolean;
  locale: Locale;
  theme: Theme;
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
  region_ids: string[];
  /** Schools where the caller may manage members; null = the whole tenant. */
  member_school_ids: string[] | null;
  via_support_grant: boolean;
};

export type School = {
  id: string;
  region_id: string | null;
  name: string;
  code: string;
  timezone: string;
  status: "active" | "archived";
  created_at: string;
};

export type SchoolInput = { name: string; code: string; timezone: string; region_id?: string | null };

export type Member = {
  membership_id: string;
  user_id: string;
  email: string;
  display_name: string;
  role: string;
  school_id: string | null;
  region_id: string | null;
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
  region_id?: string | null;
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
  status: "pending" | "active" | "revoked";
  created_at: string;
  verified_at: string | null;
  verification_method: VerificationMethod | null;
};

export type VerificationMethod = "in_person_documents" | "school_records" | "official_letter";
export type ConsentType = "data_processing" | "class_recording" | "ai_tutoring" | "media_publication";
export type ConsentDecision = "granted" | "withdrawn";

export type StudentProfile = { student_number: string | null; birth_date: string | null };
export type TeacherProfile = { employee_number: string | null; specialty: string | null; qualification: string | null };
export type PersonProfile = {
  user_id: string;
  display_name: string;
  email: string;
  phone: string | null;
  roles: string[];
  student: StudentProfile | null;
  teacher: TeacherProfile | null;
  can_edit: boolean;
};

export type ImportKind = "students" | "teachers" | "school_setup";
/** Sheets of the school setup workbook (D-112), in import order. */
export const SETUP_SHEETS = [
  "years",
  "grades",
  "fields",
  "subjects",
  "classes",
  "courses",
  "teachers",
  "students",
  "guardians",
  "assignments",
  "timetable",
  "holidays",
] as const;
export type SetupSheet = (typeof SETUP_SHEETS)[number];
export type ImportStatus = "validating" | "validated" | "invalid" | "committing" | "committed" | "failed";

export type ImportBatch = {
  id: string;
  school_id: string;
  kind: ImportKind;
  status: ImportStatus;
  file_name: string;
  total_rows: number;
  valid_rows: number;
  invalid_rows: number;
  created_accounts: number;
  linked_accounts: number;
  error: string | null;
  credentials_available: boolean;
  created_by_me: boolean;
  created_at: string;
  /** school_setup: sheets the uploader may write; row counts per sheet and status. */
  sheets?: SetupSheet[] | null;
  summary?: { validation?: Record<string, Record<string, number>>; commit?: Record<string, Record<string, number>> } | null;
};

export type ImportRow = {
  sheet?: SetupSheet | null;
  row_number: number;
  display_name: string | null;
  email: string | null;
  phone: string | null;
  status: "valid" | "invalid" | "skipped" | "created" | "linked";
  issues: string[];
  data?: Record<string, string> | null;
};

export type ImportBatchDetail = ImportBatch & { rows: ImportRow[] };

export type ChildConsents = {
  student_user_id: string;
  policy_version: string;
  consents: { consent_type: ConsentType; state: ConsentDecision | "none"; decided_at: string | null; decided_by_me: boolean }[];
};

export type ConsentRecord = {
  id: string;
  student_user_id: string;
  student_name: string;
  guardian_user_id: string;
  guardian_name: string;
  consent_type: ConsentType;
  decision: ConsentDecision;
  policy_version: string;
  created_at: string;
};

export type ReportCounts = {
  students: number;
  teachers: number;
  classrooms: number;
  enrollments: number;
  unenrolled_students: number;
  classrooms_without_teacher: number;
  guardians_verified: number;
  guardians_pending: number;
};

export type ReportOverview = {
  generated_at: string;
  tenant_wide: boolean;
  totals: ReportCounts;
  regions: {
    region_id: string;
    name: string;
    kind: RegionKind;
    parent_id: string | null;
    school_count: number;
    counts: ReportCounts;
  }[];
  schools: {
    school_id: string;
    name: string;
    code: string;
    region_id: string | null;
    has_active_year: boolean;
    counts: ReportCounts;
  }[];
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
  if (!headers.has("Accept")) headers.set("Accept", "application/json");
  // FormData (file upload) sets its own multipart Content-Type with the boundary.
  if (init.body !== undefined && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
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
  if (res.status === 409) {
    // Still the old cookie: the response carrying the new one never arrived (the page was
    // reloaded while a refresh was in flight). Ask the server to rotate the old one once.
    res = await send(
      "/auth/refresh",
      { method: "POST", headers: { "X-Requested-With": "fetch", "X-Refresh-Recover": "1" } },
      false,
    );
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

async function authorised(path: string, init: RequestInit): Promise<Response> {
  let res = await send(path, init, true);
  if (res.status === 401 && accessToken !== null) {
    const refreshed = await refreshSession();
    if (refreshed) res = await send(path, init, true);
    else sessionLostListeners.forEach((listener) => listener());
  }
  if (!res.ok) throw await toApiError(res);
  return res;
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await authorised(path, init);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

/** A call without the signed-in user's token (a guest of a live class has no account). */
export async function publicRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await send(path, init, false);
  if (!res.ok) throw await toApiError(res);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

/** A streamed answer (server-sent events): the open response, after the same auth handling. */
export async function requestStream(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "text/event-stream");
  return authorised(path, { ...init, headers });
}

/** A file answer (spreadsheet template, CSV) with the same auth and refresh handling. */
export async function requestFile(path: string, init: RequestInit = {}): Promise<Blob> {
  return (await authorised(path, init)).blob();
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

// --- Phase 3: regions and academic structure ------------------------------------------------

export type RegionKind = "province" | "region" | "district";
export type Region = {
  id: string;
  parent_id: string | null;
  kind: RegionKind;
  name: string;
  code: string;
  created_at: string;
};
export type RegionInput = { kind: RegionKind; name: string; code: string; parent_id: string | null };

/** Dates are calendar dates "YYYY-MM-DD" (Gregorian on the wire, Jalali in the UI). */
export type AcademicYear = {
  id: string;
  school_id: string;
  name: string;
  starts_on: string;
  ends_on: string;
  status: "planned" | "active" | "archived";
};
export type DatedInput = { name: string; starts_on: string; ends_on: string };
export type Term = { id: string; academic_year_id: string; name: string; starts_on: string; ends_on: string };
export type GradeLevel = { id: string; name: string; level: number };
export type StudyField = { id: string; name: string; code: string };
export type Subject = { id: string; name: string; code: string; grade_level_id: string | null };
export type Classroom = {
  id: string;
  school_id: string;
  academic_year_id: string;
  grade_level_id: string;
  field_id: string | null;
  name: string;
  capacity: number;
  status: "active" | "archived";
  enrolled: number;
};
export type ClassroomInput = {
  academic_year_id: string;
  grade_level_id: string;
  field_id: string | null;
  name: string;
  capacity: number;
};
export type Enrollment = {
  id: string;
  classroom_id: string;
  student_user_id: string;
  student_name: string;
  status: "active" | "transferred" | "withdrawn";
  created_at: string;
  ended_at: string | null;
};
export type TeacherAssignment = {
  id: string;
  classroom_id: string;
  classroom_name: string;
  subject_id: string;
  subject_name: string;
  teacher_user_id: string;
  teacher_name: string;
};
export type MyClass = {
  role: "teacher" | "student";
  school_id: string;
  classroom_id: string;
  classroom_name: string;
  academic_year_name: string;
  subject_id: string | null;
  subject_name: string | null;
};

// --- Planning (phase 4) ---------------------------------------------------------------------

export type ScheduleStatus = "draft" | "active" | "archived";
export type Schedule = {
  id: string;
  school_id: string;
  academic_year_id: string;
  term_id: string | null;
  name: string;
  status: ScheduleStatus;
};
/** weekday: 0 = شنبه (Saturday) ... 6 = جمعه (Friday). Times are "HH:MM" school time. */
export type ScheduleEntry = {
  id: string;
  schedule_id: string;
  teacher_assignment_id: string;
  weekday: number;
  starts_at: string;
  ends_at: string;
  room: string | null;
  classroom_id: string;
  classroom_name: string;
  subject_id: string;
  subject_name: string;
  teacher_user_id: string;
  teacher_name: string;
};
export type EntryInput = {
  teacher_assignment_id: string;
  weekday: number;
  starts_at: string;
  ends_at: string;
  room: string | null;
};
export type ScheduleConflict = { kind: "classroom" | "teacher" | "room"; entry: ScheduleEntry };
export type MyTimetableEntry = ScheduleEntry & { role: "teacher" | "student"; school_id: string; schedule_name: string };
export type Holiday = {
  id: string;
  school_id: string | null;
  name: string;
  kind: "official" | "school";
  starts_on: string;
  ends_on: string;
};
export type HolidayInput = { name: string; kind: Holiday["kind"]; starts_on: string; ends_on: string };
export type CalendarDay = {
  date: string;
  weekday: number;
  weekend: boolean;
  holidays: string[];
  term_name: string | null;
  school_day: boolean;
};
export type Course = {
  id: string;
  school_id: string;
  academic_year_id: string;
  subject_id: string;
  grade_level_id: string;
  title: string;
  description: string | null;
};
export type CourseInput = {
  academic_year_id: string;
  subject_id: string;
  grade_level_id: string;
  title: string;
  description: string | null;
};
export type CurriculumUnit = {
  id: string;
  course_id: string;
  position: number;
  title: string;
  objectives: string | null;
  planned_sessions: number | null;
};
export type UnitInput = { title: string; objectives: string | null; planned_sessions: number | null };

/** The conflicts a refused timetable slot carries (409 schedule_conflict), or []. */
export function scheduleConflicts(err: unknown): ScheduleConflict[] {
  if (!(err instanceof ApiError) || err.code !== "schedule_conflict") return [];
  const details = err.details as { conflicts?: ScheduleConflict[] } | null;
  return details?.conflicts ?? [];
}

function post<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, { method: "POST", ...(body === undefined ? {} : { body: JSON.stringify(body) }) });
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

  updateMe: (input: { display_name?: string; phone?: string | null; locale?: Locale; theme?: Theme }) =>
    request<User>("/auth/me", { method: "PATCH", body: JSON.stringify(input) }),
  /** REM-014: ask for a one-time reset link; the answer is the same for every address. */
  requestPasswordReset: (email: string) =>
    publicRequest<{ status: "sent_if_registered"; expires_in_minutes: number }>("/auth/password-reset", {
      method: "POST",
      body: JSON.stringify({ email }),
    }),
  confirmPasswordReset: (token: string, newPassword: string) =>
    publicRequest<{ status: "password_set"; mfa_required: boolean }>("/auth/password-reset/confirm", {
      method: "POST",
      body: JSON.stringify({ token, new_password: newPassword }),
    }),
  changePassword: (currentPassword: string, newPassword: string) =>
    request<User>("/auth/password", {
      method: "POST",
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    }),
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
  verifyGuardianRelation: (tenantId: string, id: string, input: { method: VerificationMethod; note?: string }) =>
    request<GuardianRelation>(`${t(tenantId)}/guardian-relations/${encodeURIComponent(id)}/verify`, {
      method: "POST",
      body: JSON.stringify(input),
    }),
  myChildren: (tenantId: string) => request<Child[]>(`${t(tenantId)}/my-children`),
  childConsents: (tenantId: string, studentId: string) =>
    request<ChildConsents>(`${t(tenantId)}/my-children/${encodeURIComponent(studentId)}/consents`),
  recordConsent: (
    tenantId: string,
    studentId: string,
    input: { consent_type: ConsentType; decision: ConsentDecision; policy_version: string },
  ) =>
    request<ChildConsents>(`${t(tenantId)}/my-children/${encodeURIComponent(studentId)}/consents`, {
      method: "POST",
      body: JSON.stringify(input),
    }),
  consentHistory: (tenantId: string) => request<ConsentRecord[]>(`${t(tenantId)}/consents`),
  reportOverview: (tenantId: string) => request<ReportOverview>(`${t(tenantId)}/reports/overview`),
  personProfile: (tenantId: string, userId: string) =>
    request<PersonProfile>(`${t(tenantId)}/people/${encodeURIComponent(userId)}/profile`),
  saveStudentProfile: (tenantId: string, userId: string, input: StudentProfile) =>
    request<PersonProfile>(`${t(tenantId)}/people/${encodeURIComponent(userId)}/profile/student`, {
      method: "PUT",
      body: JSON.stringify(input),
    }),
  saveTeacherProfile: (tenantId: string, userId: string, input: TeacherProfile) =>
    request<PersonProfile>(`${t(tenantId)}/people/${encodeURIComponent(userId)}/profile/teacher`, {
      method: "PUT",
      body: JSON.stringify(input),
    }),
  listImports: (tenantId: string) => request<ImportBatch[]>(`${t(tenantId)}/imports`),
  getImport: (tenantId: string, id: string) =>
    request<ImportBatchDetail>(`${t(tenantId)}/imports/${encodeURIComponent(id)}`),
  uploadImport: (tenantId: string, input: { kind: ImportKind; schoolId: string; file: File }) => {
    const form = new FormData();
    form.append("kind", input.kind);
    form.append("school_id", input.schoolId);
    form.append("file", input.file);
    return request<ImportBatch>(`${t(tenantId)}/imports`, { method: "POST", body: form });
  },
  commitImport: (tenantId: string, id: string) =>
    request<ImportBatch>(`${t(tenantId)}/imports/${encodeURIComponent(id)}/commit`, { method: "POST" }),
  importTemplate: (tenantId: string, kind: ImportKind, sample = false) =>
    requestFile(`${t(tenantId)}/imports/template?kind=${kind}${sample ? "&sample=true" : ""}`),
  takeImportCredentials: (tenantId: string, id: string) =>
    requestFile(`${t(tenantId)}/imports/${encodeURIComponent(id)}/credentials`, { method: "POST" }),
  listSupportGrants: (tenantId: string) => request<SupportGrant[]>(`${t(tenantId)}/support-grants`),
  createSupportGrant: (tenantId: string, input: SupportGrantInput) =>
    request<SupportGrant>(`${t(tenantId)}/support-grants`, { method: "POST", body: JSON.stringify(input) }),
  revokeSupportGrant: (tenantId: string, id: string) =>
    request<SupportGrant>(`${t(tenantId)}/support-grants/${encodeURIComponent(id)}/revoke`, { method: "POST" }),
};

export const academics = {
  listYears: (tid: string, sid: string) => request<AcademicYear[]>(`${s(tid, sid)}/academic-years`),
  createYear: (tid: string, sid: string, input: DatedInput) => post<AcademicYear>(`${s(tid, sid)}/academic-years`, input),
  activateYear: (tid: string, sid: string, yearId: string) =>
    post<AcademicYear>(`${s(tid, sid)}/academic-years/${encodeURIComponent(yearId)}/activate`),
  listTerms: (tid: string, sid: string, yearId: string) =>
    request<Term[]>(`${s(tid, sid)}/academic-years/${encodeURIComponent(yearId)}/terms`),
  createTerm: (tid: string, sid: string, yearId: string, input: DatedInput) =>
    post<Term>(`${s(tid, sid)}/academic-years/${encodeURIComponent(yearId)}/terms`, input),
  listGradeLevels: (tid: string, sid: string) => request<GradeLevel[]>(`${s(tid, sid)}/grade-levels`),
  createGradeLevel: (tid: string, sid: string, input: { name: string; level: number }) =>
    post<GradeLevel>(`${s(tid, sid)}/grade-levels`, input),
  listFields: (tid: string, sid: string) => request<StudyField[]>(`${s(tid, sid)}/fields`),
  createField: (tid: string, sid: string, input: { name: string; code: string }) =>
    post<StudyField>(`${s(tid, sid)}/fields`, input),
  listSubjects: (tid: string, sid: string) => request<Subject[]>(`${s(tid, sid)}/subjects`),
  createSubject: (tid: string, sid: string, input: { name: string; code: string; grade_level_id: string | null }) =>
    post<Subject>(`${s(tid, sid)}/subjects`, input),
  listClassrooms: (tid: string, sid: string, yearId?: string) =>
    request<Classroom[]>(
      `${s(tid, sid)}/classrooms${yearId ? `?academic_year_id=${encodeURIComponent(yearId)}` : ""}`,
    ),
  createClassroom: (tid: string, sid: string, input: ClassroomInput) =>
    post<Classroom>(`${s(tid, sid)}/classrooms`, input),
  roster: (tid: string, sid: string, classroomId: string) =>
    request<Enrollment[]>(`${s(tid, sid)}/classrooms/${encodeURIComponent(classroomId)}/enrollments`),
  enroll: (tid: string, sid: string, classroomId: string, studentUserId: string) =>
    post<Enrollment>(`${s(tid, sid)}/classrooms/${encodeURIComponent(classroomId)}/enrollments`, {
      student_user_id: studentUserId,
    }),
  transfer: (tid: string, sid: string, enrollmentId: string, classroomId: string) =>
    post<Enrollment>(`${s(tid, sid)}/enrollments/${encodeURIComponent(enrollmentId)}/transfer`, {
      classroom_id: classroomId,
    }),
  withdraw: (tid: string, sid: string, enrollmentId: string) =>
    post<Enrollment>(`${s(tid, sid)}/enrollments/${encodeURIComponent(enrollmentId)}/withdraw`),
  listAssignments: (tid: string, sid: string) => request<TeacherAssignment[]>(`${s(tid, sid)}/teacher-assignments`),
  createAssignment: (
    tid: string,
    sid: string,
    input: { classroom_id: string; subject_id: string; teacher_user_id: string },
  ) => post<TeacherAssignment>(`${s(tid, sid)}/teacher-assignments`, input),
  deleteAssignment: (tid: string, sid: string, id: string) =>
    request<void>(`${s(tid, sid)}/teacher-assignments/${encodeURIComponent(id)}`, { method: "DELETE" }),
  myClasses: (tid: string) => request<MyClass[]>(`${t(tid)}/my-classes`),
  listRegions: (tid: string) => request<Region[]>(`${t(tid)}/regions`),
  createRegion: (tid: string, input: RegionInput) => post<Region>(`${t(tid)}/regions`, input),
  setSchoolRegion: (tid: string, schoolId: string, regionId: string | null) =>
    request<School>(`${t(tid)}/schools/${encodeURIComponent(schoolId)}/region`, {
      method: "PATCH",
      body: JSON.stringify({ region_id: regionId }),
    }),
};

export const planning = {
  listSchedules: (tid: string, sid: string, yearId?: string) =>
    request<Schedule[]>(`${s(tid, sid)}/schedules${yearId ? `?academic_year_id=${encodeURIComponent(yearId)}` : ""}`),
  createSchedule: (tid: string, sid: string, input: { academic_year_id: string; term_id: string | null; name: string }) =>
    post<Schedule>(`${s(tid, sid)}/schedules`, input),
  setScheduleStatus: (tid: string, sid: string, id: string, status: ScheduleStatus) =>
    request<Schedule>(`${s(tid, sid)}/schedules/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    }),
  deleteSchedule: (tid: string, sid: string, id: string) =>
    request<void>(`${s(tid, sid)}/schedules/${encodeURIComponent(id)}`, { method: "DELETE" }),
  listEntries: (tid: string, sid: string, scheduleId: string) =>
    request<ScheduleEntry[]>(`${s(tid, sid)}/schedules/${encodeURIComponent(scheduleId)}/entries`),
  createEntry: (tid: string, sid: string, scheduleId: string, input: EntryInput) =>
    post<ScheduleEntry>(`${s(tid, sid)}/schedules/${encodeURIComponent(scheduleId)}/entries`, input),
  deleteEntry: (tid: string, sid: string, scheduleId: string, entryId: string) =>
    request<void>(`${s(tid, sid)}/schedules/${encodeURIComponent(scheduleId)}/entries/${encodeURIComponent(entryId)}`, {
      method: "DELETE",
    }),
  myTimetable: (tid: string) => request<MyTimetableEntry[]>(`${t(tid)}/my-timetable`),
  listHolidays: (tid: string, sid: string) => request<Holiday[]>(`${s(tid, sid)}/holidays`),
  createHoliday: (tid: string, sid: string, input: HolidayInput) => post<Holiday>(`${s(tid, sid)}/holidays`, input),
  deleteHoliday: (tid: string, sid: string, id: string) =>
    request<void>(`${s(tid, sid)}/holidays/${encodeURIComponent(id)}`, { method: "DELETE" }),
  calendar: (tid: string, sid: string, from: string, to: string) =>
    request<CalendarDay[]>(`${s(tid, sid)}/calendar?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`),
  listCourses: (tid: string, sid: string) => request<Course[]>(`${s(tid, sid)}/courses`),
  createCourse: (tid: string, sid: string, input: CourseInput) => post<Course>(`${s(tid, sid)}/courses`, input),
  deleteCourse: (tid: string, sid: string, id: string) =>
    request<void>(`${s(tid, sid)}/courses/${encodeURIComponent(id)}`, { method: "DELETE" }),
  listUnits: (tid: string, sid: string, courseId: string) =>
    request<CurriculumUnit[]>(`${s(tid, sid)}/courses/${encodeURIComponent(courseId)}/units`),
  createUnit: (tid: string, sid: string, courseId: string, input: UnitInput) =>
    post<CurriculumUnit>(`${s(tid, sid)}/courses/${encodeURIComponent(courseId)}/units`, input),
  deleteUnit: (tid: string, sid: string, courseId: string, unitId: string) =>
    request<void>(`${s(tid, sid)}/courses/${encodeURIComponent(courseId)}/units/${encodeURIComponent(unitId)}`, {
      method: "DELETE",
    }),
  reorderUnits: (tid: string, sid: string, courseId: string, unitIds: string[]) =>
    request<CurriculumUnit[]>(`${s(tid, sid)}/courses/${encodeURIComponent(courseId)}/units/order`, {
      method: "PUT",
      body: JSON.stringify({ unit_ids: unitIds }),
    }),
};

// --- Phase 5: learning content, learning paths, progress and offline sync -------------------

export type ContentKind = "video" | "audio" | "pdf" | "slide" | "handout" | "image" | "lesson";
export type ContentStatus = "draft" | "published" | "archived";
export type ContentVersion = {
  id: string;
  version: number;
  file_name: string;
  mime_type: string;
  size_bytes: number;
  sha256: string;
  created_at: string;
};
export type Content = {
  id: string;
  school_id: string;
  kind: ContentKind;
  title: string;
  description: string | null;
  body: string | null;
  course_id: string | null;
  course_title: string | null;
  unit_id: string | null;
  unit_title: string | null;
  subject_id: string | null;
  subject_name: string | null;
  grade_level_id: string | null;
  status: ContentStatus;
  required: boolean;
  downloadable: boolean;
  available_from: string | null;
  available_until: string | null;
  current_version: ContentVersion | null;
  classroom_ids: string[];
  created_by_user_id: string | null;
  editable: boolean;
  created_at: string;
  updated_at: string | null;
  row_version: number;
};
export type ContentInput = {
  kind: ContentKind;
  title: string;
  description?: string | null;
  body?: string | null;
  course_id?: string | null;
  unit_id?: string | null;
  required?: boolean;
  downloadable?: boolean;
  available_from?: string | null;
  available_until?: string | null;
  classroom_ids: string[];
};
export type ContentPatch = Partial<Omit<ContentInput, "kind">> & {
  status?: ContentStatus;
  current_version_id?: string;
};
export type ProgressReportRow = {
  student_user_id: string;
  student_name: string;
  classroom_id: string;
  percent: number;
  completed_at: string | null;
  view_count: number;
  time_spent_seconds: number;
  last_viewed_at: string | null;
};
export type PathStatus = "draft" | "published" | "archived";
export type PathItem = { content_id: string; title: string; kind: ContentKind; position: number; required: boolean };
export type LearningPath = {
  id: string;
  school_id: string;
  title: string;
  description: string | null;
  course_id: string | null;
  status: PathStatus;
  items: PathItem[];
  editable: boolean;
  created_at: string;
  updated_at: string | null;
  row_version: number;
};
export type PathItemInput = { content_id: string; required: boolean };
export type PathInput = { title: string; description?: string | null; course_id?: string | null; items: PathItemInput[] };

/** What a learner's device mirrors (see /sync/changes). */
export type LearnerContent = {
  id: string;
  school_id: string;
  kind: ContentKind;
  title: string;
  description: string | null;
  body: string | null;
  course_id: string | null;
  course_title: string | null;
  unit_id: string | null;
  unit_title: string | null;
  unit_position: number | null;
  subject_name: string | null;
  required: boolean;
  downloadable: boolean;
  available_until: string | null;
  version: ContentVersion | null;
  updated_at: string | null;
  row_version: number;
};
export type LearnerPath = {
  id: string;
  school_id: string;
  title: string;
  description: string | null;
  course_title: string | null;
  items: { content_id: string; position: number; required: boolean }[];
  row_version: number;
};
export type Progress = {
  content_id: string;
  percent: number;
  position_seconds: number;
  time_spent_seconds: number;
  view_count: number;
  first_viewed_at: string | null;
  last_viewed_at: string | null;
  completed_at: string | null;
  updated_at: string | null;
  row_version: number;
};
export type Note = { content_id: string; body: string; updated_at: string | null; row_version: number };
export type ProgressOp = {
  kind: "progress";
  op_id: string;
  content_id: string;
  occurred_at: string;
  percent?: number;
  position_seconds?: number;
  time_spent_seconds?: number;
  viewed?: boolean;
  completed?: boolean;
};
export type NoteOp = {
  kind: "note";
  op_id: string;
  content_id: string;
  occurred_at: string;
  body: string;
  base_version: number;
};
export type SyncOp = ProgressOp | NoteOp;
export type SyncResult = {
  op_id: string;
  status: "applied" | "conflict" | "rejected";
  duplicate: boolean;
  error: string | null;
  progress: Progress | null;
  note: Note | null;
};
export type Changes = {
  cursor: string;
  full: boolean;
  server_time: string;
  contents: LearnerContent[];
  content_ids: string[];
  paths: LearnerPath[];
  path_ids: string[];
  progress: Progress[];
  notes: Note[];
};
export type Download = {
  url: string;
  expires_at: string;
  version: ContentVersion;
  offline_expires_at: string | null;
};

const q = (params: Record<string, string | undefined>) => {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v) sp.set(k, v);
  const str = sp.toString();
  return str ? `?${str}` : "";
};

export const lms = {
  listContents: (tid: string, sid: string, filter: { course_id?: string; status?: string } = {}) =>
    request<Content[]>(`${s(tid, sid)}/contents${q(filter)}`),
  createContent: (tid: string, sid: string, input: ContentInput) => post<Content>(`${s(tid, sid)}/contents`, input),
  updateContent: (tid: string, sid: string, id: string, patch: ContentPatch) =>
    request<Content>(`${s(tid, sid)}/contents/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(patch) }),
  deleteContent: (tid: string, sid: string, id: string) =>
    request<void>(`${s(tid, sid)}/contents/${encodeURIComponent(id)}`, { method: "DELETE" }),
  listVersions: (tid: string, sid: string, id: string) =>
    request<ContentVersion[]>(`${s(tid, sid)}/contents/${encodeURIComponent(id)}/versions`),
  uploadVersion: (tid: string, sid: string, id: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<ContentVersion>(`${s(tid, sid)}/contents/${encodeURIComponent(id)}/versions`, { method: "POST", body: form });
  },
  progressReport: (tid: string, sid: string, id: string) =>
    request<ProgressReportRow[]>(`${s(tid, sid)}/contents/${encodeURIComponent(id)}/progress-report`),
  listPaths: (tid: string, sid: string) => request<LearningPath[]>(`${s(tid, sid)}/learning-paths`),
  createPath: (tid: string, sid: string, input: PathInput) => post<LearningPath>(`${s(tid, sid)}/learning-paths`, input),
  updatePath: (tid: string, sid: string, id: string, patch: Partial<PathInput> & { status?: PathStatus }) =>
    request<LearningPath>(`${s(tid, sid)}/learning-paths/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),
  deletePath: (tid: string, sid: string, id: string) =>
    request<void>(`${s(tid, sid)}/learning-paths/${encodeURIComponent(id)}`, { method: "DELETE" }),
  download: (tid: string, id: string, purpose: "view" | "offline") =>
    post<Download>(`${t(tid)}/learning/contents/${encodeURIComponent(id)}/download`, { purpose }),
  sync: (tid: string, clientId: string, operations: SyncOp[]) =>
    post<{ results: SyncResult[]; server_time: string }>(`${t(tid)}/sync`, { client_id: clientId, operations }),
  changes: (tid: string, cursor: string | null) =>
    request<Changes>(`${t(tid)}/sync/changes${q({ cursor: cursor ?? undefined })}`),
};

// --- Assessment: assignments, rubrics, grades (phase 6) ---------------------------------------

/** Scores travel as strings with two decimals ("17.50"). */
export type AssignmentKind = "individual" | "group";
export type AssignmentAudience = "class" | "selected";
export type AssignmentStatus = "draft" | "published" | "closed";
export type WorkStatus = "not_submitted" | "submitted" | "returned" | "graded";
export type Person = { user_id: string; display_name: string };
export type StoredFile = { id: string; file_name: string; mime_type: string; size_bytes: number };
export type Criterion = { id: string; position: number; title: string; description: string | null; max_points: string };
export type Rubric = {
  id: string;
  school_id: string;
  title: string;
  description: string | null;
  archived: boolean;
  created_by_user_id: string | null;
  in_use: boolean;
  max_points: string;
  criteria: Criterion[];
  row_version: number;
};
export type RubricInput = {
  title: string;
  description?: string | null;
  criteria: { title: string; description?: string | null; max_points: number }[];
};
export type WorkCounts = { recipients: number; submitted: number; late: number; missing: number; graded: number };
export type Assignment = {
  id: string;
  school_id: string;
  teacher_assignment_id: string;
  classroom_id: string;
  classroom_name: string;
  subject_id: string;
  subject_name: string;
  teacher_user_id: string;
  teacher_name: string;
  title: string;
  instructions: string | null;
  kind: AssignmentKind;
  audience: AssignmentAudience;
  status: AssignmentStatus;
  due_at: string;
  accept_late: boolean;
  late_until: string | null;
  max_score: string;
  rubric_id: string | null;
  unit_id: string | null;
  published_at: string | null;
  created_by_user_id: string | null;
  attachments: StoredFile[];
  students: { student_user_id: string; display_name: string; note: string | null }[];
  groups: { id: string; name: string; members: Person[] }[];
  counts: WorkCounts;
  row_version: number;
};
export type AssignmentInput = {
  teacher_assignment_id: string;
  title: string;
  instructions: string | null;
  kind: AssignmentKind;
  audience: AssignmentAudience;
  due_at: string;
  accept_late: boolean;
  late_until: string | null;
  max_score: number | null;
  rubric_id: string | null;
  unit_id: string | null;
  students: { student_user_id: string; note: string | null }[];
  groups: { name: string; student_user_ids: string[] }[];
};
export type SubmissionVersion = {
  id: string;
  version: number;
  body: string | null;
  submitted_by_user_id: string;
  submitted_by_name: string;
  created_at: string;
  late: boolean;
  files: StoredFile[];
};
export type WorkRow = {
  submission_id: string | null;
  student_user_id: string | null;
  group_id: string | null;
  name: string;
  members: Person[];
  status: WorkStatus;
  late: boolean;
  versions: number;
  last_submitted_at: string | null;
  score: string | null;
};
export type CriterionScore = { criterion_id: string; points: string; comment: string | null };
export type Grade = {
  id: string;
  student_user_id: string;
  score: string;
  max_score: string;
  feedback: string | null;
  graded_by_user_id: string;
  graded_at: string;
  criteria: CriterionScore[];
  row_version: number;
};
export type GradeEvent = {
  id: string;
  grade_id: string;
  changed_by_user_id: string;
  created_at: string;
  old_score: string | null;
  new_score: string;
  old_feedback: string | null;
  new_feedback: string | null;
  reason: string | null;
};
export type Submission = {
  id: string;
  assignment_id: string;
  student_user_id: string | null;
  group_id: string | null;
  name: string;
  members: Person[];
  status: WorkStatus;
  late: boolean;
  current_version: number;
  first_submitted_at: string;
  last_submitted_at: string;
  returned_note: string | null;
  returned_at: string | null;
  resubmit_until: string | null;
  versions: SubmissionVersion[];
  grades: Grade[];
  row_version: number;
};
export type GradeInput = {
  score?: number | null;
  criteria?: { criterion_id: string; points: number; comment?: string | null }[];
  feedback?: string | null;
  reason?: string | null;
};
export type AssignmentReportRow = {
  id: string;
  title: string;
  classroom_name: string;
  subject_name: string;
  teacher_name: string;
  status: AssignmentStatus;
  due_at: string;
  counts: WorkCounts;
};
export type MyAssignmentRow = {
  id: string;
  title: string;
  classroom_name: string;
  subject_name: string;
  teacher_name: string;
  kind: AssignmentKind;
  status: AssignmentStatus;
  due_at: string;
  accept_late: boolean;
  late_until: string | null;
  max_score: string;
  work_status: WorkStatus;
  late: boolean;
  score: string | null;
  can_submit: boolean;
};
export type MyAssignment = MyAssignmentRow & {
  instructions: string | null;
  note: string | null;
  attachments: StoredFile[];
  rubric: Criterion[];
  group: { id: string; name: string; members: Person[] } | null;
  submission: {
    id: string;
    status: WorkStatus;
    late: boolean;
    returned_note: string | null;
    returned_at: string | null;
    resubmit_until: string | null;
    versions: SubmissionVersion[];
    row_version: number;
  } | null;
  grade: Grade | null;
  submit_until: string | null;
};
export type FileLink = { url: string; expires_at: string; file: StoredFile };

const A = (tid: string, sid: string, id?: string) =>
  `${s(tid, sid)}/assignments${id ? `/${encodeURIComponent(id)}` : ""}`;

export const assessment = {
  listRubrics: (tid: string, sid: string) => request<Rubric[]>(`${s(tid, sid)}/rubrics`),
  createRubric: (tid: string, sid: string, input: RubricInput) => post<Rubric>(`${s(tid, sid)}/rubrics`, input),
  updateRubric: (tid: string, sid: string, id: string, patch: Partial<RubricInput> & { archived?: boolean }) =>
    request<Rubric>(`${s(tid, sid)}/rubrics/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(patch) }),
  deleteRubric: (tid: string, sid: string, id: string) =>
    request<void>(`${s(tid, sid)}/rubrics/${encodeURIComponent(id)}`, { method: "DELETE" }),
  list: (tid: string, sid: string) => request<Assignment[]>(A(tid, sid)),
  create: (tid: string, sid: string, input: AssignmentInput) => post<Assignment>(A(tid, sid), input),
  update: (tid: string, sid: string, id: string, patch: Partial<AssignmentInput> & { row_version?: number }) =>
    request<Assignment>(A(tid, sid, id), { method: "PATCH", body: JSON.stringify(patch) }),
  remove: (tid: string, sid: string, id: string) => request<void>(A(tid, sid, id), { method: "DELETE" }),
  publish: (tid: string, sid: string, id: string) => post<Assignment>(`${A(tid, sid, id)}/publish`),
  close: (tid: string, sid: string, id: string) => post<Assignment>(`${A(tid, sid, id)}/close`),
  addAttachment: (tid: string, sid: string, id: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<StoredFile>(`${A(tid, sid, id)}/attachments`, { method: "POST", body: form });
  },
  removeAttachment: (tid: string, sid: string, id: string, fileId: string) =>
    request<void>(`${A(tid, sid, id)}/attachments/${encodeURIComponent(fileId)}`, { method: "DELETE" }),
  work: (tid: string, sid: string, id: string) => request<WorkRow[]>(`${A(tid, sid, id)}/work`),
  submission: (tid: string, sid: string, id: string, subId: string) =>
    request<Submission>(`${A(tid, sid, id)}/submissions/${encodeURIComponent(subId)}`),
  returnWork: (tid: string, sid: string, id: string, subId: string, input: { note: string; resubmit_until: string | null }) =>
    post<Submission>(`${A(tid, sid, id)}/submissions/${encodeURIComponent(subId)}/return`, input),
  grade: (tid: string, sid: string, id: string, subId: string, input: GradeInput) =>
    post<Submission>(`${A(tid, sid, id)}/submissions/${encodeURIComponent(subId)}/grade`, input),
  gradeHistory: (tid: string, sid: string, id: string, subId: string) =>
    request<GradeEvent[]>(`${A(tid, sid, id)}/submissions/${encodeURIComponent(subId)}/grade-history`),
  report: (tid: string, sid: string) => request<AssignmentReportRow[]>(`${s(tid, sid)}/assignment-report`),
  mine: (tid: string) => request<MyAssignmentRow[]>(`${t(tid)}/my-assignments`),
  myOne: (tid: string, id: string) => request<MyAssignment>(`${t(tid)}/my-assignments/${encodeURIComponent(id)}`),
  /** opId stays the same across retries of one send, so a resend is never stored twice. */
  submit: (tid: string, id: string, opId: string, body: string, files: File[]) => {
    const form = new FormData();
    form.append("client_op_id", opId);
    if (body.trim()) form.append("body", body);
    for (const f of files) form.append("files", f);
    return request<MyAssignment>(`${t(tid)}/my-assignments/${encodeURIComponent(id)}/submissions`, { method: "POST", body: form });
  },
  fileLink: (tid: string, fileId: string, kind: "attachment" | "submission") =>
    post<FileLink>(`${t(tid)}/assignment-files/${encodeURIComponent(fileId)}/link`, { kind }),
};

// --- Assessment: question banks and exams (phase 6b) ---------------------------------------

export type QuestionKind =
  | "single_choice"
  | "multi_choice"
  | "essay"
  | "fill_blank"
  | "true_false"
  | "matching"
  | "short_answer"
  | "image";
export type Difficulty = "easy" | "medium" | "hard";
export type Category = { id: string; name: string; question_count: number };
export type Bank = {
  id: string;
  school_id: string;
  title: string;
  description: string | null;
  subject_id: string | null;
  subject_name: string | null;
  archived: boolean;
  created_by_user_id: string | null;
  editable: boolean;
  question_count: number;
  categories: Category[];
  row_version: number;
};
/** Key and options per kind; see the API's exams.questions module. */
export type QuestionData = Record<string, unknown>;
export type Question = {
  id: string;
  bank_id: string;
  category_id: string | null;
  unit_id: string | null;
  kind: QuestionKind;
  prompt: string;
  data: QuestionData;
  points: string;
  difficulty: Difficulty;
  tags: string[];
  explanation: string | null;
  image: StoredFile | null;
  archived: boolean;
  created_by_user_id: string | null;
  editable: boolean;
  row_version: number;
};
export type QuestionInput = {
  kind: QuestionKind;
  prompt: string;
  data: QuestionData;
  points: number;
  difficulty: Difficulty;
  tags: string[];
  category_id: string | null;
  unit_id: string | null;
  explanation: string | null;
  image_id: string | null;
};
export type QuestionFilters = { category_id?: string; difficulty?: Difficulty; kind?: QuestionKind; tag?: string; q?: string };
export type ResultsPolicy = "after_submit" | "after_close" | "manual";
export type ExamStatus = "draft" | "published" | "closed";
export type Exam = {
  id: string;
  school_id: string;
  teacher_assignment_id: string;
  classroom_id: string;
  classroom_name: string;
  subject_name: string;
  teacher_user_id: string;
  teacher_name: string;
  title: string;
  instructions: string | null;
  status: ExamStatus;
  opens_at: string;
  closes_at: string;
  duration_minutes: number;
  max_attempts: number;
  attempt_policy: "best" | "last";
  shuffle_questions: boolean;
  shuffle_options: boolean;
  results_policy: ResultsPolicy;
  results_released: boolean;
  high_stakes: boolean;
  published_at: string | null;
  question_count: number;
  max_score: string;
  counts: { students: number; started: number; submitted: number; pending_review: number };
  row_version: number;
};
export type ExamInput = {
  teacher_assignment_id: string;
  title: string;
  instructions: string | null;
  opens_at: string;
  closes_at: string;
  duration_minutes: number;
  max_attempts: number;
  attempt_policy: "best" | "last";
  shuffle_questions: boolean;
  shuffle_options: boolean;
  results_policy: ResultsPolicy;
  high_stakes: boolean;
};
export type ExamQuestion = Omit<Question, "bank_id" | "category_id" | "archived" | "created_by_user_id" | "editable" | "row_version"> & {
  question_id: string | null;
  position: number;
};
export type AttemptStatus = "in_progress" | "submitted" | "graded";
export type AttemptRow = {
  id: string;
  student_user_id: string;
  student_name: string;
  number: number;
  status: AttemptStatus;
  started_at: string;
  deadline_at: string;
  submitted_at: string | null;
  auto_submitted: boolean;
  score: string | null;
  max_score: string;
  pending_review: number;
};
export type AnswerReview = {
  exam_question_id: string;
  position: number;
  kind: QuestionKind;
  prompt: string;
  points: string;
  response: Record<string, unknown> | null;
  auto_points: string | null;
  manual_points: string | null;
  final_points: string | null;
  feedback: string | null;
  graded_by_user_id: string | null;
  graded_at: string | null;
  key: Record<string, unknown>;
  data: QuestionData;
};
export type AttemptDetail = AttemptRow & { answers: AnswerReview[] };
export type ScoreEvent = { id: string; exam_question_id: string; changed_by_user_id: string; created_at: string; old_points: string | null; new_points: string; reason: string | null };
export type ExamAnalytics = {
  students: number;
  finished: number;
  pending_review: number;
  max_score: string;
  average: string | null;
  median: string | null;
  lowest: string | null;
  highest: string | null;
  distribution: { low: string; high: string; count: number }[];
  questions: {
    exam_question_id: string;
    position: number;
    kind: QuestionKind;
    prompt: string;
    points: string;
    answered: number;
    average_points: string | null;
    correct_rate: number | null;
    options: { id: string; text: string; count: number; correct: boolean }[] | null;
  }[];
};
export type MyExamRow = {
  id: string;
  title: string;
  classroom_name: string;
  subject_name: string;
  teacher_name: string;
  opens_at: string;
  closes_at: string;
  duration_minutes: number;
  max_attempts: number;
  attempts_used: number;
  state: "upcoming" | "open" | "closed";
  open_attempt_id: string | null;
  can_start: boolean;
  results_visible: boolean;
  score: string | null;
  max_score: string;
};
export type MyExam = MyExamRow & {
  instructions: string | null;
  question_count: number;
  high_stakes: boolean;
  attempts: { id: string; number: number; status: AttemptStatus; started_at: string; deadline_at: string; submitted_at: string | null; score: string | null }[];
};
export type PaperQuestion = {
  exam_question_id: string;
  number: number;
  kind: QuestionKind;
  prompt: string;
  points: string;
  image: StoredFile | null;
  data: Record<string, unknown>;
  response: Record<string, unknown> | null;
  revision: number;
  awarded: string | null;
  feedback: string | null;
  key: Record<string, unknown> | null;
  explanation: string | null;
};
export type Paper = {
  id: string;
  exam_id: string;
  exam_title: string;
  number: number;
  status: AttemptStatus;
  started_at: string;
  deadline_at: string;
  submitted_at: string | null;
  server_time: string;
  results_visible: boolean;
  score: string | null;
  max_score: string;
  questions: PaperQuestion[];
};
export type SaveAnswersResult = { saved: { exam_question_id: string; revision: number; accepted: boolean }[]; deadline_at: string; server_time: string };

const QB = (tid: string, sid: string, id?: string) =>
  `${s(tid, sid)}/question-banks${id ? `/${encodeURIComponent(id)}` : ""}`;
const EX = (tid: string, sid: string, id?: string) =>
  `${s(tid, sid)}/exams${id ? `/${encodeURIComponent(id)}` : ""}`;
const ME = (tid: string, id: string) => `${t(tid)}/my-exams/${encodeURIComponent(id)}`;

function query(params: Record<string, string | number | undefined>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== "") q.set(k, String(v));
  const text = q.toString();
  return text ? `?${text}` : "";
}

export const exams = {
  listBanks: (tid: string, sid: string) => request<Bank[]>(QB(tid, sid)),
  createBank: (tid: string, sid: string, input: { title: string; description?: string | null; subject_id?: string | null }) =>
    post<Bank>(QB(tid, sid), input),
  updateBank: (tid: string, sid: string, id: string, patch: { title?: string; archived?: boolean }) =>
    request<Bank>(QB(tid, sid, id), { method: "PATCH", body: JSON.stringify(patch) }),
  addCategory: (tid: string, sid: string, bankId: string, name: string) =>
    post<Category>(`${QB(tid, sid, bankId)}/categories`, { name }),
  deleteCategory: (tid: string, sid: string, bankId: string, id: string) =>
    request<void>(`${QB(tid, sid, bankId)}/categories/${encodeURIComponent(id)}`, { method: "DELETE" }),
  uploadImage: (tid: string, sid: string, bankId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<StoredFile>(`${QB(tid, sid, bankId)}/images`, { method: "POST", body: form });
  },
  questions: (tid: string, sid: string, bankId: string, filters: QuestionFilters = {}, offset = 0) =>
    request<{ items: Question[]; total: number; limit: number; offset: number }>(
      `${QB(tid, sid, bankId)}/questions${query({ ...filters, offset, limit: 50 })}`,
    ),
  createQuestion: (tid: string, sid: string, bankId: string, input: QuestionInput) =>
    post<Question>(`${QB(tid, sid, bankId)}/questions`, input),
  updateQuestion: (tid: string, sid: string, bankId: string, id: string, patch: Partial<QuestionInput> & { archived?: boolean; row_version?: number }) =>
    request<Question>(`${QB(tid, sid, bankId)}/questions/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(patch) }),
  deleteQuestion: (tid: string, sid: string, bankId: string, id: string) =>
    request<void>(`${QB(tid, sid, bankId)}/questions/${encodeURIComponent(id)}`, { method: "DELETE" }),
  list: (tid: string, sid: string) => request<Exam[]>(EX(tid, sid)),
  create: (tid: string, sid: string, input: ExamInput) => post<Exam>(EX(tid, sid), input),
  update: (tid: string, sid: string, id: string, patch: Partial<ExamInput> & { results_released?: boolean; row_version?: number }) =>
    request<Exam>(EX(tid, sid, id), { method: "PATCH", body: JSON.stringify(patch) }),
  remove: (tid: string, sid: string, id: string) => request<void>(EX(tid, sid, id), { method: "DELETE" }),
  publish: (tid: string, sid: string, id: string) => post<Exam>(`${EX(tid, sid, id)}/publish`),
  close: (tid: string, sid: string, id: string) => post<Exam>(`${EX(tid, sid, id)}/close`),
  examQuestions: (tid: string, sid: string, id: string) => request<ExamQuestion[]>(`${EX(tid, sid, id)}/questions`),
  addQuestions: (tid: string, sid: string, id: string, questionIds: string[]) =>
    post<ExamQuestion[]>(`${EX(tid, sid, id)}/questions`, { question_ids: questionIds }),
  addRandom: (tid: string, sid: string, id: string, input: { bank_id: string; count: number; difficulty?: Difficulty; category_id?: string; kind?: QuestionKind; tag?: string }) =>
    post<ExamQuestion[]>(`${EX(tid, sid, id)}/questions/random`, input),
  updateExamQuestion: (tid: string, sid: string, id: string, eqId: string, patch: { points?: number; position?: number }) =>
    request<ExamQuestion[]>(`${EX(tid, sid, id)}/questions/${encodeURIComponent(eqId)}`, { method: "PATCH", body: JSON.stringify(patch) }),
  removeExamQuestion: (tid: string, sid: string, id: string, eqId: string) =>
    request<void>(`${EX(tid, sid, id)}/questions/${encodeURIComponent(eqId)}`, { method: "DELETE" }),
  results: (tid: string, sid: string, id: string) => request<AttemptRow[]>(`${EX(tid, sid, id)}/results`),
  attempt: (tid: string, sid: string, id: string, attemptId: string) =>
    request<AttemptDetail>(`${EX(tid, sid, id)}/attempts/${encodeURIComponent(attemptId)}`),
  grade: (tid: string, sid: string, id: string, attemptId: string, input: { answers: { exam_question_id: string; points: number; feedback?: string | null }[]; reason?: string | null }) =>
    post<AttemptDetail>(`${EX(tid, sid, id)}/attempts/${encodeURIComponent(attemptId)}/grade`, input),
  scoreHistory: (tid: string, sid: string, id: string, attemptId: string) =>
    request<ScoreEvent[]>(`${EX(tid, sid, id)}/attempts/${encodeURIComponent(attemptId)}/score-history`),
  analytics: (tid: string, sid: string, id: string) => request<ExamAnalytics>(`${EX(tid, sid, id)}/analytics`),
  mine: (tid: string) => request<MyExamRow[]>(`${t(tid)}/my-exams`),
  myOne: (tid: string, id: string) => request<MyExam>(ME(tid, id)),
  /** A repeat returns the attempt already open. */
  start: (tid: string, id: string) => post<Paper>(`${ME(tid, id)}/attempts`),
  paper: (tid: string, id: string, attemptId: string) => request<Paper>(`${ME(tid, id)}/attempts/${encodeURIComponent(attemptId)}`),
  save: (tid: string, id: string, attemptId: string, answers: { exam_question_id: string; response: Record<string, unknown> | null; revision: number }[]) =>
    request<SaveAnswersResult>(`${ME(tid, id)}/attempts/${encodeURIComponent(attemptId)}/answers`, {
      method: "PUT",
      body: JSON.stringify({ answers }),
    }),
  finish: (tid: string, id: string, attemptId: string) => post<Paper>(`${ME(tid, id)}/attempts/${encodeURIComponent(attemptId)}/finish`),
  imageLink: (tid: string, imageId: string) => post<FileLink>(`${t(tid)}/question-images/${encodeURIComponent(imageId)}/link`),
};

function s(tenantId: string, schoolId: string): string {
  return `${t(tenantId)}/schools/${encodeURIComponent(schoolId)}`;
}

function t(tenantId: string): string {
  return `/tenants/${encodeURIComponent(tenantId)}`;
}
