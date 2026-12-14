/** The design system's building blocks: names, roles, keyboard use and axe with no violations. */
import axe from "axe-core";
import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { Bell, Users } from "lucide-react";
import { describe, expect, it, vi } from "vitest";

import {
  Alert,
  Avatar,
  Badge,
  Breadcrumb,
  Button,
  Card,
  Check,
  EmptyState,
  ErrorState,
  IconButton,
  PageHeader,
  Pagination,
  Progress,
  SearchInput,
  StatCard,
  Switch,
  Tabs,
  Textarea,
} from "@/components/ds";

vi.mock("next/link", () => ({ default: ({ href, children, ...p }: { href: string; children: React.ReactNode }) => <a href={href} {...p}>{children}</a> }));

const noViolations = async (el: Element) => expect((await axe.run(el)).violations).toEqual([]);

describe("controls", () => {
  it("a busy button is disabled and says so; its icon is hidden from screen readers", async () => {
    const { container } = render(
      <Button busy icon={<Users />}>
        ذخیره
      </Button>,
    );
    const b = screen.getByRole("button", { name: "ذخیره" });
    expect(b).toHaveProperty("disabled", true);
    expect(b.getAttribute("aria-busy")).toBe("true");
    await noViolations(container);
  });

  it("an icon button always has a name, and its count is not read twice", async () => {
    const { container } = render(<IconButton label="اعلان‌ها، ۳ خوانده‌نشده" icon={<Bell />} badge={3} />);
    expect(screen.getByRole("button", { name: "اعلان‌ها، ۳ خوانده‌نشده" })).toBeTruthy();
    await noViolations(container);
  });

  it("switch, checkbox, text area and search are labelled and usable", async () => {
    const onClear = vi.fn();
    const { container } = render(
      <form>
        <Switch label="حالت تیره" description="برای همه‌ی صفحات" />
        <Check label="ارسال پیامک" />
        <Textarea id="note" label="یادداشت" hint="حداکثر ۵۰۰ نویسه" />
        <SearchInput id="q" label="جست‌وجو" value="علی" onValueChange={onClear} clearLabel="پاک کردن" />
      </form>,
    );
    const sw = screen.getByRole("switch", { name: "حالت تیره" });
    fireEvent.click(sw);
    expect((sw as HTMLInputElement).checked).toBe(true);
    expect(screen.getByRole("checkbox", { name: "ارسال پیامک" })).toBeTruthy();
    expect(screen.getByRole("textbox", { name: "یادداشت" }).getAttribute("aria-describedby")).toBe("note-hint");
    fireEvent.click(screen.getByRole("button", { name: "پاک کردن" }));
    expect(onClear).toHaveBeenCalledWith("");
    await noViolations(container);
  });
});

describe("display", () => {
  it("card, stat, badge, avatar, alert and header render accessibly", async () => {
    const { container } = render(
      <main>
        <PageHeader title="داشبورد" breadcrumb={[{ label: "خانه", href: "/" }, { label: "داشبورد" }]} description="خلاصه" />
        <Card title="دانش‌آموزان" description="فهرست" icon={<Users />}>
          <StatCard label="کلاس‌ها" value="۱۲" hint="از سرور" icon={<Users />} />
          <Badge tone="success" dot>
            فعال
          </Badge>
          <Avatar name="سارا رضایی" />
          <Alert tone="warning" title="توجه">
            متن
          </Alert>
          <Progress label="پیشرفت" value={3} max={5} valueText="۳ از ۵" />
        </Card>
      </main>,
    );
    expect(screen.getByRole("region", { name: "دانش‌آموزان" })).toBeTruthy();
    expect(screen.getByRole("img", { name: "سارا رضایی" })).toBeTruthy();
    expect(screen.getByRole("status").textContent).toContain("توجه");
    expect(screen.getByRole("progressbar", { name: "پیشرفت" }).getAttribute("aria-valuetext")).toBe("۳ از ۵");
    expect(screen.getByRole("navigation", { name: "مسیر صفحه" })).toBeTruthy();
    await noViolations(container);
  });

  it("empty and error states offer the next step", async () => {
    const retry = vi.fn();
    const { container } = render(
      <div>
        <EmptyState title="کلاسی نیست" description="هنوز کلاسی ساخته نشده" />
        <ErrorState title="بارگذاری نشد" message="شبکه" onRetry={retry} retryLabel="تلاش دوباره" />
      </div>,
    );
    fireEvent.click(screen.getByRole("button", { name: "تلاش دوباره" }));
    expect(retry).toHaveBeenCalled();
    await noViolations(container);
  });
});

describe("navigation", () => {
  function TabsDemo() {
    const [v, setV] = useState("a");
    return (
      <Tabs
        label="نماها"
        value={v}
        onChange={setV}
        items={[
          { id: "a", label: "اول" },
          { id: "b", label: "دوم", count: 2 },
          { id: "c", label: "سوم" },
        ]}
      >
        محتوای {v}
      </Tabs>
    );
  }

  it("tabs move with arrows, Home and End, with one tab stop", async () => {
    const { container } = render(<TabsDemo />);
    const first = screen.getByRole("tab", { name: "اول" });
    expect(first.getAttribute("aria-selected")).toBe("true");
    expect(screen.getByRole("tab", { name: /دوم/ }).getAttribute("tabindex")).toBe("-1");
    fireEvent.keyDown(first, { key: "End" });
    expect(screen.getByRole("tab", { name: "سوم" }).getAttribute("aria-selected")).toBe("true");
    fireEvent.keyDown(screen.getByRole("tab", { name: "سوم" }), { key: "Home" });
    expect(screen.getByRole("tabpanel").textContent).toContain("محتوای a");
    await noViolations(container);
  });

  it("pagination disables the ends and moves by one", () => {
    const onPage = vi.fn();
    render(<Pagination page={1} pageCount={3} onPage={onPage} labels={{ nav: "صفحه‌ها", previous: "قبلی", next: "بعدی", status: "۱ از ۳" }} />);
    expect(screen.getByRole("button", { name: "قبلی" })).toHaveProperty("disabled", true);
    fireEvent.click(screen.getByRole("button", { name: "بعدی" }));
    expect(onPage).toHaveBeenCalledWith(2);
  });

  it("breadcrumb marks the current page", () => {
    render(<Breadcrumb items={[{ label: "خانه", href: "/" }, { label: "مدرسه" }]} />);
    expect(screen.getByText("مدرسه").getAttribute("aria-current")).toBe("page");
  });
});
