/** The app frame: navigation built from the account, the quick-access matcher and the section list. */
import axe from "axe-core";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { Bot, Inbox } from "lucide-react";
import { afterEach, describe, expect, it, vi } from "vitest";

const nav = vi.hoisted(() => ({ path: "/t/t1" }));
vi.mock("next/navigation", () => ({
  usePathname: () => nav.path,
  useRouter: () => ({ push: vi.fn(), replace: vi.fn() }),
}));

const auth = vi.hoisted(() => ({ value: null as unknown }));
vi.mock("@/components/AuthProvider", () => ({ useAuth: () => auth.value }));
vi.mock("@/components/PreferencesProvider", () => ({
  usePreferences: () => ({ locale: "fa", theme: "system", choose: vi.fn() }),
}));

import { useMemo, useState } from "react";

import { AppShell, globalNav } from "@/components/AppShell";
import { ShellBreadcrumb, usePageChrome } from "@/components/shell/context";

// jsdom has no modal dialogs; the browser opens them with showModal.
HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) {
  this.setAttribute("open", "");
};
HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) {
  this.removeAttribute("open");
};
import { matches, normalize } from "@/components/shell/CommandPalette";
import { SidebarNav } from "@/components/shell/Sidebar";
import { SectionIndex } from "@/components/tenant/SectionIndex";
import type { User } from "@/lib/api";

afterEach(() => {
  cleanup();
  nav.path = "/t/t1";
});

const user = (over: Partial<User> = {}): User => ({
  id: "u1",
  email: "a@example.com",
  display_name: "کاربر آزمایشی",
  phone: null,
  platform_role: null,
  permissions: [],
  memberships: [
    { tenant_id: "t1", tenant_name: "مدرسه نمونه", tenant_slug: "sample", school_id: null, role: "teacher" },
    { tenant_id: "t1", tenant_name: "مدرسه نمونه", tenant_slug: "sample", school_id: "s1", role: "teacher" },
  ],
  mfa_enabled: false,
  must_change_password: false,
  locale: "fa",
  theme: "system",
  ...over,
});

describe("global navigation", () => {
  it("lists each organization once and no admin page without the permission", () => {
    const items = globalNav(user());
    expect(items.map((i) => i.href)).toEqual(["/", "/t/t1"]);
    expect(items[1]!.fullLoad).toBe(true);
  });

  it("adds platform admin only with platform.billing.read", () => {
    expect(globalNav(user({ permissions: ["platform.billing.read"] })).map((i) => i.href)).toContain("/admin");
  });
});

describe("quick access matcher", () => {
  it("treats Arabic and Persian letter forms, digits and the half-space alike", () => {
    expect(normalize("كلاس‌هاي ۱۲")).toBe(normalize("کلاسهای 12"));
    const item = { key: "x", label: "کلاس‌های زنده", href: "#ws-live", icon: null, keywords: "live" };
    expect(matches(item, "زنده كلاس")).toBe(true);
    expect(matches(item, "live")).toBe(true);
    expect(matches(item, "آزمون")).toBe(false);
  });
});

describe("sidebar navigation", () => {
  it("names its groups and marks the current page, with no axe violations", async () => {
    const { container } = render(
      <SidebarNav
        global={globalNav(user())}
        context="مدرسه نمونه"
        groups={[
          { key: "overview", label: "نمای کلی", items: [{ key: "inbox", label: "اعلان‌های من", href: "#ws-inbox", icon: <Inbox /> }] },
          { key: "ai", label: "هوش مصنوعی", items: [{ key: "ai-tutor", label: "معلم هوشمند", href: "#ws-ai-tutor", icon: <Bot /> }] },
        ]}
      />,
    );
    expect(screen.getByRole("navigation", { name: "ناوبری اصلی" })).toBeTruthy();
    expect(screen.getByRole("group", { name: "هوش مصنوعی" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "معلم هوشمند" }).getAttribute("href")).toBe("#ws-ai-tutor");
    expect(screen.getByRole("link", { name: "مدرسه نمونه" }).getAttribute("aria-current")).toBe("location");
    expect((await axe.run(container)).violations).toEqual([]);
  });
});

describe("section list inside groups", () => {
  it("finds sections inside group wrappers but never a nested one", () => {
    Element.prototype.scrollIntoView = vi.fn();
    render(
      <main>
        <SectionIndex />
        <div data-ws-group="org">
          <div id="ws-schools">
            <section aria-label="مدارس">
              <section aria-label="داخلی">x</section>
            </section>
          </div>
        </div>
        <section aria-label="اعضا">y</section>
      </main>,
    );
    fireEvent.click(screen.getByRole("button", { name: "رفتن به بخش…" }));
    expect(screen.getByRole("button", { name: "مدارس" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "اعضا" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "داخلی" })).toBeNull();
  });
});

/** A page that sets its sections on every render with a memoized value, as the workspace does. */
function SectionsPage() {
  const [n, setN] = useState(0);
  const chrome = useMemo(
    () => ({
      context: "مدرسه نمونه",
      breadcrumb: [{ label: "پیشخوان", href: "/" }, { label: "مدرسه نمونه" }],
      groups: [{ key: "ai", label: "هوش مصنوعی", items: [{ key: "ai-tutor", label: "معلم هوشمند", href: "#ws-ai-tutor", icon: <Bot /> }] }],
    }),
    [],
  );
  usePageChrome(chrome);
  return (
    <main>
      <button type="button" onClick={() => setN(n + 1)}>
        بار {n}
      </button>
    </main>
  );
}

describe("app frame", () => {
  it("shows the page's sections, breadcrumb and sign-out without updating in a loop", async () => {
    auth.value = { status: "authenticated", user: user(), retry: vi.fn(), signOut: vi.fn(), updateUser: vi.fn() };
    const { container } = render(<AppShell>{() => <SectionsPage />}</AppShell>);
    expect(await screen.findAllByRole("link", { name: "معلم هوشمند" })).not.toHaveLength(0);
    expect(screen.getAllByText("مدرسه نمونه", { selector: "[aria-current=page]" })).not.toHaveLength(0);
    expect(screen.getByRole("button", { name: "خروج" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "بار 0" }));
    expect(screen.getByRole("button", { name: "بار 1" })).toBeTruthy();
    expect(screen.getAllByRole("link", { name: "معلم هوشمند" })).not.toHaveLength(0);
    expect(container.querySelector("[data-app-shell]")).toBeTruthy();
  });

  it("opens quick access with Ctrl+K and finds a section by its Persian name", async () => {
    auth.value = { status: "authenticated", user: user(), retry: vi.fn(), signOut: vi.fn(), updateUser: vi.fn() };
    render(<AppShell>{() => <SectionsPage />}</AppShell>);
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const box = await screen.findByRole("combobox", { name: "جست‌وجوی صفحه یا بخش" });
    fireEvent.change(box, { target: { value: "هوشمند" } });
    expect(screen.getByRole("option", { name: /معلم هوشمند/ })).toBeTruthy();
    expect(screen.queryByRole("option", { name: /پیشخوان/ })).toBeNull();
  });

  it("hides navigation while a temporary password must be replaced", () => {
    auth.value = { status: "authenticated", user: user({ must_change_password: true }), retry: vi.fn(), signOut: vi.fn(), updateUser: vi.fn() };
    render(<AppShell>{() => <SectionsPage />}</AppShell>);
    expect(screen.queryByRole("navigation", { name: "ناوبری اصلی" })).toBeNull();
    expect(screen.queryByRole("button", { name: /بار/ })).toBeNull();
  });
});

describe("home page sidebar", () => {
  it("keeps organization and admin links on the page itself, not twice in the sidebar", () => {
    nav.path = "/";
    const admin = user({ permissions: ["platform.billing.read"] });
    auth.value = { status: "authenticated", user: admin, retry: vi.fn(), signOut: vi.fn(), updateUser: vi.fn() };
    render(<AppShell>{() => <p>home</p>}</AppShell>);
    const [sidebar] = screen.getAllByRole("navigation", { name: "ناوبری اصلی" });
    if (!sidebar) throw new Error("no sidebar");
    expect(sidebar.textContent).toContain("پیشخوان");
    expect(sidebar.textContent).not.toContain("مدرسه نمونه");
    expect(sidebar.textContent).not.toContain("مدیریت پلتفرم");
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const box = screen.getByRole("combobox", { name: "جست‌وجوی صفحه یا بخش" });
    fireEvent.change(box, { target: { value: "مدیریت" } });
    expect(screen.getByRole("option", { name: /مدیریت پلتفرم/ })).toBeTruthy();
  });
});

describe("page breadcrumb", () => {
  it("puts a page's breadcrumb in the header, with a full page load for the workspace", async () => {
    auth.value = { status: "authenticated", user: user(), retry: vi.fn(), signOut: vi.fn(), updateUser: vi.fn() };
    render(
      <AppShell>
        {() => (
          <ShellBreadcrumb
            items={[
              { label: "پیشخوان", href: "/" },
              { label: "فضای سازمان", href: "/t/t1", fullLoad: true },
              { label: "اشتراک و صورت‌حساب" },
            ]}
          />
        )}
      </AppShell>,
    );
    const crumbs = await screen.findByRole("navigation", { name: "مسیر صفحه" });
    expect(crumbs.textContent).toContain("اشتراک و صورت‌حساب");
    expect(screen.getByRole("link", { name: "بازگشت به فضای سازمان" }).getAttribute("href")).toBe("/t/t1");
  });
});
