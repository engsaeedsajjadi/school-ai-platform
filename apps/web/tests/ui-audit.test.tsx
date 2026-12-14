/** Regressions found by the UI audit: section list, wide tables, own 404 and error pages. */
import axe from "axe-core";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import ErrorPage from "@/app/error";
import NotFound from "@/app/not-found";
import { NotificationAdminSection } from "@/components/tenant/NotificationAdminSection";
import { SectionIndex } from "@/components/tenant/SectionIndex";
import { Table } from "@/components/tenant/shared";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("section list", () => {
  const page = () =>
    render(
      <main>
        <h1>سازمان</h1>
        <SectionIndex />
        <section aria-label="مدارس">
          <section aria-label="داخلی">x</section>
        </section>
        <section aria-label="اعضا">y</section>
      </main>,
    );

  it("lists only the page's own sections, jumps to one and closes", async () => {
    const scroll = vi.fn();
    Element.prototype.scrollIntoView = scroll;
    const { container } = page();
    const toggle = screen.getByRole("button", { name: "رفتن به بخش…" });
    expect(screen.queryByRole("button", { name: "اعضا" })).toBeNull();
    fireEvent.click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    expect(screen.queryByRole("button", { name: "داخلی" })).toBeNull();
    expect((await axe.run(container)).violations).toEqual([]);
    fireEvent.click(screen.getByRole("button", { name: "اعضا" }));
    expect(scroll).toHaveBeenCalledOnce();
    expect(document.activeElement).toBe(screen.getByRole("region", { name: "اعضا" }));
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
  });

  it("closes with Escape and gives the focus back", () => {
    page();
    const toggle = screen.getByRole("button", { name: "رفتن به بخش…" });
    fireEvent.click(toggle);
    fireEvent.keyDown(document, { key: "Escape" });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(document.activeElement).toBe(toggle);
  });
});

describe("wide tables", () => {
  const withWidths = (scrollWidth: number) => {
    vi.stubGlobal(
      "ResizeObserver",
      class {
        constructor(private readonly cb: () => void) {}
        observe() {
          this.cb();
        }
        disconnect() {}
      },
    );
    vi.spyOn(HTMLElement.prototype, "scrollWidth", "get").mockReturnValue(scrollWidth);
    vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(300);
    return render(<Table caption="فهرست" head={["نام"]}>{null}</Table>);
  };

  it("takes the keyboard focus only when it scrolls", async () => {
    withWidths(600);
    expect((await screen.findByRole("group", { name: "فهرست" })).tabIndex).toBe(0);
    cleanup();
    withWidths(300);
    expect(screen.queryByRole("group")).toBeNull();
  });
});

describe("notification settings", () => {
  it("asks for the organization's wording only for tenant-wide admins", async () => {
    const urls: string[] = [];
    vi.stubGlobal("fetch", async (url: string) => {
      urls.push(url);
      return new Response("[]", { status: 200, headers: { "Content-Type": "application/json" } });
    });
    render(<NotificationAdminSection tenantId="t1" tenantWide={false} />);
    await vi.waitFor(() => expect(urls.length).toBeGreaterThan(0));
    expect(urls.some((u) => u.includes("notification-templates"))).toBe(false);
    expect(screen.queryByRole("region", { name: "متن پیام‌ها" })).toBeNull();
  });
});

describe("own 404 and error pages", () => {
  it("speak the interface language and lead somewhere", () => {
    render(<NotFound />);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("این صفحه پیدا نشد");
    expect(screen.getByRole("link", { name: "رفتن به پیشخوان" }).getAttribute("href")).toBe("/");
    cleanup();
    const reset = vi.fn();
    render(<ErrorPage error={new Error("secret detail")} reset={reset} />);
    expect(screen.getByRole("alert").textContent).not.toContain("secret detail");
    fireEvent.click(screen.getByRole("button", { name: "تلاش دوباره" }));
    expect(reset).toHaveBeenCalledOnce();
  });
});
