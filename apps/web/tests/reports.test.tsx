import { render, screen, within } from "@testing-library/react";
import axe from "axe-core";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ReportsSection } from "@/components/tenant/ReportsSection";
import type { ReportCounts, ReportOverview } from "@/lib/api";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

afterEach(() => vi.restoreAllMocks());

const counts = (over: Partial<ReportCounts> = {}): ReportCounts => ({
  students: 0,
  teachers: 0,
  classrooms: 0,
  enrollments: 0,
  unenrolled_students: 0,
  classrooms_without_teacher: 0,
  guardians_verified: 0,
  guardians_pending: 0,
  ...over,
});

const report: ReportOverview = {
  generated_at: "2026-12-10T08:00:00Z",
  tenant_wide: false,
  totals: counts({ students: 12, unenrolled_students: 3 }),
  regions: [
    { region_id: "p", name: "استان فارس", kind: "province", parent_id: null, school_count: 1, counts: counts({ students: 12 }) },
    { region_id: "r", name: "ناحیه ۱", kind: "region", parent_id: "p", school_count: 1, counts: counts({ students: 12 }) },
  ],
  schools: [
    {
      school_id: "s1",
      name: "دبیرستان نمونه",
      code: "s1",
      region_id: "r",
      has_active_year: false,
      counts: counts({ students: 12, unenrolled_students: 3 }),
    },
  ],
};

describe("reports", () => {
  it("shows totals, region paths and the gaps to act on", async () => {
    const fetch = vi.spyOn(globalThis, "fetch").mockResolvedValue(json(200, report));
    const { container } = render(<ReportsSection tenantId="t1" />);
    expect(await screen.findByText("فقط مدارس در حوزه دسترسی شما", { exact: false })).toBeTruthy();
    expect(String(fetch.mock.calls[0]?.[0])).toContain("/tenants/t1/reports/overview");
    const regions = screen.getByRole("table", { name: "گزارش مناطق" });
    expect(within(regions).getByRole("rowheader", { name: "استان فارس › ناحیه ۱" })).toBeTruthy();
    const schools = screen.getByRole("table", { name: "گزارش مدارس" });
    const row = within(schools).getByRole("row", { name: /دبیرستان نمونه/ });
    expect(within(row).getByText("ندارد")).toBeTruthy();
    expect(within(row).getByText("۳")).toBeTruthy();
    expect(within(row).getByText("۱۲")).toBeTruthy();
    const results = await axe.run(container);
    expect(results.violations).toEqual([]);
  });

  it("explains an empty scope", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json(200, { ...report, regions: [], schools: [] }));
    render(<ReportsSection tenantId="t1" />);
    expect(await screen.findByText("مدرسه‌ای در حوزه دسترسی شما نیست.")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });
});
