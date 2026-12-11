import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AcademicsSection } from "@/components/tenant/AcademicsSection";
import { validateDated, validateMember, validateRegion, parseWholeNumber } from "@/components/tenant/forms";
import { academics, type School } from "@/lib/api";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

const school: School = {
  id: "s1",
  region_id: null,
  name: "دبیرستان نمونه",
  code: "demo",
  timezone: "Asia/Tehran",
  status: "active",
  created_at: "2026-01-01T00:00:00Z",
};

afterEach(() => vi.restoreAllMocks());

describe("phase 3 form rules", () => {
  it("validates Jalali date ranges and converts them for the API", () => {
    const ok = validateDated({ name: "۱۴۰۵-۱۴۰۶", starts_on: "۱۴۰۵/۰۷/۰۱", ends_on: "1406/03/31" });
    expect(ok.value).toEqual({ name: "۱۴۰۵-۱۴۰۶", starts_on: "2026-09-23", ends_on: "2027-06-21" });
    const reversed = validateDated({ name: "x", starts_on: "1406/03/31", ends_on: "1405/07/01" });
    expect(reversed.value).toBeNull();
    expect(reversed.errors.ends_on).toContain("بعد از");
    const bad = validateDated({ name: "", starts_on: "2026-09-23x", ends_on: "1404/12/30" });
    expect(Object.keys(bad.errors).sort()).toEqual(["ends_on", "name", "starts_on"]);
  });

  it("enforces the region hierarchy like the API", () => {
    expect(validateRegion({ kind: "province", name: "تهران", code: "tehran", parent_id: null })).toEqual({});
    expect(validateRegion({ kind: "region", name: "منطقه ۱", code: "r-1", parent_id: null }).parent_id).toBeDefined();
    expect(validateRegion({ kind: "province", name: "x", code: "Bad", parent_id: "p" })).toHaveProperty("code");
  });

  it("requires a region for a regional admin and nothing else", () => {
    const base = { email: "r@x.example.com", display_name: "Reg", initial_password: null };
    expect(validateMember({ ...base, role: "regional_admin", school_id: null, region_id: null }).region_id).toBeDefined();
    expect(validateMember({ ...base, role: "regional_admin", school_id: null, region_id: "r" })).toEqual({});
    expect(validateMember({ ...base, role: "teacher", school_id: "s", region_id: "r" }).region_id).toBeDefined();
    expect(validateMember({ ...base, role: "academic_deputy", school_id: null, region_id: null }).school_id).toBeDefined();
  });

  it("reads whole numbers typed with Persian digits", () => {
    expect(parseWholeNumber("۳۰")).toBe(30);
    expect(parseWholeNumber("3a")).toBeNull();
  });
});

describe("academic structure UI", () => {
  it("creates an academic year from Jalali input and only shows controls the role allows", async () => {
    const calls: { url: string; body: unknown }[] = [];
    let years: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ url, body });
      if (url.endsWith("/academic-years") && init?.method === "POST") {
        const y = { id: "y1", school_id: "s1", status: "planned", ...body };
        years = [y];
        return json(201, y);
      }
      if (url.endsWith("/academic-years")) return json(200, years);
      if (url.includes("/teacher-assignments")) return json(200, []);
      if (url.includes("/members")) return json(200, { items: [], total: 0 });
      return json(200, []);
    });
    const { container } = render(
      <AcademicsSection tenantId="t1" schools={[school]} perms={{ manage: true, enroll: true, assign: true }} />,
    );
    const form = await screen.findByRole("form", { name: "افزودن سال تحصیلی" });
    await userEvent.type(within(form).getByLabelText("نام سال تحصیلی"), "۱۴۰۵-۱۴۰۶");
    await userEvent.type(within(form).getByLabelText("تاریخ شروع (شمسی)"), "۱۴۰۵/۰۷/۰۱");
    await userEvent.type(within(form).getByLabelText("تاریخ پایان (شمسی)"), "۱۴۰۶/۰۳/۳۱");
    await userEvent.click(within(form).getByRole("button", { name: "افزودن سال تحصیلی" }));
    expect(await screen.findByText("سال تحصیلی «۱۴۰۵-۱۴۰۶» ساخته شد.")).toBeTruthy();
    const post = calls.find((c) => c.url.endsWith("/tenants/t1/schools/s1/academic-years") && c.body);
    expect(post?.body).toEqual({ name: "۱۴۰۵-۱۴۰۶", starts_on: "2026-09-23", ends_on: "2027-06-21" });
    expect(await screen.findByText("۱ مهر ۱۴۰۵")).toBeTruthy();
    expect(screen.getByRole("button", { name: "فعال‌سازی ۱۴۰۵-۱۴۰۶" })).toBeTruthy();

    const results = await axe.run(container, { rules: { "color-contrast": { enabled: false } } });
    expect(results.violations.map((v) => v.id)).toEqual([]);
  });

  it("is read-only for a role without manage permissions", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) =>
      String(input).includes("/members") ? json(200, { items: [], total: 0 }) : json(200, []),
    );
    render(<AcademicsSection tenantId="t1" schools={[school]} perms={{ manage: false, enroll: false, assign: false }} />);
    expect(await screen.findByText("سال‌های تحصیلی")).toBeTruthy();
    expect(screen.queryByRole("form")).toBeNull();
  });

  it("encodes ids in academic URLs", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValue(json(200, []));
    await academics.roster("t/1", "s?1", "c#1");
    expect(String(spy.mock.calls[0]![0])).toContain("/tenants/t%2F1/schools/s%3F1/classrooms/c%231/enrollments");
  });
});
