import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, describe, expect, it, vi } from "vitest";

import { InboxSection, NotificationBell, NotificationSettingsSection } from "@/components/tenant/NotificationsSection";
import { ChildPortal, ConversationsSection, LinkReviewSection, MyLinkRequestsSection } from "@/components/tenant/ParentPortal";
import type { Child, School } from "@/lib/api";
import { base64UrlToBytes, type Conversation, type LinkReview, type Notification, type PreferenceRow } from "@/lib/notify";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}
type Call = { url: string; method?: string; body: unknown };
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

const school: School = { id: "sc1", name: "دبیرستان نمونه", code: "s1", timezone: "Asia/Tehran", created_at: "2026-09-01T00:00:00Z" } as School;

const note = (id: string, read: boolean): Notification => ({
  id,
  category: "grade_recorded",
  title: `نمره تازه ${id}`,
  body: "نمره ثبت شد.",
  link: "/t/t1#my-assignments",
  created_at: "2026-12-10T08:00:00Z",
  read_at: read ? "2026-12-10T09:00:00Z" : null,
  deliveries: [{ channel: "email", status: "sent", sent_at: "2026-12-10T08:01:00Z" }],
});

describe("notification inbox", () => {
  it("lists notifications, marks one read and tells the bell", async () => {
    let items = [note("n1", false), note("n2", true)];
    const calls = mockFetch((url, method, body) => {
      if (url.includes("/notifications/read") && method === "POST") {
        const ids = (body as { ids: string[] }).ids;
        items = items.map((n) => (ids.includes(n.id) ? { ...n, read_at: "2026-12-11T00:00:00Z" } : n));
        return json(200, { updated: ids.length });
      }
      if (url.includes("/notifications?") || url.endsWith("/notifications")) return json(200, items);
      return undefined;
    });
    const changed = vi.fn();
    const { container } = render(<InboxSection tenantId="t1" onChanged={changed} />);
    expect(await screen.findByText("نمره تازه n1")).toBeTruthy();
    expect(screen.getByText("نمره تازه n2")).toBeTruthy();
    const first = screen.getByText("نمره تازه n1").closest("li") as HTMLElement;
    await userEvent.click(within(first).getByRole("button", { name: "خواندم" }));
    await waitFor(() => expect(changed).toHaveBeenCalled());
    const mark = calls.find((c) => c.url.endsWith("/notifications/read"));
    expect(mark?.body).toEqual({ ids: ["n1"] });
    expect((await axe.run(container)).violations).toEqual([]);
  });

  it("shows the unread count on the bell", async () => {
    mockFetch((url) => (url.endsWith("/notifications/unread-count") ? json(200, { count: 3 }) : undefined));
    render(<NotificationBell tenantId="t1" version={0} />);
    expect(await screen.findByRole("link", { name: /^اعلان‌ها\s*: ۳ اعلان خوانده‌نشده$/ })).toBeTruthy();
  });
});

describe("notification preferences", () => {
  it("saves one switch and keeps channels without a provider off", async () => {
    const rows: PreferenceRow[] = [
      { category: "grade_recorded", channel: "in_app", enabled: true, default: true, available: true },
      { category: "grade_recorded", channel: "email", enabled: true, default: true, available: true },
      { category: "grade_recorded", channel: "sms", enabled: false, default: false, available: false },
      { category: "grade_recorded", channel: "push", enabled: false, default: false, available: true },
    ];
    const calls = mockFetch((url, method, body) => {
      if (url.endsWith("/notification-preferences") && method === "PUT") return json(200, rows.map((r) => ({ ...r, ...((body as { items: PreferenceRow[] }).items.find((i) => i.channel === r.channel) ?? {}) })));
      if (url.endsWith("/notification-preferences")) return json(200, rows);
      if (url.endsWith("/push/config")) return json(200, { enabled: false, vapid_public_key: null });
      return undefined;
    });
    render(<NotificationSettingsSection tenantId="t1" />);
    const email = await screen.findByRole("checkbox", { name: /نمره.*ایمیل/ });
    const sms = screen.getByRole("checkbox", { name: /نمره.*پیامک/ });
    expect((sms as HTMLInputElement).disabled).toBe(true);
    await userEvent.click(email);
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual({ items: [{ category: "grade_recorded", channel: "email", enabled: false }] });
  });
});

describe("guardian portal", () => {
  const child: Child = { student_user_id: "s1", display_name: "سارا", relationship: "mother" } as Child;

  it("shows a child's summary and report card from the child-scoped endpoints only", async () => {
    const calls = mockFetch((url) => {
      if (url.endsWith("/my-children/s1/overview"))
        return json(200, {
          student_user_id: "s1",
          display_name: "سارا",
          relationship: "mother",
          school_ids: ["sc1"],
          classroom_names: ["هفتم الف"],
          average_percent: "85.5",
          assignments_open: 2,
          assignments_missing: 1,
          exams_upcoming: 1,
          absences_30d: 2,
          lates_30d: 0,
          next_live_at: null,
          alerts: 0,
        });
      if (url.endsWith("/my-children/s1/week")) return json(200, { due: 1, exams: 0, grades: 2, absences: 0, lates: 0 });
      if (url.endsWith("/my-children/s1/report-card"))
        return json(200, { official: false, overall_percent: "85.5", rows: [{ subject_name: "ریاضی", average_percent: "90", items: 3 }] });
      return undefined;
    });
    const { container } = render(<ChildPortal tenantId="t1" child={child} />);
    expect(await screen.findByText("هفتم الف", { exact: false })).toBeTruthy();
    expect(screen.getByText("۸۵.۵٪")).toBeTruthy();
    await userEvent.click(screen.getByRole("tab", { name: "نمرات و کارنامه" }));
    expect(await screen.findByText("ریاضی")).toBeTruthy();
    expect(screen.getByText(/کارنامه رسمی مدرسه نیست/)).toBeTruthy();
    expect(calls.every((c) => c.url.includes("/my-children/s1/"))).toBe(true);
    expect((await axe.run(container)).violations).toEqual([]);
  });

  it("sends a link request with the Jalali birth date as an ISO date", async () => {
    const calls = mockFetch((url, method, body) => {
      if (url.endsWith("/my-link-requests") && method === "POST")
        return json(201, { id: "lr1", school_id: "sc1", school_name: school.name, student_number: (body as { student_number: string }).student_number, relationship: "father", status: "pending", created_at: "2026-12-11T00:00:00Z", decided_at: null, decision_reason: null });
      return undefined;
    });
    // Schools arrive after the section mounts, as they do in the workspace.
    const view = render(<MyLinkRequestsSection tenantId="t1" schools={[]} />);
    view.rerender(<MyLinkRequestsSection tenantId="t1" schools={[school]} />);
    await userEvent.click(await screen.findByRole("button", { name: "ثبت درخواست" }));
    expect(screen.getByText("شماره دانش‌آموزی را بنویسید.")).toBeTruthy();
    await userEvent.type(screen.getByLabelText("شماره دانش‌آموزی"), "1402-17");
    await userEvent.type(screen.getByLabelText("تاریخ تولد فرزند"), "1393/01/01");
    await userEvent.selectOptions(screen.getByLabelText("نسبت"), "father");
    await userEvent.click(screen.getByRole("button", { name: "ثبت درخواست" }));
    expect(await screen.findByText(/درخواست ثبت شد/)).toBeTruthy();
    const post = calls.find((c) => c.method === "POST");
    expect(post?.body).toEqual({ school_id: "sc1", student_number: "1402-17", student_birth_date: "2014-03-21", relationship: "father", note: null });
  });

  it("lets staff approve only a request that matches a student", async () => {
    const base: LinkReview = {
      id: "q1",
      guardian_user_id: "g1",
      guardian_name: "رضا",
      guardian_email: "reza@example.test",
      student_number: "1402-17",
      student_birth_date: "2014-03-21",
      relationship: "father",
      note: null,
      status: "pending",
      matched_student_user_id: "s1",
      matched_student_name: "سارا",
      already_linked: false,
      created_at: "2026-12-11T00:00:00Z",
      decided_at: null,
      decision_reason: null,
    };
    let queue: LinkReview[] = [base, { ...base, id: "q2", guardian_name: "ناشناس", matched_student_user_id: null, matched_student_name: null }];
    const calls = mockFetch((url, method) => {
      if (url.endsWith("/link-requests/q1/approve") && method === "POST") {
        queue = queue.filter((q) => q.id !== "q1");
        return json(200, { ...base, status: "approved" });
      }
      if (url.includes("/link-requests?")) return json(200, queue);
      return undefined;
    });
    render(<LinkReviewSection tenantId="t1" schools={[school]} />);
    const [match, unmatched] = (await screen.findAllByRole("listitem")) as [HTMLElement, HTMLElement];
    expect(within(unmatched).getByRole("button", { name: "تأیید و اتصال" })).toHaveProperty("disabled", true);
    await userEvent.selectOptions(within(match).getByLabelText("روش احراز"), "school_records");
    await userEvent.click(within(match).getByRole("button", { name: "تأیید و اتصال" }));
    expect(await screen.findByText("ولی به دانش‌آموز متصل شد.")).toBeTruthy();
    expect(calls.find((c) => c.url.endsWith("/approve"))?.body).toEqual({ method: "school_records" });
    // Rejecting needs a reason the guardian will see.
    await userEvent.click(screen.getByRole("button", { name: "رد درخواست" }));
    expect(screen.getByText(/دلیل رد را بنویسید/)).toBeTruthy();
    expect(calls.some((c) => c.url.endsWith("/reject"))).toBe(false);
  });

  it("opens a conversation and posts a reply", async () => {
    const conv: Conversation = {
      id: "c1",
      school_id: "sc1",
      student_user_id: "s1",
      student_name: "سارا",
      guardian_user_id: "g1",
      guardian_name: "رضا",
      teacher_user_id: "t9",
      teacher_name: "خانم معلم",
      subject: "تکلیف ریاضی",
      status: "open",
      last_message_at: "2026-12-11T00:00:00Z",
      unread: true,
      my_side: "guardian",
    };
    let msgs = [{ id: "m1", sender_user_id: "t9", sender_name: "خانم معلم", body: "سلام", created_at: "2026-12-11T00:00:00Z", mine: false }];
    const calls = mockFetch((url, method, body) => {
      if (url.endsWith("/conversations/c1/messages") && method === "POST") {
        const m = { id: "m2", sender_user_id: "g1", sender_name: "رضا", body: (body as { body: string }).body, created_at: "2026-12-11T01:00:00Z", mine: true };
        msgs = [...msgs, m];
        return json(201, m);
      }
      if (url.endsWith("/conversations/c1/messages")) return json(200, msgs);
      if (url.endsWith("/conversations")) return json(200, [conv]);
      return undefined;
    });
    const { container } = render(<ConversationsSection tenantId="t1" />);
    await userEvent.click(await screen.findByRole("button", { name: /تکلیف ریاضی/ }));
    expect(await screen.findByText("سلام")).toBeTruthy();
    await userEvent.type(screen.getByLabelText("پاسخ"), "ممنونم");
    await userEvent.click(screen.getByRole("button", { name: "ارسال پاسخ" }));
    expect(await screen.findByText("ممنونم")).toBeTruthy();
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ body: "ممنونم" });
    expect((await axe.run(container)).violations).toEqual([]);
  });
});

describe("web push key", () => {
  it("decodes the base64url VAPID public key", () => {
    const bytes = base64UrlToBytes("BAAB_-8");
    expect(Array.from(bytes)).toEqual([4, 0, 1, 255, 239]);
  });
});
