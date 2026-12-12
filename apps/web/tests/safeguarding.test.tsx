import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, describe, expect, it, vi } from "vitest";

import { CounselingSection, SafeguardingQueueSection, SafetyReportSection } from "@/components/tenant/SafeguardingSection";
import type { School } from "@/lib/api";
import type { Report } from "@/lib/safeguarding";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}
type Call = { url: string; method: string; body: unknown };
function mockFetch(handler: (url: string, method: string, body: unknown) => Response | undefined): Call[] {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ url, method, body });
    return handler(url, method, body) ?? json(200, []);
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

const school = { id: "sc1", name: "دبیرستان نمونه" } as School;
const report: Report = {
  id: "r1",
  school_id: "sc1",
  category: "bullying",
  context: "live_class",
  status: "open",
  created_at: "2026-12-12T08:00:00Z",
  handled_at: null,
  reporter_user_id: "u1",
  reporter_name: "سارا",
  subject_user_id: null,
  subject_name: null,
  context_ref: null,
  description: "در چت کلاس به من توهین می‌کنند.",
  handled_by_user_id: null,
  resolution: null,
};

describe("safety reports", () => {
  it("asks for a real description, then files the report and lists it", async () => {
    const calls = mockFetch((url, method) => {
      if (url.endsWith("/safety-reports") && method === "POST")
        return json(201, { id: "r1", school_id: "sc1", category: "bullying", context: "school", status: "open", created_at: "2026-12-12T08:00:00Z", handled_at: null });
      return undefined;
    });
    const { container } = render(<SafetyReportSection tenantId="t1" schools={[school]} />);
    await userEvent.type(screen.getByLabelText("چه اتفاقی افتاد؟"), "کوتاه");
    await userEvent.click(screen.getByRole("button", { name: "ارسال گزارش" }));
    expect(await screen.findByText(/دست‌کم در یک جمله/)).toBeTruthy();
    expect(calls.some((c) => c.method === "POST")).toBe(false);

    await userEvent.type(screen.getByLabelText("چه اتفاقی افتاد؟"), " و یک توضیح بیشتر درباره آنچه رخ داد");
    await userEvent.click(screen.getByRole("button", { name: "ارسال گزارش" }));
    expect(await screen.findByText(/گزارش به مسئولان مدرسه رسید/)).toBeTruthy();
    const post = calls.find((c) => c.method === "POST");
    expect(post?.url).toContain("/tenants/t1/safety-reports");
    expect(post?.body).toMatchObject({ school_id: "sc1", category: "bullying", context: "school" });
    const results = await axe.run(container, { rules: { "color-contrast": { enabled: false } } });
    expect(results.violations).toEqual([]);
  });

  it("staff must say what was done before closing a report", async () => {
    const calls = mockFetch((url, method) => {
      if (url.includes("/schools/sc1/safety-reports") && method === "GET") return json(200, [report]);
      if (url.endsWith("/decision")) return json(200, { ...report, status: "resolved", resolution: "با کلاس صحبت شد" });
      return undefined;
    });
    render(<SafeguardingQueueSection tenantId="t1" schools={[school]} />);
    expect(await screen.findByText(report.description)).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "رسیدگی شد" }));
    expect(await screen.findByText(/پیش از بستن/)).toBeTruthy();
    await userEvent.type(screen.getByLabelText("چه کاری انجام شد"), "با کلاس صحبت شد");
    await userEvent.click(screen.getByRole("button", { name: "رسیدگی شد" }));
    await waitFor(() => expect(calls.some((c) => c.url.endsWith("/decision"))).toBe(true));
    expect(calls.find((c) => c.url.endsWith("/decision"))?.body).toEqual({ status: "resolved", resolution: "با کلاس صحبت شد" });
  });
});

describe("counseling notes", () => {
  it("picks a student from a class roster and saves a note with a Jalali follow-up date", async () => {
    const calls = mockFetch((url, method) => {
      if (url.endsWith("/schools/sc1/classrooms")) return json(200, [{ id: "c1", name: "هفتم الف" }]);
      if (url.endsWith("/classrooms/c1/enrollments"))
        return json(200, [{ id: "e1", classroom_id: "c1", student_user_id: "s1", student_name: "علی", status: "active", created_at: "", ended_at: null }]);
      if (url.endsWith("/counseling-notes") && method === "POST")
        return json(201, { id: "n1", student_user_id: "s1", author_user_id: "u9", author_name: "مشاور", body: "x", follow_up_on: null, created_at: "2026-12-12T08:00:00Z" });
      return undefined;
    });
    render(<CounselingSection tenantId="t1" schools={[school]} />);
    await userEvent.selectOptions(await screen.findByLabelText("کلاس"), "c1");
    await userEvent.selectOptions(await screen.findByLabelText("دانش‌آموز"), "s1");
    await userEvent.type(await screen.findByLabelText("یادداشت تازه"), "گفتگو درباره استرس امتحان");
    await userEvent.type(screen.getByLabelText("پیگیری در تاریخ (اختیاری)"), "1405/10/01");
    await userEvent.click(screen.getByRole("button", { name: "ثبت یادداشت" }));
    expect(await screen.findByText("یادداشت ثبت شد.")).toBeTruthy();
    const post = calls.find((c) => c.method === "POST");
    expect(post?.url).toContain("/schools/sc1/students/s1/counseling-notes");
    expect(post?.body).toEqual({ body: "گفتگو درباره استرس امتحان", follow_up_on: "2026-12-22" });
  });
});
