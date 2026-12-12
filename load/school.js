// Load test for the School AI Platform API (k6, https://grafana.com/docs/k6/).
//
// It needs a tenant made by `school-api seed-load` (development or test only) and the
// fixture that command writes. Every account there shares the password in LOAD_PASSWORD.
//
//   SCENARIO=baseline|mix|stress  BASE_URL=http://127.0.0.1:8000  FIXTURE=/path/fixture.json
//
// baseline: the liveness probe at a fixed rate, the cost of the stack with no app work.
// mix:      signed-in students, teachers and guardians reading their pages with think time,
//           ramping up and holding; this is the "normal day" number.
// stress:   the same reads with no think time at a rising arrival rate, to find where
//           latency and errors start to climb.
//
// Thresholds make k6 exit non-zero when they fail; see docs/operations/PERFORMANCE.md for
// what was measured and why the limits are where they are.
import http from "k6/http";
import { check, sleep } from "k6";
import { Counter } from "k6/metrics";

const BASE = (__ENV.BASE_URL || "http://127.0.0.1:8000") + "/api/v1";
const FIXTURE = JSON.parse(open(__ENV.FIXTURE));
const PASSWORD = __ENV.LOAD_PASSWORD;
const SCENARIO = __ENV.SCENARIO || "mix";
const TID = FIXTURE.tenant_id;
const rateLimited = new Counter("rate_limited");

const scenarios = {
  baseline: {
    baseline: {
      executor: "constant-arrival-rate",
      rate: Number(__ENV.RATE || 200),
      timeUnit: "1s",
      duration: __ENV.DURATION || "60s",
      preAllocatedVUs: 50,
      maxVUs: 200,
      exec: "health",
    },
  },
  mix: {
    mix: {
      executor: "ramping-vus",
      startVUs: 0,
      stages: [
        { duration: "30s", target: Number(__ENV.VUS || 100) },
        { duration: __ENV.HOLD || "2m", target: Number(__ENV.VUS || 100) },
        { duration: "15s", target: 0 },
      ],
      exec: "user",
    },
  },
  stress: {
    stress: {
      executor: "ramping-arrival-rate",
      startRate: 10,
      timeUnit: "1s",
      preAllocatedVUs: 100,
      maxVUs: 600,
      stages: [
        { duration: "30s", target: 50 },
        { duration: "30s", target: 100 },
        { duration: "30s", target: 150 },
        { duration: "30s", target: 200 },
        { duration: "30s", target: 300 },
      ],
      exec: "burst",
    },
  },
};

export const options = {
  scenarios: scenarios[SCENARIO],
  setupTimeout: "300s",
  summaryTrendStats: ["avg", "med", "p(90)", "p(95)", "p(99)", "max"],
  thresholds:
    SCENARIO === "stress"
      ? {} // stress is for finding the knee, not for passing
      : {
          http_req_failed: ["rate<0.01"],
          http_req_duration: SCENARIO === "baseline" ? ["p(95)<100"] : ["p(95)<500"],
          checks: ["rate>0.99"],
        },
};

function login(email) {
  const r = http.post(`${BASE}/auth/login`, JSON.stringify({ email, password: PASSWORD }), {
    headers: { "Content-Type": "application/json" },
    tags: { name: "login" },
  });
  if (r.status !== 200) throw new Error(`login failed for ${email}: ${r.status}`);
  return r.json("access_token");
}

export function setup() {
  if (SCENARIO === "baseline") return {};
  if (!PASSWORD) throw new Error("LOAD_PASSWORD is not set");
  const people = [];
  for (const s of FIXTURE.schools) {
    for (const st of s.students.slice(0, Number(__ENV.PER_SCHOOL || 30)))
      people.push({ role: "student", school: s.school_id, token: login(st.email) });
    for (const t of s.teachers)
      people.push({
        role: "teacher",
        school: s.school_id,
        classrooms: t.classroom_ids,
        teachings: t.teaching_ids,
        token: login(t.email),
      });
    for (const g of s.guardians.slice(0, Number(__ENV.PER_SCHOOL || 30) / 2))
      people.push({ role: "guardian", school: s.school_id, child: g.student_user_id, token: login(g.email) });
  }
  return { people };
}

function pick(list) {
  return list[Math.floor(Math.random() * list.length)];
}

function get(token, path, name) {
  const r = http.get(`${BASE}${path}`, {
    headers: { Authorization: `Bearer ${token}` },
    tags: { name },
  });
  if (r.status === 429) rateLimited.add(1);
  check(r, { [`${name} 200`]: (x) => x.status === 200 });
  return r;
}

const DAYS = ["2026-10-04", "2026-10-18", "2026-11-08", "2026-11-22", "2026-12-06"];

function pages(p) {
  const t = `/tenants/${TID}`;
  if (p.role === "student") {
    get(p.token, "/auth/me", "me");
    get(p.token, `${t}/notifications?limit=20`, "notifications");
    get(p.token, `${t}/notifications/unread-count`, "unread_count");
    get(p.token, `${t}/my-attendance?days=60`, "my_attendance");
    get(p.token, `${t}/my-assignments`, "my_assignments");
    get(p.token, `${t}/my-timetable`, "my_timetable");
  } else if (p.role === "teacher") {
    const i = Math.floor(Math.random() * p.classrooms.length);
    const s = `${t}/schools/${p.school}`;
    get(p.token, "/auth/me", "me");
    get(p.token, `${s}/classrooms/${p.classrooms[i]}/enrollments`, "roster");
    get(p.token, `${s}/attendance?teacher_assignment_id=${p.teachings[i]}&on_date=${pick(DAYS)}`, "register");
    get(p.token, `${s}/attendance/summary?classroom_id=${p.classrooms[i]}&start=2026-09-23&end=2026-12-10`, "attendance_summary");
    get(p.token, `${s}/assignments?classroom_id=${p.classrooms[i]}`, "class_assignments");
  } else {
    get(p.token, "/auth/me", "me");
    get(p.token, `${t}/my-children/${p.child}/attendance?days=60`, "child_attendance");
    get(p.token, `${t}/my-children/${p.child}/assignments`, "child_assignments");
    get(p.token, `${t}/notifications?limit=20`, "notifications");
  }
}

export function health() {
  const r = http.get(`${BASE}/platform/health/live`, { tags: { name: "live" } });
  check(r, { "live 200": (x) => x.status === 200 });
}

export function user(data) {
  pages(data.people[(__VU - 1) % data.people.length]);
  sleep(1 + Math.random() * 2); // a person reads a page before the next one
}

export function burst(data) {
  pages(pick(data.people));
}
