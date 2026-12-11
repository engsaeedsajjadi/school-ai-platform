import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { TenantAdmin } from "@/components/TenantAdmin";

afterEach(() => vi.restoreAllMocks());

const tenant = (i: number) => ({
  id: `t${i}`,
  name: `مدرسه ${i}`,
  slug: `school-${i}`,
  status: "active",
  created_at: "2026-12-01T08:00:00Z",
});

describe("tenant list", () => {
  it("pages through every tenant", async () => {
    const urls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      urls.push(url);
      const offset = Number(new URL(url, "http://x").searchParams.get("offset"));
      const items = Array.from({ length: offset === 0 ? 20 : 5 }, (_, i) => tenant(offset + i));
      return new Response(JSON.stringify({ items, total: 25, limit: 20, offset }), {
        status: 200,
        headers: { "content-type": "application/json" },
      });
    });
    render(<TenantAdmin />);
    expect(await screen.findByText("school-0")).toBeTruthy();
    expect(screen.queryByText("school-24")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "صفحه بعد" }));
    expect(await screen.findByText("school-24")).toBeTruthy();
    expect(urls.at(-1)).toContain("offset=20");
    expect(screen.queryByRole("button", { name: "صفحه بعد" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "صفحه قبل" }));
    expect(await screen.findByText("school-0")).toBeTruthy();
  });
});
