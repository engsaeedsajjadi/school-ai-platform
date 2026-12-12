/**
 * The mobile app's API path against the real stack: the API on PostgreSQL with RLS, run as in
 * CI's E2E job. Nothing here stands in for the server; the only thing the test controls is the
 * network, which it can cut the way a phone loses signal (fetch rejects with a TypeError).
 *
 * Needs SCHOOL_TEST_API_URL plus E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD. Without them the tests
 * are skipped, unless REQUIRE_LIVE=1 (set in CI), which turns a missing setting into a failure.
 */

import { describe, expect, it } from "vitest";

import { ApiError, ExamAttempt, memoryKeyValue, memoryStore, must, NetworkError, Session } from "../src";

const BASE = process.env.SCHOOL_TEST_API_URL ?? "";
const ADMIN = process.env.E2E_ADMIN_EMAIL ?? "";
const ADMIN_PW = process.env.E2E_ADMIN_PASSWORD ?? "";
const configured = Boolean(BASE && ADMIN && ADMIN_PW);
if (process.env.REQUIRE_LIVE === "1" && !configured) throw new Error("REQUIRE_LIVE=1 but the live API settings are missing");

const PASSWORD = "mobile-live-password-123";

/** A phone's network: real fetch, unless the signal is gone. */
function network() {
  const net = { down: false, calls: 0 };
  const f: typeof fetch = (input, init) => {
    net.calls += 1;
    return net.down ? Promise.reject(new TypeError("Network request failed")) : fetch(input, init);
  };
  return { net, fetch: f };
}

function day(offset: number): string {
  return new Date(Date.now() + offset * 86_400_000).toISOString().slice(0, 10);
}

describe.skipIf(!configured)("native app against the live API", () => {
  it("signs in natively, rotates the refresh token and treats a replay as theft", async () => {
    const store = memoryStore();
    let signedOut = "";
    const s = new Session({ baseUrl: BASE, store, onSignedOut: (r) => (signedOut = r), userAgent: "SchoolApp-test/1.0" });
    const r = await s.login(ADMIN, ADMIN_PW);
    expect(r.kind).toBe("signed_in");
    const first = await store.get();
    expect(first).toMatch(/^[0-9a-f-]{36}\./);
    const me = await must(s.api.GET("/api/v1/auth/me"));
    expect(me.email).toBe(ADMIN);

    // Concurrent refreshes share one rotation (a second use would end the session).
    const [a, b, c] = await Promise.all([s.refresh(), s.refresh(), s.refresh()]);
    expect([a, b, c]).toEqual([true, true, true]);
    const second = await store.get();
    expect(second).not.toBe(first);
    expect((await must(s.api.GET("/api/v1/auth/me"))).email).toBe(ADMIN);

    // The old token, replayed after the race window by someone who copied it: the session ends.
    await new Promise((res) => setTimeout(res, 11_000));
    const stolen = await fetch(`${BASE}/api/v1/auth/native/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: first }),
    });
    expect(stolen.status).toBe(401);
    expect(await s.refresh()).toBe(false);
    expect(signedOut).toBe("refused");
    expect(await store.get()).toBeNull();
  }, 60_000);

  it("refuses a wrong password with the server's error and keeps nothing", async () => {
    const store = memoryStore();
    const s = new Session({ baseUrl: BASE, store });
    await expect(s.login(ADMIN, "not-the-password")).rejects.toMatchObject({ status: 401 });
    expect(await store.get()).toBeNull();
    const off = network();
    off.net.down = true;
    await expect(new Session({ baseUrl: BASE, store, fetch: off.fetch }).login(ADMIN, ADMIN_PW)).rejects.toBeInstanceOf(NetworkError);
  });

  it("takes an exam through a dropped network and an app restart without losing an answer", async () => {
    const slug = `mob-${Date.now()}`;
    const owner = `${slug}-owner@school.example.com`;
    const teacher = `${slug}-teacher@school.example.com`;
    const student = `${slug}-student@school.example.com`;

    // Platform admin creates the school's tenant; the owner builds a class (all through the API).
    const admin = new Session({ baseUrl: BASE, store: memoryStore() });
    await admin.login(ADMIN, ADMIN_PW);
    const boot = await must(
      admin.api.POST("/api/v1/platform/tenants", {
        body: {
          organization_name: "سازمان موبایل",
          tenant_name: `مدرسه ${slug}`,
          tenant_slug: slug,
          owner_email: owner,
          owner_display_name: "مالک",
          owner_initial_password: PASSWORD,
        },
      }),
    );
    const tid = boot.tenant.id;
    const o = new Session({ baseUrl: BASE, store: memoryStore() });
    await o.login(owner, PASSWORD);
    const school = await must(o.api.POST("/api/v1/tenants/{tenant_id}/schools", { params: { path: { tenant_id: tid } }, body: { name: "دبیرستان", code: "main" } }));
    const sp = { tenant_id: tid, school_id: school.id };
    const year = await must(
      o.api.POST("/api/v1/tenants/{tenant_id}/schools/{school_id}/academic-years", { params: { path: sp }, body: { name: "سال", starts_on: day(-30), ends_on: day(200) } }),
    );
    await must(o.api.POST("/api/v1/tenants/{tenant_id}/schools/{school_id}/academic-years/{year_id}/activate", { params: { path: { ...sp, year_id: year.id } } }));
    const grade = await must(o.api.POST("/api/v1/tenants/{tenant_id}/schools/{school_id}/grade-levels", { params: { path: sp }, body: { name: "دهم", level: 10 } }));
    const subject = await must(o.api.POST("/api/v1/tenants/{tenant_id}/schools/{school_id}/subjects", { params: { path: sp }, body: { name: "علوم", code: "sci" } }));
    const room = await must(
      o.api.POST("/api/v1/tenants/{tenant_id}/schools/{school_id}/classrooms", {
        params: { path: sp },
        body: { academic_year_id: year.id, grade_level_id: grade.id, name: "دهم ۱" },
      }),
    );
    const member = (email: string, role: "teacher" | "student") =>
      must(
        o.api.POST("/api/v1/tenants/{tenant_id}/members", {
          params: { path: { tenant_id: tid } },
          body: { email, display_name: role, role, school_id: school.id, initial_password: PASSWORD },
        }),
      );
    const t = await member(teacher, "teacher");
    const st = await member(student, "student");
    const ta = await must(
      o.api.POST("/api/v1/tenants/{tenant_id}/schools/{school_id}/teacher-assignments", {
        params: { path: sp },
        body: { classroom_id: room.id, subject_id: subject.id, teacher_user_id: t.member.user_id },
      }),
    );
    await must(
      o.api.POST("/api/v1/tenants/{tenant_id}/schools/{school_id}/classrooms/{classroom_id}/enrollments", {
        params: { path: { ...sp, classroom_id: room.id } },
        body: { student_user_id: st.member.user_id },
      }),
    );

    // The teacher publishes a two-question exam.
    const tch = new Session({ baseUrl: BASE, store: memoryStore() });
    await tch.login(teacher, PASSWORD);
    const bank = await must(tch.api.POST("/api/v1/tenants/{tenant_id}/schools/{school_id}/question-banks", { params: { path: sp }, body: { title: "علوم" } }));
    const q = (body: Record<string, unknown>) =>
      must(
        tch.api.POST("/api/v1/tenants/{tenant_id}/schools/{school_id}/question-banks/{bank_id}/questions", {
          params: { path: { ...sp, bank_id: bank.id } },
          body: body as never,
        }),
      );
    const q1 = await q({ kind: "true_false", prompt: "آب در صد درجه می‌جوشد.", data: { correct: true }, points: 1 });
    const q2 = await q({ kind: "short_answer", prompt: "نماد آهن؟", data: { accepted: ["Fe"] }, points: 2 });
    const now = Date.now();
    const exam = await must(
      tch.api.POST("/api/v1/tenants/{tenant_id}/schools/{school_id}/exams", {
        params: { path: sp },
        body: {
          teacher_assignment_id: ta.id,
          title: "آزمون موبایل",
          opens_at: new Date(now - 60_000).toISOString(),
          closes_at: new Date(now + 3_600_000).toISOString(),
          duration_minutes: 20,
        },
      }),
    );
    await must(
      tch.api.POST("/api/v1/tenants/{tenant_id}/schools/{school_id}/exams/{exam_id}/questions", {
        params: { path: { ...sp, exam_id: exam.id } },
        body: { question_ids: [q1.id, q2.id] },
      }),
    );
    await must(tch.api.POST("/api/v1/tenants/{tenant_id}/schools/{school_id}/exams/{exam_id}/publish", { params: { path: { ...sp, exam_id: exam.id } } }));

    // The student's phone: a keystore for the session, storage for answers, a network that drops.
    const keystore = memoryStore();
    const disk = memoryKeyValue();
    const phone = network();
    let mono = 0;
    let wall = Date.now();
    const clocks = { monotonic: () => mono, wallClock: () => wall, backoffMs: () => 50 };
    const s1 = new Session({ baseUrl: BASE, store: keystore, fetch: phone.fetch });
    await s1.login(student, PASSWORD);
    const started = await must(
      s1.api.POST("/api/v1/tenants/{tenant_id}/my-exams/{exam_id}/attempts", { params: { path: { tenant_id: tid, exam_id: exam.id } } }),
    );
    const states: string[] = [];
    const a1 = await ExamAttempt.open({ session: s1, tenantId: tid, store: disk, ...clocks, onChange: (x) => states.push(x) }, exam.id, started.id);
    const [p1, p2] = a1.paper.questions;
    expect(a1.remainingMs()).toBeGreaterThan(19 * 60_000);
    expect(a1.remainingMs()).toBeLessThanOrEqual(20 * 60_000);

    // The phone's clock is moved an hour ahead: the time left does not change.
    wall += 3_600_000;
    expect(a1.remainingMs()).toBeGreaterThan(19 * 60_000);
    mono += 60_000; // one real minute passes
    const left = a1.remainingMs();
    expect(left).toBeLessThanOrEqual(19 * 60_000);

    // Signal lost: answers are kept on the device and the save says offline.
    phone.net.down = true;
    await a1.answer(p1!.exam_question_id, { value: true }, 0);
    await a1.answer(p2!.exam_question_id, { text: "Cu" }, 0);
    await a1.answer(p2!.exam_question_id, { text: "Fe" }, 0); // revision 2 replaces revision 1
    expect(await a1.flush()).toBe(false);
    expect(a1.state).toBe("offline");
    expect(a1.waiting).toBe(2);
    a1.close(); // the app is killed

    // Restarted, still offline: the session waits in the keystore, the paper and answers on disk.
    const s2 = new Session({ baseUrl: BASE, store: keystore, fetch: phone.fetch });
    await expect(s2.resume()).rejects.toBeInstanceOf(NetworkError);
    expect(await keystore.get()).not.toBeNull(); // a network failure never signs the student out
    const a2 = await ExamAttempt.open({ session: s2, tenantId: tid, store: disk, ...clocks }, exam.id, started.id);
    expect(a2.response(p2!.exam_question_id)).toEqual({ text: "Fe" });
    expect(a2.waiting).toBe(2);

    // Signal back: the session resumes and the waiting answers reach the server.
    phone.net.down = false;
    expect(await s2.resume()).toBe(true);
    a2.online();
    expect(await a2.flush()).toBe(true);
    const onServer = await must(
      s2.api.GET("/api/v1/tenants/{tenant_id}/my-exams/{exam_id}/attempts/{attempt_id}", {
        params: { path: { tenant_id: tid, exam_id: exam.id, attempt_id: started.id } },
      }),
    );
    const byId = Object.fromEntries(onServer.questions.map((x) => [x.exam_question_id, x]));
    expect(byId[p1!.exam_question_id]!.response).toEqual({ value: true });
    expect(byId[p2!.exam_question_id]!.response).toEqual({ text: "Fe" });
    expect(byId[p2!.exam_question_id]!.revision).toBe(2);

    // A save that arrives late with an older revision (a retry from a slow network) loses.
    const late = await must(
      s2.api.PUT("/api/v1/tenants/{tenant_id}/my-exams/{exam_id}/attempts/{attempt_id}/answers", {
        params: { path: { tenant_id: tid, exam_id: exam.id, attempt_id: started.id } },
        body: { answers: [{ exam_question_id: p2!.exam_question_id, response: { text: "Cu" }, revision: 1 }] },
      }),
    );
    expect(late.saved[0]!.accepted).toBe(false);

    // Hand in: the attempt closes, the local copy is removed, later answers are refused.
    const done = await a2.finish();
    expect(done.status).not.toBe("in_progress");
    expect(disk.data.size).toBe(0);
    await expect(a2.answer(p1!.exam_question_id, { value: false })).rejects.toBeInstanceOf(ApiError);

    // Another student cannot open this attempt (tenant and owner checks on the server).
    await expect(
      must(
        o.api.GET("/api/v1/tenants/{tenant_id}/my-exams/{exam_id}/attempts/{attempt_id}", {
          params: { path: { tenant_id: tid, exam_id: exam.id, attempt_id: started.id } },
        }),
      ),
    ).rejects.toMatchObject({ status: 404 });

    // Native push is offered only when the server has FCM; this stack has none.
    const cfg = await must(s2.api.GET("/api/v1/tenants/{tenant_id}/push/config", { params: { path: { tenant_id: tid } } }));
    expect(cfg.native_enabled).toBe(false);
    await s2.logout();
    expect(await keystore.get()).toBeNull();
    expect(states).toContain("offline");
  }, 120_000);
});
