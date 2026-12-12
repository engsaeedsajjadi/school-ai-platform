import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, describe, expect, it, vi } from "vitest";

import { BrandHeader, BrandingSection } from "@/components/tenant/BrandingSection";
import type { School } from "@/lib/api";
import { brandStyle, contrast, MIN_CONTRAST, palette, type Branding } from "@/lib/branding";

// REM-010: the organization's and each school's name, color and logo.

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}
const schools = [
  { id: "s1", name: "دبستان نمونه", code: "main" },
  { id: "s2", name: "دبیرستان شهید", code: "two" },
] as unknown as School[];
const base: Branding = {
  tenant_id: "t1",
  school_id: null,
  display_name: "مدارس روشن",
  primary_color: null,
  on_primary: null,
  logo_url: null,
  own: { display_name: null, primary_color: null, logo_url: null },
};

type Call = { path: string; method: string; body: BodyInit | null | undefined; search: string };
function api(handler: (c: Call) => Response | undefined): Call[] {
  const calls: Call[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input), "http://localhost");
    const c = { path: url.pathname, search: url.search, method: init?.method ?? "GET", body: init?.body };
    calls.push(c);
    return handler(c) ?? json(404, { error: { code: "not_found", message: "x" } });
  });
  return calls;
}

afterEach(() => vi.restoreAllMocks());

describe("palette", () => {
  it("keeps the brand in light mode and lightens it until it reads on the dark surface", () => {
    for (const color of ["#1d4ed8", "#7c2d12", "#000000", "#0f5f58", "#6b21a8"]) {
      const p = palette(color);
      expect(p.primary).toBe(color);
      expect(contrast(p.primary, p.onPrimary)).toBeGreaterThanOrEqual(MIN_CONTRAST);
      expect(contrast(p.darkPrimary, "#1a211f")).toBeGreaterThanOrEqual(MIN_CONTRAST);
      expect(contrast(p.darkPrimary, p.darkOnPrimary)).toBeGreaterThanOrEqual(MIN_CONTRAST);
    }
  });

  it("sets no variables without a valid color", () => {
    expect(brandStyle(null)).toBeUndefined();
    expect(brandStyle("blue")).toBeUndefined();
    expect(brandStyle("#1d4ed8")?.["--brand-primary"]).toBe("#1d4ed8");
  });
});

describe("brand header", () => {
  it("shows the logo with a text alternative and the name", () => {
    render(<BrandHeader brand={{ ...base, logo_url: "/api/v1/branding/t1/b1/logo/0123456789abcdef" }} fallbackName="x" />);
    expect(screen.getByRole("heading", { name: "مدارس روشن" })).toBeTruthy();
    expect(screen.getByRole("img", { name: "لوگوی مدارس روشن" }).getAttribute("src")).toContain("/logo/0123456789abcdef");
  });
});

describe("branding editor", () => {
  it("saves the organization's name and color, refusing colors that are too light", async () => {
    let current = base;
    const calls = api((c) => {
      if (c.path === "/api/v1/tenants/t1/branding" && c.method === "GET") return json(200, current);
      if (c.path === "/api/v1/tenants/t1/branding" && c.method === "PATCH") {
        const body = JSON.parse(String(c.body)) as { display_name: string; primary_color: string };
        current = { ...current, display_name: body.display_name, primary_color: body.primary_color, own: { ...current.own, ...body } };
        return json(200, current);
      }
      return undefined;
    });
    const changed = vi.fn();
    const { container } = render(<BrandingSection tenantId="t1" schools={schools} tenantWide onChanged={changed} />);
    const name = await screen.findByLabelText("اسم روی سربرگ");
    await userEvent.type(name, "مدارس درخشان");
    const color = screen.getByLabelText("رنگ برند");
    await userEvent.clear(color);
    await userEvent.type(color, "#fde047");
    expect(screen.getByText(/خیلی روشن است/)).toBeTruthy();
    expect((screen.getByRole("button", { name: "ثبت برند" }) as HTMLButtonElement).disabled).toBe(true);
    await userEvent.clear(color);
    await userEvent.type(color, "#1D4ED8");
    await userEvent.click(screen.getByRole("button", { name: "ثبت برند" }));
    await screen.findByText("برند ذخیره شد.");
    const sent = calls.find((c) => c.method === "PATCH");
    expect(JSON.parse(String(sent?.body))).toEqual({ display_name: "مدارس درخشان", primary_color: "#1d4ed8" });
    expect(changed).toHaveBeenCalled();
    // The preview uses the brand's tokens.
    expect(screen.getByTestId("brand-preview").className).toContain("branded");
    const results = await axe.run(container, { rules: { "color-contrast": { enabled: false } } });
    expect(results.violations).toEqual([]);
  });

  it("lets a school admin brand only their school and upload or remove its logo", async () => {
    let own = base.own;
    const calls = api((c) => {
      if (c.path === "/api/v1/tenants/t1/branding" && c.method === "GET") {
        expect(c.search).toBe("?school_id=s1");
        return json(200, { ...base, school_id: "s1", display_name: "دبستان نمونه", own });
      }
      if (c.path === "/api/v1/tenants/t1/schools/s1/branding/logo" && c.method === "POST") {
        own = { ...own, logo_url: "/api/v1/branding/t1/b1/logo/0123456789abcdef" };
        return json(200, { ...base, school_id: "s1", logo_url: own.logo_url, own });
      }
      if (c.path === "/api/v1/tenants/t1/schools/s1/branding/logo" && c.method === "DELETE") {
        own = { ...own, logo_url: null };
        return json(200, { ...base, school_id: "s1", own });
      }
      return undefined;
    });
    render(<BrandingSection tenantId="t1" schools={[schools[0]!]} tenantWide={false} onChanged={() => undefined} />);
    const level = (await screen.findByLabelText("سطح برند")) as HTMLSelectElement;
    expect([...level.options].map((o) => o.value)).toEqual(["s1"]);
    const file = (await screen.findByLabelText("پرونده لوگو")) as HTMLInputElement;
    expect(file.accept).toBe("image/png,image/jpeg,image/webp");
    fireEvent.change(file, { target: { files: [new File([new Uint8Array([137, 80, 78, 71])], "logo.png", { type: "image/png" })] } });
    await screen.findByText("لوگو بارگذاری شد.");
    const sent = calls.find((c) => c.method === "POST");
    expect(((sent?.body as FormData).get("file") as File).name).toBe("logo.png");
    await userEvent.click(await screen.findByRole("button", { name: "برداشتن لوگو" }));
    await screen.findByText("لوگو برداشته شد.");
    await waitFor(() => expect(screen.queryByRole("button", { name: "برداشتن لوگو" })).toBeNull());
  });

  it("shows the API's reason when a save is refused", async () => {
    api((c) => {
      if (c.method === "GET") return json(200, base);
      if (c.method === "PATCH") return json(403, { error: { code: "forbidden", message: "x" } });
      return undefined;
    });
    render(<BrandingSection tenantId="t1" schools={schools} tenantWide onChanged={() => undefined} />);
    await userEvent.type(await screen.findByLabelText("اسم روی سربرگ"), "نام تازه");
    await userEvent.click(screen.getByRole("button", { name: "ثبت برند" }));
    expect((await screen.findByRole("alert")).textContent).toContain("اجازه");
  });
});
