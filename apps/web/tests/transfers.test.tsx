import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, describe, expect, it, vi } from "vitest";

import { TransfersSection } from "@/components/tenant/TransfersSection";
import type { School } from "@/lib/api";
import type { Transfer } from "@/lib/transfers";

// REM-011: a student moves to another school once the receiving school agrees.

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}
const schools = [
  { id: "s1", name: "دبستان نمونه", code: "main" },
  { id: "s2", name: "دبستان شمال", code: "north" },
] as unknown as School[];
const waiting: Transfer = {
  id: "x1",
  student_user_id: "u1",
  student_name: "سارا احمدی",
  from_school_id: "s1",
  from_school_name: "دبستان نمونه",
  to_school_id: "s2",
  to_school_name: "دبستان شمال",
  status: "requested",
  reason: "جابه‌جایی خانواده",
  requested_by_name: "مدیر نمونه",
  created_at: "2026-12-12T08:00:00Z",
  decided_by_name: null,
  decided_at: null,
  decision_note: null,
  ended_enrollments: null,
  target_classroom_id: null,
  can_decide: false,
  can_cancel: true,
};
const member = { user_id: "u1", display_name: "سارا احمدی", email: "sara@example.com", status: "active", role: "student" };

type Call = { path: string; method: string; body: BodyInit | null | undefined };
function api(handler: (c: Call) => Response | undefined): Call[] {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input), "http://localhost");
    const c = { path: url.pathname, method: init?.method ?? "GET", body: init?.body };
    calls.push(c);
    return handler(c) ?? json(404, { error: { code: "not_found", message: "x" } });
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

describe("school transfers", () => {
  it("the old school asks for a move with a reason", async () => {
    let rows: Transfer[] = [];
    const calls = api((c) => {
      if (c.path === "/api/v1/tenants/t1/transfers") return json(200, rows);
      if (c.path === "/api/v1/tenants/t1/members") return json(200, { items: [member], total: 1 });
      if (c.path === "/api/v1/tenants/t1/schools/s1/transfers" && c.method === "POST") {
        rows = [waiting];
        return json(201, waiting);
      }
      return undefined;
    });
    const { container } = render(<TransfersSection tenantId="t1" schools={schools} mySchools={[schools[0]!]} />);
    await screen.findByText("درخواستی ثبت نشده است.");
    const to = screen.getByLabelText("واحد مقصد") as HTMLSelectElement;
    // The student's own school is not offered as the destination.
    expect([...to.options].map((o) => o.value)).toEqual(["", "s2"]);
    await userEvent.selectOptions(to, "s2");
    await waitFor(() => expect(screen.getByRole("option", { name: /سارا احمدی/ })).toBeTruthy());
    await userEvent.selectOptions(screen.getByLabelText("فرد منتقل‌شونده"), "u1");
    const send = screen.getByRole("button", { name: "فرستادن درخواست جابه‌جایی" }) as HTMLButtonElement;
    expect(send.disabled).toBe(true);
    await userEvent.type(screen.getByLabelText("علت انتقال"), "جابه‌جایی خانواده");
    await userEvent.click(send);
    await screen.findByText("درخواست جابه‌جایی فرستاده شد.");
    const sent = calls.find((c) => c.method === "POST");
    expect(JSON.parse(String(sent?.body))).toEqual({ student_user_id: "u1", to_school_id: "s2", reason: "جابه‌جایی خانواده" });
    const row = await screen.findByRole("row", { name: /سارا احمدی/ });
    expect(within(row).getByText("در انتظار پاسخ")).toBeTruthy();
    const results = await axe.run(container, { rules: { "color-contrast": { enabled: false } } });
    expect(results.violations).toEqual([]);
  });

  it("the receiving school accepts into a class, or needs a note to reject", async () => {
    let row: Transfer = { ...waiting, can_decide: true, can_cancel: false };
    const calls = api((c) => {
      if (c.path === "/api/v1/tenants/t1/transfers") return json(200, [row]);
      if (c.path === "/api/v1/tenants/t1/schools/s2/classrooms")
        return json(200, [{ id: "c1", name: "۷/۱", status: "active" }, { id: "c2", name: "قدیمی", status: "archived" }]);
      if (c.path === "/api/v1/tenants/t1/transfers/x1/accept") {
        row = { ...row, status: "accepted", can_decide: false, ended_enrollments: 1, decided_at: "2026-12-12T09:00:00Z", decided_by_name: "مدیر شمال" };
        return json(200, row);
      }
      return undefined;
    });
    render(<TransfersSection tenantId="t1" schools={schools} mySchools={[]} />);
    // Staff of the receiving school only cannot ask, so the form is not shown.
    expect(screen.queryByLabelText("واحد مبدأ")).toBeNull();
    await userEvent.click(await screen.findByRole("button", { name: "جزئیات" }));
    const cls = (await screen.findByLabelText("گروه تحصیلی در مقصد")) as HTMLSelectElement;
    await waitFor(() => expect([...cls.options].map((o) => o.value)).toEqual(["", "c1"]));
    expect((screen.getByRole("button", { name: "نپذیرفتن جابه‌جایی" }) as HTMLButtonElement).disabled).toBe(true);
    await userEvent.selectOptions(cls, "c1");
    await userEvent.click(screen.getByRole("button", { name: "قبول جابه‌جایی" }));
    await screen.findByText("جابه‌جایی انجام شد.");
    const sent = calls.find((c) => c.path.endsWith("/accept"));
    expect(JSON.parse(String(sent?.body))).toEqual({ classroom_id: "c1", note: null });
    await screen.findByText("انجام شد");
  });

  it("shows why a request was refused", async () => {
    api((c) => {
      if (c.path === "/api/v1/tenants/t1/transfers") return json(200, []);
      if (c.path === "/api/v1/tenants/t1/members") return json(200, { items: [member], total: 1 });
      if (c.method === "POST") return json(409, { error: { code: "transfer_pending", message: "x" } });
      return undefined;
    });
    render(<TransfersSection tenantId="t1" schools={schools} mySchools={[schools[0]!]} />);
    await userEvent.selectOptions(await screen.findByLabelText("واحد مقصد"), "s2");
    await waitFor(() => expect(screen.getByRole("option", { name: /سارا احمدی/ })).toBeTruthy());
    await userEvent.selectOptions(screen.getByLabelText("فرد منتقل‌شونده"), "u1");
    await userEvent.type(screen.getByLabelText("علت انتقال"), "دلیل");
    await userEvent.click(screen.getByRole("button", { name: "فرستادن درخواست جابه‌جایی" }));
    expect((await screen.findByRole("alert")).textContent).toContain("در انتظار پاسخ");
  });
});
