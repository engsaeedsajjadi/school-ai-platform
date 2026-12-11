import { fireEvent, render, screen, within } from "@testing-library/react";
import axe from "axe-core";
import { afterEach, describe, expect, it, vi } from "vitest";

import { parseClock, validateEntry, validateHoliday } from "@/components/tenant/forms";
import { MyTimetableSection, PlanningSection, WeekView } from "@/components/tenant/PlanningSection";
import type { CalendarDay, ScheduleEntry, School } from "@/lib/api";
import { jalaliMonthRange, shiftJalaliMonth } from "@/lib/date";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

afterEach(() => vi.restoreAllMocks());

const school: School = {
  id: "s1",
  tenant_id: "t1",
  name: "دبستان نمونه",
  code: "main",
  timezone: "Asia/Tehran",
  status: "active",
  region_id: null,
  created_at: "2026-09-01T00:00:00Z",
} as School;

const entry = (over: Partial<ScheduleEntry>): ScheduleEntry => ({
  id: "e1",
  schedule_id: "sc1",
  teacher_assignment_id: "a1",
  weekday: 0,
  starts_at: "07:30",
  ends_at: "08:15",
  room: null,
  classroom_id: "c1",
  classroom_name: "۷/۱",
  subject_id: "sub1",
  subject_name: "ریاضی",
  teacher_user_id: "u1",
  teacher_name: "خانم احمدی",
  ...over,
});

/** Answer each request by the end of its path; unknown paths fail the test loudly. */
function route(routes: Record<string, unknown | ((init?: RequestInit) => Response)>) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input), "http://localhost");
    const method = init?.method ?? "GET";
    // "POST /path" matches that method only; a bare "/path" suffix matches GET.
    const key = Object.keys(routes)
      .sort((a, b) => b.length - a.length)
      .find((k) => {
        const [m, path] = k.includes(" ") ? k.split(" ") : ["GET", k];
        return m === method && url.pathname.endsWith(path!);
      });
    if (!key) throw new Error(`unexpected ${init?.method ?? "GET"} ${url.pathname}`);
    const value = routes[key];
    return typeof value === "function" ? (value as (i?: RequestInit) => Response)(init) : json(200, value);
  });
}

function days(from: string, count: number, first: number): CalendarDay[] {
  return Array.from({ length: count }, (_, i) => {
    const d = new Date(`${from}T00:00:00Z`);
    d.setUTCDate(d.getUTCDate() + i);
    const weekday = (first + i) % 7;
    return {
      date: d.toISOString().slice(0, 10),
      weekday,
      weekend: weekday === 6,
      holidays: i === 3 ? ["اردوی مدرسه"] : [],
      term_name: "نیمسال اول",
      school_day: weekday !== 6 && i !== 3,
    };
  });
}

describe("planning forms", () => {
  it("reads times typed with Persian digits", () => {
    expect(parseClock("۷:۳۰")).toBe("07:30");
    expect(parseClock("24:00")).toBe("24:00");
    expect(parseClock("24:30")).toBeNull();
    expect(parseClock("7.30")).toBeNull();
  });

  it("checks a period before sending it", () => {
    const base = { teacher_assignment_id: "a1", weekday: "2", starts_at: "10:00", ends_at: "10:45", room: " ۱۰۱ " };
    expect(validateEntry(base).value).toEqual({ teacher_assignment_id: "a1", weekday: 2, starts_at: "10:00", ends_at: "10:45", room: "۱۰۱" });
    expect(validateEntry({ ...base, ends_at: "09:00" }).errors.ends_at).toBeTruthy();
    expect(validateEntry({ ...base, teacher_assignment_id: "" }).errors.teacher_assignment_id).toBeTruthy();
  });

  it("accepts a one-day holiday", () => {
    expect(validateHoliday({ name: "اردو", starts_on: "1405/09/24", ends_on: "" }).value).toEqual({
      name: "اردو",
      starts_on: "2026-12-15",
      ends_on: "2026-12-15",
    });
    expect(validateHoliday({ name: "x", starts_on: "1405/09/24", ends_on: "1405/09/23" }).errors.ends_on).toBeTruthy();
  });

  it("walks Jalali months across the year end", () => {
    expect(shiftJalaliMonth({ year: 1405, month: 12 }, 1)).toEqual({ year: 1406, month: 1 });
    expect(shiftJalaliMonth({ year: 1405, month: 1 }, -1)).toEqual({ year: 1404, month: 12 });
    expect(jalaliMonthRange(1405, 9)).toEqual({ from: "2026-11-22", to: "2026-12-21" });
  });
});

describe("weekly view", () => {
  it("groups periods by day, Saturday first, in time order", async () => {
    const { container } = render(
      <WeekView
        label="برنامه"
        entries={[
          entry({ id: "b", starts_at: "08:15", ends_at: "09:00", subject_name: "علوم" }),
          entry({ id: "a" }),
          entry({ id: "c", weekday: 2, room: "آزمایشگاه" }),
        ]}
      />,
    );
    const saturday = screen.getByRole("region", { name: "شنبه" });
    const items = within(saturday).getAllByRole("listitem").map((li) => li.textContent);
    expect(items[0]).toContain("ریاضی");
    expect(items[1]).toContain("علوم");
    expect(within(screen.getByRole("region", { name: "دوشنبه" })).getByText(/آزمایشگاه/)).toBeTruthy();
    expect(within(screen.getByRole("region", { name: "یکشنبه" })).getByText("زنگی ندارد")).toBeTruthy();
    // Friday shows only when something is scheduled on it.
    expect(screen.queryByRole("region", { name: "جمعه" })).toBeNull();
    expect((await axe.run(container)).violations).toEqual([]);
  });
});

describe("planning section", () => {
  it("shows which period a refused slot clashes with", async () => {
    const existing = entry({ weekday: 2, starts_at: "10:00", ends_at: "10:45" });
    const fetch = route({
      "/academic-years": [{ id: "y1", school_id: "s1", name: "۱۴۰۵-۱۴۰۶", starts_on: "2026-09-23", ends_on: "2027-06-21", status: "active" }],
      "/schedules": [{ id: "sc1", school_id: "s1", academic_year_id: "y1", term_id: null, name: "برنامه اول", status: "draft" }],
      "/terms": [],
      "/holidays": [],
      "/calendar": days("2026-11-22", 30, 0),
      "/courses": [],
      "/grade-levels": [],
      "/subjects": [],
      "/entries": [existing],
      "/teacher-assignments": [
        { id: "a1", classroom_id: "c1", classroom_name: "۷/۱", subject_id: "sub1", subject_name: "ریاضی", teacher_user_id: "u1", teacher_name: "خانم احمدی" },
        { id: "a2", classroom_id: "c2", classroom_name: "۷/۲", subject_id: "sub1", subject_name: "ریاضی", teacher_user_id: "u1", teacher_name: "خانم احمدی" },
      ],
      "POST /tenants/t1/schools/s1/schedules/sc1/entries": () =>
        json(409, {
          error: {
            code: "schedule_conflict",
            message: "overlap",
            details: { conflicts: [{ kind: "teacher", entry: existing }] },
            correlation_id: "c",
          },
        }),
    });
    const { container } = render(<PlanningSection tenantId="t1" schools={[school]} canManage />);
    fireEvent.click(await screen.findByRole("button", { name: "زنگ‌ها" }));
    const form = await screen.findByRole("form", { name: "افزودن زنگ" });
    fireEvent.change(within(form).getByLabelText("کلاس، درس و معلم"), { target: { value: "a2" } });
    fireEvent.change(within(form).getByLabelText("روز"), { target: { value: "2" } });
    fireEvent.change(within(form).getByLabelText("شروع"), { target: { value: "۱۰:۳۰" } });
    fireEvent.change(within(form).getByLabelText("پایان"), { target: { value: "11:15" } });
    fireEvent.click(within(form).getByRole("button", { name: "افزودن زنگ" }));
    const alert = await screen.findByText("این زنگ با زنگ‌های زیر تداخل دارد:");
    expect(alert.parentElement?.textContent).toContain("همان معلم");
    expect(alert.parentElement?.textContent).toContain("دوشنبه");
    const sent = fetch.mock.calls.find(([, init]) => init?.method === "POST");
    expect(JSON.parse(String(sent?.[1]?.body))).toEqual({
      teacher_assignment_id: "a2",
      weekday: 2,
      starts_at: "10:30",
      ends_at: "11:15",
      room: null,
    });
    expect((await axe.run(container)).violations).toEqual([]);
  });

  it("is read-only without the planning permission", async () => {
    route({
      "/academic-years": [],
      "/schedules": [],
      "/holidays": [],
      "/calendar": days("2026-11-22", 30, 0),
      "/courses": [],
      "/grade-levels": [],
      "/subjects": [],
    });
    render(<PlanningSection tenantId="t1" schools={[school]} canManage={false} />);
    expect(await screen.findByRole("region", { name: "تقویم مدرسه" })).toBeTruthy();
    expect(screen.queryByRole("form")).toBeNull();
  });
});

describe("my timetable", () => {
  it("shows the caller's week and marks holidays on the school calendar", async () => {
    route({
      "/my-timetable": [{ ...entry({}), role: "student", school_id: "s1", schedule_name: "برنامه اول" }],
      "/calendar": days("2026-11-22", 30, 0),
    });
    const { container } = render(<MyTimetableSection tenantId="t1" schools={[school]} />);
    expect(await screen.findByText(/ریاضی · ۷\/۱/)).toBeTruthy();
    const calendar = await screen.findByRole("table");
    expect(within(calendar).getByText("اردوی مدرسه")).toBeTruthy();
    expect((await axe.run(container)).violations).toEqual([]);
  });
});
