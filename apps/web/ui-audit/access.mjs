// Server-side access checks for every role on the seed-dev demo tenant (development stacks only).
//   node ui-audit/access.mjs <output json>
// Environment: AUDIT_BASE_URL, AUDIT_ADMIN_PASSWORD, AUDIT_DEMO_PASSWORD. Nothing secret is written.
// A refused write is sent with a valid body, so the answer is about the role, not the input.
import { writeFile } from "node:fs/promises";

const base = `${process.env.AUDIT_BASE_URL ?? "http://localhost:8080"}/api/v1`;
if (!/^http:\/\/(localhost|127\.0\.0\.1)(:|\/)/.test(base)) throw new Error("local stacks only");
const demo = process.env.AUDIT_DEMO_PASSWORD;

async function call(token, method, path, body, headers = {}) {
  const res = await fetch(base + path, {
    method,
    headers: {
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(body ? { "Content-Type": "application/json" } : {}),
      ...headers,
    },
    body: body ? JSON.stringify(body) : undefined,
    redirect: "manual",
  });
  const text = await res.text();
  let json = null;
  try { json = JSON.parse(text); } catch { /* not JSON */ }
  return { status: res.status, json, text, headers: res.headers };
}

async function login(email, password) {
  const r = await call(null, "POST", "/auth/login", { email, password });
  if (r.status !== 200 || !r.json?.access_token) throw new Error(`login ${email}: ${r.status}`);
  return r.json.access_token;
}

const tokens = { anonymous: null, super_admin: await login("admin@example.com", process.env.AUDIT_ADMIN_PASSWORD) };
for (const [role, who] of Object.entries({
  owner: "owner", school_admin: "admin", teacher: "teacher1", student: "student1", parent: "parent1", auditor: "auditor",
})) tokens[role] = await login(`${who}@demo.example.com`, demo);

const me = await call(tokens.owner, "GET", "/auth/me");
const T = `/tenants/${me.json.memberships[0].tenant_id}`;
const schools = (await call(tokens.owner, "GET", `${T}/schools`)).json;
const S = `${T}/schools/${schools.find((s) => s.code === "alborz").id}`;
const S2 = `${T}/schools/${schools.find((s) => s.code === "sahand").id}`;
const members = (await call(tokens.owner, "GET", `${T}/members?limit=100`)).json.items;
const person = (key) => members.find((m) => m.email === `${key}@demo.example.com`);
const student2 = person("student2").user_id;
const student3 = person("student3").user_id;
const assignments = (await call(tokens.teacher, "GET", `${S}/assignments`)).json;
// The first assignment somebody has answered; a new one may have no submission yet.
let assignment, submission;
for (const a of assignments.items ?? assignments) {
  const work = (await call(tokens.teacher, "GET", `${S}/assignments/${a.id}/work`)).json;
  const found = JSON.stringify(work ?? {}).match(/"submission_id":"([0-9a-f-]{36})"/)?.[1]
    ?? (Array.isArray(work) ? work : work?.items ?? []).find((w) => w.submission)?.submission?.id;
  if (found) {
    [assignment, submission] = [a, found];
    break;
  }
}
const tenants = (await call(tokens.super_admin, "GET", "/platform/tenants?limit=100")).json.items;
const foreign = tenants.find((t) => t.slug.startsWith("audit-"));

const results = [];
const all = Object.keys(tokens);
/** `allowed` roles must get 2xx; every other role must be refused (401 signed out, else 403 or 404). */
async function check(name, method, path, allowed, body) {
  for (const role of all) {
    const allow = allowed.includes(role);
    if (allow && method !== "GET") continue; // the audit never performs an allowed write here
    const { status } = await call(tokens[role], method, path, body);
    const ok = allow ? status >= 200 && status < 300 : role === "anonymous" ? status === 401 : status === 403 || status === 404;
    results.push({ check: name, role, method, path: path.replace(/[0-9a-f-]{36}/g, "{id}"), expected: allow ? "2xx" : "refused", status, result: ok ? "PASS" : "FAIL" });
  }
}
const member = ["owner", "school_admin", "teacher", "student", "parent", "auditor"];
await check("tenant overview", "GET", T, member);
await check("members list", "GET", `${T}/members`, ["owner", "school_admin", "auditor"]);
await check("tenant billing", "GET", `${T}/billing`, ["owner", "auditor"]);
await check("AI policy", "GET", `${T}/ai/policy`, ["owner"]);
await check("AI usage", "GET", `${T}/ai/usage`, ["owner"]);
await check("data erasures", "GET", `${T}/privacy/erasures`, ["owner"]);
await check("support grants", "GET", `${T}/support-grants`, ["owner"]);
await check("consent history", "GET", `${T}/consents`, ["owner", "school_admin", "auditor"]);
await check("reports", "GET", `${T}/reports/overview`, ["owner", "school_admin", "auditor"]);
await check("safety reports queue", "GET", `${S}/safety-reports`, ["owner", "school_admin"]);
await check("question banks", "GET", `${S}/question-banks`, ["owner", "school_admin", "teacher"]);
await check("platform tenants", "GET", "/platform/tenants", ["super_admin"]);
await check("platform billing settings", "GET", "/platform/billing/settings", ["super_admin"]);
await check("platform leads", "GET", "/platform/billing/leads", ["super_admin"]);

await check("change platform settings", "PUT", "/platform/billing/settings", ["super_admin"], { values: { default_plan_code: null } });
await check("create a tenant", "POST", "/platform/tenants", ["super_admin"], {
  organization_name: "سازمان نامجاز", tenant_name: "نامجاز", tenant_slug: "denied-tenant", owner_email: "denied@example.com",
  owner_display_name: "نامجاز", owner_initial_password: "denied-password-123",
});
await check("suspend a tenant", "POST", `/platform/tenants/${me.json.memberships[0].tenant_id}/status`, ["super_admin"], { status: "suspended", reason: "audit" });
await check("create a school", "POST", `${T}/schools`, ["owner"], { name: "مدرسه نامجاز", code: "denied-school" });
await check("add a member", "POST", `${T}/members`, ["owner", "school_admin"], {
  email: "denied@example.com", display_name: "نامجاز", role: "student", school_id: schools[0].id, initial_password: "denied-password-123",
});
await check("erase a person's data", "POST", `${T}/privacy/erasures`, ["owner"], { user_id: student2, reason: "audit", confirm_email: "student2@demo.example.com" });
await check("change AI policy", "PATCH", `${T}/ai/policy`, ["owner"], { enabled: true });
await check("change branding", "PATCH", `${T}/branding`, ["owner"], { display_name: "نامجاز" });
await check("add a subject", "POST", `${S}/subjects`, ["owner", "school_admin"], { name: "نامجاز", code: "denied" });
if (submission) {
  await check("grade a submission", "POST", `${S}/assignments/${assignment.id}/submissions/${submission}/grade`,
    ["owner", "school_admin", "teacher"], { score: "20", feedback: "x", reason: "audit" });
}

// Relationship and tenant boundaries.
async function refuse(name, role, method, path, body) {
  const { status } = await call(tokens[role], method, path, body);
  results.push({ check: name, role, method, path: path.replace(/[0-9a-f-]{36}/g, "{id}"), expected: "refused", status, result: [403, 404].includes(status) ? "PASS" : "FAIL" });
}
for (const part of ["overview", "grades", "attendance", "assignments", "exams", "report-card", "learning", "timetable"]) {
  await refuse(`guardian reads another child (${part})`, "parent", "GET", `${T}/my-children/${student3}/${part}`);
}
await refuse("student reads another student's profile", "student", "GET", `${T}/people/${student2}/profile`);
await refuse("teacher reads a school where they do not teach", "teacher", "GET", `${S2}/assignments`);
await refuse("school admin reads another school", "school_admin", "GET", `${S2}/classrooms`);
await refuse("school admin adds a member to another school", "school_admin", "POST", `${T}/members`, {
  email: "denied@example.com", display_name: "نامجاز", role: "student", school_id: S2.split("/").pop(), initial_password: "denied-password-123",
});
await refuse("school admin grants owner", "school_admin", "POST", `${T}/members`, {
  email: "denied@example.com", display_name: "نامجاز", role: "organization_owner", initial_password: "denied-password-123",
});
if (foreign) {
  for (const role of member) {
    for (const p of ["", "/members", "/schools", "/reports/overview", "/billing"]) {
      await refuse("another organization's data", role, "GET", `/tenants/${foreign.id}${p}`);
    }
  }
  await refuse("platform admin reads tenant members without a support grant", "super_admin", "GET", `/tenants/${foreign.id}/members`);
}

// Browser-level protections.
const note = (check, ok, status, detail) => results.push({ check, role: "-", method: "-", path: "-", expected: detail, status, result: ok ? "PASS" : "FAIL" });
const raw = await fetch(`${base}/auth/login`, {
  method: "POST", headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ email: "student2@demo.example.com", password: demo }),
});
const cookie = raw.headers.getSetCookie().join("; ");
note("refresh cookie is HttpOnly and SameSite", /HttpOnly/i.test(cookie) && /SameSite=(Lax|Strict)/i.test(cookie), raw.status, "HttpOnly; SameSite");
const pair = raw.headers.getSetCookie()[0]?.split(";")[0] ?? "";
const csrf = await call(null, "POST", "/auth/refresh", null, { Cookie: pair });
note("refresh without the CSRF header is refused", csrf.status === 403, csrf.status, "403");
const cors = await call(null, "GET", "/platform/health/live", null, { Origin: "https://evil.example" });
note("no CORS grant to other origins", !cors.headers.get("access-control-allow-origin"), cors.status, "no Access-Control-Allow-Origin");
const known = await call(null, "POST", "/auth/password-reset", { email: "student2@demo.example.com" });
const unknown = await call(null, "POST", "/auth/password-reset", { email: "nobody-at-all@example.com" });
note("password reset does not reveal accounts", known.status === unknown.status && known.text === unknown.text, known.status, "same answer");
const bad = await call(tokens.owner, "GET", "/tenants/not-a-uuid");
note("errors carry no internals", !/Traceback|sqlalchemy|psycopg|File "/.test(bad.text), bad.status, "no stack trace");
for (const p of ["/metrics", "/api/v1/openapi.json", "/.env", "/api/v1/files/not-a-token"]) {
  const r = await fetch(base.replace("/api/v1", "") + p, { redirect: "manual" });
  const t = await r.text();
  note(`public path ${p}`, !/SCHOOL_|process_cpu|"openapi"/.test(t) || p.endsWith("openapi.json"), r.status, "nothing sensitive");
}

await writeFile(process.argv[2] ?? "access.json", JSON.stringify(results, null, 1));
const failed = results.filter((r) => r.result === "FAIL");
console.log(`${results.length} checks, ${failed.length} failed; submission found: ${Boolean(submission)}; second organization: ${Boolean(foreign)}`);
for (const f of failed) console.log(`FAIL ${f.check} | ${f.role} | ${f.method} ${f.path} -> ${f.status} (expected ${f.expected})`);
