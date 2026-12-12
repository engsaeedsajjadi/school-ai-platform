import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PrivacySection } from "@/components/tenant/PrivacySection";
import { changedRows, type Erasure } from "@/lib/privacy";

// REM-014 part 2: the retention policy and erasure on request, for organization admins.

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}
const policy = {
  erasure_grace_days: 7,
  retention: [
    { data: "ai_conversations", days: 365 },
    { data: "notifications", days: 0 },
  ],
  kept: ["grades", "safeguarding_records"],
};
const member = { membership_id: "m1", user_id: "u1", email: "sara@example.com", display_name: "سارا", role: "student", school_id: "s1", region_id: null, status: "active" };
const scheduled: Erasure = {
  id: "e1",
  user_id: "u1",
  display_name: "سارا",
  status: "scheduled",
  reason: "درخواست کتبی ولی",
  requested_by_user_id: "o1",
  run_after: "2026-12-19T10:00:00Z",
  finished_at: null,
  created_at: "2026-12-12T10:00:00Z",
  report: null,
  error_code: null,
};

type Seen = { method: string; path: string; body: unknown };
function api(rows: () => Erasure[], answer: (s: Seen) => Response | undefined = () => undefined): Seen[] {
  const seen: Seen[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const s = { method: init?.method ?? "GET", path: new URL(String(input), "http://localhost").pathname, body: init?.body ? JSON.parse(String(init.body)) : null };
    seen.push(s);
    const custom = answer(s);
    if (custom) return custom;
    if (s.path.endsWith("/privacy/policy")) return json(200, policy);
    if (s.path.endsWith("/privacy/erasures") && s.method === "GET") return json(200, rows());
    if (s.path.endsWith("/members")) return json(200, { items: [member], total: 1, limit: 50, offset: 0 });
    return json(404, { error: { code: "not_found", message: "x" } });
  });
  return seen;
}

afterEach(() => vi.restoreAllMocks());

describe("personal data erasure", () => {
  it("shows the retention policy and what stays", async () => {
    api(() => []);
    render(<PrivacySection tenantId="t1" />);
    const p = await screen.findByRole("region", { name: "سیاست نگهداری" });
    expect(within(p).getByText(/گفتگوهای معلم هوشمند: ۳۶۵ روز/)).toBeTruthy();
    expect(within(p).getByText(/اعلان‌ها: تا درخواست پاک‌سازی نگه داشته می‌شود/)).toBeTruthy();
    expect(within(p).getByText(/سوابق حمایتی و مشاوره/)).toBeTruthy();
  });

  it("schedules an erasure only with a reason and the address typed again", async () => {
    let rows: Erasure[] = [];
    const seen = api(
      () => rows,
      (s) => {
        if (s.method === "POST" && s.path.endsWith("/privacy/erasures")) {
          rows = [scheduled];
          return json(201, scheduled);
        }
        return undefined;
      },
    );
    const onErased = vi.fn();
    const { container } = render(<PrivacySection tenantId="t1" onErased={onErased} />);
    expect(await screen.findByText(/۷ روز بعد انجام می‌شود/)).toBeTruthy();
    const submit = screen.getByRole("button", { name: "زمان‌بندی پاک‌سازی" });
    expect((submit as HTMLButtonElement).disabled).toBe(true);
    await waitFor(() => expect(screen.getByRole("option", { name: "سارا (sara@example.com)" })).toBeTruthy());
    await userEvent.selectOptions(screen.getByLabelText("شخص مورد نظر"), "u1");
    await userEvent.type(screen.getByLabelText("دلیل پاک‌سازی"), "درخواست کتبی ولی");
    expect((submit as HTMLButtonElement).disabled).toBe(true);
    await userEvent.type(screen.getByLabelText("تأیید نشانی الکترونیکی"), "sara@example.com");
    expect((await axe.run(container)).violations).toEqual([]);
    await userEvent.click(submit);
    expect(await screen.findByText(/زمان‌بندی شد و تا آن زمان قابل لغو است/)).toBeTruthy();
    expect(seen.find((s) => s.method === "POST")?.body).toEqual({ user_id: "u1", reason: "درخواست کتبی ولی", confirm_email: "sara@example.com" });
    expect(onErased).toHaveBeenCalled();
    expect(await screen.findByRole("button", { name: "انصراف از پاک‌سازی" })).toBeTruthy();
  });

  it("cancels a waiting erasure and shows server refusals", async () => {
    let rows: Erasure[] = [scheduled];
    const seen = api(
      () => rows,
      (s) => {
        if (s.path.endsWith("/erasures/e1/cancel")) {
          rows = [{ ...scheduled, status: "cancelled", finished_at: "2026-12-13T10:00:00Z" }];
          return json(200, rows[0]);
        }
        if (s.method === "POST" && s.path.endsWith("/privacy/erasures")) return json(422, { error: { code: "confirm_email_mismatch", message: "x" } });
        return undefined;
      },
    );
    render(<PrivacySection tenantId="t1" />);
    await userEvent.click(await screen.findByRole("button", { name: "انصراف از پاک‌سازی" }));
    expect(await screen.findByText("لغو شد")).toBeTruthy();
    expect(seen.some((s) => s.path === "/api/v1/tenants/t1/privacy/erasures/e1/cancel")).toBe(true);
    await waitFor(() => expect(screen.getByRole("option", { name: "سارا (sara@example.com)" })).toBeTruthy());
    await userEvent.selectOptions(screen.getByLabelText("شخص مورد نظر"), "u1");
    await userEvent.type(screen.getByLabelText("دلیل پاک‌سازی"), "درخواست");
    await userEvent.type(screen.getByLabelText("تأیید نشانی الکترونیکی"), "x@example.com");
    await userEvent.click(screen.getByRole("button", { name: "زمان‌بندی پاک‌سازی" }));
    expect(await screen.findByText("نشانی ایمیل نوشته‌شده با ایمیل این شخص یکی نیست.")).toBeTruthy();
  });

  it("counts the rows of a report, not the kept list", () => {
    expect(changedRows({ notifications: 2, ai_messages: 3, kept: ["grades"] })).toBe(5);
    expect(changedRows(null)).toBe(0);
  });
});
