/** The role overview: real figures per role, links only to visible sections, no invented scores. */
import axe from "axe-core";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import type { MyAssignmentRow, MyExamRow } from "@/lib/api";
import type { MyLiveSession } from "@/lib/live";

const calls = vi.hoisted(() => ({ list: [] as string[] }));
const fake = vi.hoisted(() => ({
  assignments: [] as unknown[],
  exams: [] as unknown[],
  live: [] as unknown[],
  marks: [] as unknown[],
}));

vi.mock("@/lib/api", async (orig) => {
  const real = await orig<typeof import("@/lib/api")>();
  const rec = <T,>(name: string, value: T) => () => {
    calls.list.push(name);
    return Promise.resolve(value);
  };
  return {
    ...real,
    api: {
      ...real.api,
      reportOverview: rec("reportOverview", {
        generated_at: "2026-12-14T08:00:00Z",
        tenant_wide: true,
        totals: { students: 120, teachers: 9, classrooms: 6, enrollments: 118, unenrolled_students: 2, classrooms_without_teacher: 0, guardians_verified: 80, guardians_pending: 3 },
        regions: [],
        schools: [],
      }),
      myChildren: rec("myChildren", [{ student_user_id: "c1", display_name: "دانش‌آموز آزمایشی", relationship: "mother", school_ids: ["s1"] }]),
    },
    academics: { ...real.academics, myClasses: rec("myClasses", []) },
    planning: { ...real.planning, myTimetable: rec("myTimetable", []) },
    assessment: { ...real.assessment, mine: () => (calls.list.push("assignments"), Promise.resolve(fake.assignments)) },
    exams: { ...real.exams, mine: () => (calls.list.push("exams"), Promise.resolve(fake.exams)) },
  };
});
vi.mock("@/lib/live", async (orig) => {
  const real = await orig<typeof import("@/lib/live")>();
  return { ...real, live: { ...real.live, mine: () => (calls.list.push("live"), Promise.resolve(fake.live)) } };
});
vi.mock("@/lib/notify", async (orig) => {
  const real = await orig<typeof import("@/lib/notify")>();
  return {
    ...real,
    attendance: { ...real.attendance, mine: () => (calls.list.push("attendance"), Promise.resolve(fake.marks)) },
    portal: {
      ...real.portal,
      overview: () => {
        calls.list.push("childOverview");
        return Promise.resolve({ student_user_id: "c1", display_name: "دانش‌آموز آزمایشی", relationship: "mother", school_ids: [], classroom_names: [], average_percent: null, assignments_open: 2, assignments_missing: 1, exams_upcoming: 0, absences_30d: 0, lates_30d: 0, next_live_at: null, alerts: 0 });
      },
    },
  };
});

import { nextLive, RoleOverview, schoolWeekday, studentCounts } from "@/components/tenant/RoleOverview";

afterEach(() => {
  cleanup();
  calls.list = [];
  fake.assignments = [];
  fake.exams = [];
  fake.live = [];
  fake.marks = [];
});

const can = (perms: string[]) => (p: string) => perms.includes(p);

const row = (over: Partial<MyAssignmentRow>): MyAssignmentRow => ({
  id: "a",
  title: "t",
  classroom_name: "c",
  subject_name: "s",
  teacher_name: "x",
  kind: "homework" as MyAssignmentRow["kind"],
  status: "published",
  due_at: "2026-12-20T10:00:00Z",
  accept_late: false,
  late_until: null,
  max_score: "20",
  work_status: "not_submitted",
  late: false,
  score: null,
  can_submit: true,
  ...over,
});
const exam = (state: MyExamRow["state"], can_start = state === "open"): MyExamRow =>
  ({ id: state, title: "e", classroom_name: "c", subject_name: "s", teacher_name: "x", opens_at: "", closes_at: "", duration_minutes: 30, max_attempts: 1, attempts_used: 0, state, open_attempt_id: null, can_start, results_visible: false, score: null, max_score: "20" }) as MyExamRow;
const session = (over: Partial<MyLiveSession>): MyLiveSession =>
  ({ id: "l", school_id: "s", title: "t", classroom_name: "c", subject_name: "s", teacher_name: "x", status: "scheduled", scheduled_start_at: "2026-12-14T10:00:00Z", scheduled_end_at: "2026-12-14T11:00:00Z", started_at: null, role: "student", can_join: false, ...over }) as MyLiveSession;

describe("figures", () => {
  it("counts only work that waits on the student", () => {
    const c = studentCounts(
      [row({}), row({ late: true, can_submit: false }), row({ work_status: "graded", score: "18" }), row({ status: "draft" })],
      [exam("open"), exam("upcoming"), exam("upcoming"), exam("closed")],
    );
    expect(c).toEqual({ due: 1, late: 1, examsOpen: 1, examsUpcoming: 2 });
  });

  it("puts a class in progress before a scheduled one and skips ended ones", () => {
    const now = Date.parse("2026-12-14T10:30:00Z");
    const rows = [
      session({ id: "later", scheduled_start_at: "2026-12-15T08:00:00Z", scheduled_end_at: "2026-12-15T09:00:00Z" }),
      session({ id: "over", scheduled_start_at: "2026-12-14T07:00:00Z", scheduled_end_at: "2026-12-14T08:00:00Z" }),
      session({ id: "now", status: "live" }),
    ];
    expect(nextLive(rows, now)?.id).toBe("now");
    expect(nextLive(rows.filter((r) => r.id !== "now"), now)?.id).toBe("later");
  });

  it("counts the school week from Saturday", () => {
    expect(schoolWeekday("2026-12-12")).toBe(0); // a Saturday
    expect(schoolWeekday("2026-12-18")).toBe(6); // a Friday
  });
});

describe("overview per role", () => {
  it("shows managers the school figures and links a gap only to a section they see", async () => {
    const { container } = render(<RoleOverview tenantId="t1" roles={["school_admin"]} can={can(["reports.read"])} visible={new Set(["academics"])} />);
    await screen.findByText("۱۲۰");
    expect(screen.getByRole("link", { name: /دانش‌آموز بدون کلاس/ }).getAttribute("href")).toBe("#ws-academics");
    // Members is not shown to this person, so the head count is not a link.
    expect(screen.queryByRole("link", { name: /^دانش‌آموزان/ })).toBeNull();
    expect(calls.list).toEqual(["reportOverview"]);
    expect((await axe.run(container)).violations).toEqual([]);
  });

  it("tells an auditor the access is read-only and loads only what reports.read allows", async () => {
    render(<RoleOverview tenantId="t1" roles={["auditor"]} can={can(["reports.read", "tenant.read"])} visible={new Set()} />);
    expect(screen.getByText(/فقط|مشاهده و بررسی/)).toBeTruthy();
    await screen.findByText("۱۲۰");
    expect(calls.list).toEqual(["reportOverview"]);
  });

  it("shows a student their own work with no score, rank or points", async () => {
    fake.assignments = [row({}), row({ work_status: "graded", score: "19" })];
    fake.exams = [exam("open")];
    fake.marks = [{ on_date: "2026-12-10", subject_name: "ریاضی", status: "absent", late_minutes: null }];
    const { container } = render(<RoleOverview tenantId="t1" roles={["student"]} can={can(["tenant.read"])} visible={new Set(["my-assignments", "my-exams"])} />);
    await waitFor(() => expect(screen.getByRole("link", { name: /تکلیف برای تحویل/ }).textContent).toContain("۱"));
    expect(container.textContent).not.toMatch(/رتبه|امتیاز|۱۹/);
    expect(calls.list).not.toContain("reportOverview");
    expect(calls.list).not.toContain("myChildren");
  });

  it("shows a guardian only the children the API returns for them", async () => {
    render(<RoleOverview tenantId="t1" roles={["parent_guardian"]} can={can(["guardian.children.read"])} visible={new Set(["children"])} />);
    expect(await screen.findByText("دانش‌آموز آزمایشی")).toBeTruthy();
    await screen.findByText(/تحویل‌نشده: ۱/);
    expect(calls.list).not.toContain("reportOverview");
  });

  it("shows a teacher their day and says so honestly when no period is set", async () => {
    render(<RoleOverview tenantId="t1" roles={["teacher"]} can={can(["live.host"])} visible={new Set(["my-classes"])} />);
    expect(await screen.findByText("امروز زنگی در برنامه هفتگی شما نیست")).toBeTruthy();
    expect(calls.list).toEqual(expect.arrayContaining(["myTimetable", "myClasses", "live"]));
    expect(calls.list).not.toContain("assignments");
  });

  it("renders nothing for a role with no figures", () => {
    const { container } = render(<RoleOverview tenantId="t1" roles={["content_manager"]} can={can(["lms.content.manage"])} visible={new Set()} />);
    expect(container.textContent).toBe("");
  });
});

describe("students per school chart", () => {
  it("draws one bar per school from the report, largest first, with the count as text", async () => {
    const { SchoolStudentsChart } = await import("@/components/tenant/ReportsSection");
    const counts = (students: number) => ({
      students,
      teachers: 0,
      classrooms: 0,
      enrollments: 0,
      unenrolled_students: 0,
      classrooms_without_teacher: 0,
      guardians_verified: 0,
      guardians_pending: 0,
    });
    const { container } = render(
      <SchoolStudentsChart
        schools={[
          { school_id: "a", name: "مدرسه الف", code: "a", region_id: null, has_active_year: true, counts: counts(12) },
          { school_id: "b", name: "مدرسه ب", code: "b", region_id: null, has_active_year: true, counts: counts(40) },
        ]}
      />,
    );
    const items = screen.getAllByRole("listitem");
    expect(items.map((li) => li.textContent)).toEqual(["مدرسه ب۴۰", "مدرسه الف۱۲"]);
    const result = await axe.run(container);
    expect(result.violations).toEqual([]);
  });

  it("draws nothing for a single school", async () => {
    const { SchoolStudentsChart } = await import("@/components/tenant/ReportsSection");
    const { container } = render(<SchoolStudentsChart schools={[]} />);
    expect(container.textContent).toBe("");
  });
});
