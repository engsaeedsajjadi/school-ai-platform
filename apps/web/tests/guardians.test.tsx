import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ChildrenSection, GuardiansSection } from "@/components/tenant/GuardiansSection";
import type { GuardianRelation } from "@/lib/api";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

afterEach(() => vi.restoreAllMocks());

const pending: GuardianRelation = {
  id: "r1",
  guardian_user_id: "g1",
  guardian_name: "ولی نمونه",
  student_user_id: "s1",
  student_name: "دانش‌آموز نمونه",
  relationship: "mother",
  status: "pending",
  created_at: "2026-12-01T08:00:00Z",
  verified_at: null,
  verification_method: null,
};

describe("guardian verification", () => {
  it("verifies a pending relation with the chosen method", async () => {
    const calls: { url: string; method?: string; body: unknown }[] = [];
    let relations: GuardianRelation[] = [pending];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ url, method: init?.method, body });
      if (url.endsWith("/verify")) {
        relations = [{ ...pending, status: "active", verified_at: "2026-12-02T08:00:00Z", verification_method: body.method }];
        return json(200, relations[0]);
      }
      if (url.endsWith("/guardian-relations")) return json(200, relations);
      if (url.includes("/members")) return json(200, { items: [], total: 0 });
      return json(200, []);
    });
    const { container } = render(<GuardiansSection tenantId="t1" membersVersion={0} />);
    expect(await screen.findByText("در انتظار تأیید")).toBeTruthy();
    await userEvent.selectOptions(screen.getByLabelText(/روش تأیید رابطه/), "official_letter");
    await userEvent.click(screen.getByRole("button", { name: "تأیید رابطه ولی نمونه و دانش‌آموز نمونه" }));
    expect(await screen.findByText("تأییدشده")).toBeTruthy();
    const verify = calls.find((c) => c.url.endsWith("/guardian-relations/r1/verify"));
    expect(verify?.method).toBe("POST");
    expect(verify?.body).toEqual({ method: "official_letter" });
    // an active relation can be revoked but not verified again
    expect(screen.queryByRole("button", { name: /^تأیید رابطه/ })).toBeNull();
    expect(screen.getByRole("button", { name: /^لغو رابطه/ })).toBeTruthy();
    const results = await axe.run(container);
    expect(results.violations).toEqual([]);
  });
});

describe("parent consents", () => {
  it("shows each consent with its text and records a decision against the policy version", async () => {
    const calls: { url: string; method?: string; body: unknown }[] = [];
    let state = "none";
    const page = () => ({
      student_user_id: "s1",
      policy_version: "2026-12-1",
      consents: ["data_processing", "class_recording", "ai_tutoring", "media_publication"].map((t) => ({
        consent_type: t,
        state: t === "class_recording" ? state : "none",
        decided_at: t === "class_recording" && state !== "none" ? "2026-12-02T08:00:00Z" : null,
        decided_by_me: t === "class_recording" && state !== "none",
      })),
    });
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ url, method: init?.method, body });
      if (url.endsWith("/consents") && init?.method === "POST") {
        state = body.decision;
        return json(200, page());
      }
      if (url.endsWith("/consents")) return json(200, page());
      if (url.endsWith("/my-children")) {
        return json(200, [{ student_user_id: "s1", display_name: "دانش‌آموز نمونه", relationship: "father", school_ids: ["x"] }]);
      }
      return json(404, { error: { code: "not_found" } });
    });
    const { container } = render(<ChildrenSection tenantId="t1" />);
    await userEvent.click(await screen.findByRole("button", { name: "رضایت‌نامه‌ها" }));
    const panel = await screen.findByRole("region", { name: "رضایت‌نامه‌های دانش‌آموز نمونه" });
    expect(await within(panel).findByText("ضبط کلاس آنلاین")).toBeTruthy();
    expect(within(panel).getAllByText("هنوز تصمیمی ثبت نشده")).toHaveLength(4);
    await userEvent.click(within(panel).getByRole("button", { name: "رضایت می‌دهم: ضبط کلاس آنلاین" }));
    expect(await within(panel).findByText("رضایت داده شده")).toBeTruthy();
    const post = calls.find((c) => c.method === "POST");
    expect(post?.url).toContain("/my-children/s1/consents");
    expect(post?.body).toEqual({ consent_type: "class_recording", decision: "granted", policy_version: "2026-12-1" });
    // once granted, it can be withdrawn
    expect(within(panel).getByRole("button", { name: "رضایت نمی‌دهم: ضبط کلاس آنلاین" }).textContent).toBe("پس گرفتن رضایت");
    const results = await axe.run(container);
    expect(results.violations).toEqual([]);
  });
});
