import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PasswordCard, validatePasswordChange } from "@/components/PasswordCard";
import { ImportsSection } from "@/components/tenant/ImportsSection";
import type { ImportBatch, School } from "@/lib/api";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

afterEach(() => vi.restoreAllMocks());

const school: School = {
  id: "s1",
  region_id: null,
  name: "دبستان نمونه",
  code: "demo",
  timezone: "Asia/Tehran",
  status: "active",
  created_at: "2026-01-01T00:00:00Z",
};

const batch: ImportBatch = {
  id: "b1",
  school_id: "s1",
  kind: "students",
  status: "validated",
  file_name: "class-7.xlsx",
  total_rows: 3,
  valid_rows: 2,
  invalid_rows: 1,
  created_accounts: 0,
  linked_accounts: 0,
  error: null,
  credentials_available: false,
  created_by_me: true,
  created_at: "2026-12-01T08:00:00Z",
};

describe("password change", () => {
  it("validates before calling the API", () => {
    expect(validatePasswordChange({ current: "", next: "short", confirm: "x" })).toEqual({
      current: expect.any(String),
      next: expect.any(String),
      confirm: expect.any(String),
    });
    expect(validatePasswordChange({ current: "same-long-password", next: "same-long-password", confirm: "same-long-password" }).next).toContain("فرق");
    expect(validatePasswordChange({ current: "old", next: "a-new-long-password", confirm: "a-new-long-password" })).toEqual({});
  });

  it("sends the change and hands back the updated user", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(json(200, { id: "u", must_change_password: false }));
    const onUserChange = vi.fn();
    const { container } = render(<PasswordCard required onUserChange={onUserChange} />);
    await userEvent.type(screen.getByLabelText("رمز موقت"), "abcd-efgh-jkmn-pqrs");
    await userEvent.type(screen.getByLabelText("رمز عبور جدید"), "a-new-long-password");
    await userEvent.type(screen.getByLabelText("تکرار رمز عبور جدید"), "a-new-long-password");
    await userEvent.click(screen.getByRole("button", { name: "ذخیره رمز جدید" }));
    expect(onUserChange).toHaveBeenCalledWith(expect.objectContaining({ must_change_password: false }));
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(String(url)).toContain("/auth/password");
    expect(JSON.parse(String(init?.body))).toEqual({
      current_password: "abcd-efgh-jkmn-pqrs",
      new_password: "a-new-long-password",
    });
    expect((await axe.run(container)).violations).toEqual([]);
  });
});

describe("excel import", () => {
  it("uploads a file as multipart, shows row problems and commits the valid rows", async () => {
    const calls: { url: string; method?: string; body: unknown; contentType: string | null }[] = [];
    let current: ImportBatch = { ...batch, status: "validating" };
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      calls.push({ url, method: init?.method, body: init?.body, contentType: new Headers(init?.headers).get("Content-Type") });
      if (url.endsWith("/imports") && init?.method === "POST") {
        current = { ...batch, status: "validated" };
        return json(202, { ...batch, status: "validating" });
      }
      if (url.endsWith("/commit")) {
        current = { ...current, status: "committed", created_accounts: 2 };
        return json(202, { ...current, status: "committing" });
      }
      if (url.endsWith("/imports")) return json(200, [current]);
      if (url.endsWith("/imports/b1")) {
        return json(200, {
          ...current,
          rows: [
            { row_number: 2, display_name: "الف", email: "a@example.com", phone: null, status: "valid", issues: [] },
            { row_number: 3, display_name: "ب", email: "bad", phone: null, status: "invalid", issues: ["email_invalid"] },
          ],
        });
      }
      return json(404, { error: { code: "not_found" } });
    });
    const onImported = vi.fn();
    const { container } = render(<ImportsSection tenantId="t1" schools={[school]} onImported={onImported} />);
    const form = await screen.findByRole("form", { name: "بارگذاری فایل اکسل" });
    // the file type is checked before uploading
    await userEvent.upload(within(form).getByLabelText("فایل اکسل"), new File(["x"], "list.csv", { type: "text/csv" }), {
      applyAccept: false,
    });
    await userEvent.click(within(form).getByRole("button", { name: "بارگذاری و بررسی" }));
    expect(within(form).getByText("فقط فایل ‎.xlsx‎ پذیرفته می‌شود.")).toBeTruthy();
    expect(calls.some((c) => c.method === "POST")).toBe(false);

    const xlsx = new File([new Uint8Array([0x50, 0x4b])], "class-7.xlsx", {
      type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    });
    await userEvent.upload(within(form).getByLabelText("فایل اکسل"), xlsx);
    await userEvent.click(within(form).getByRole("button", { name: "بارگذاری و بررسی" }));
    const post = calls.find((c) => c.method === "POST" && c.url.endsWith("/imports"))!;
    expect(post.body).toBeInstanceOf(FormData);
    expect(post.contentType).toBeNull(); // the browser adds the multipart boundary
    const sent = post.body as FormData;
    expect([sent.get("kind"), sent.get("school_id"), (sent.get("file") as File).name]).toEqual(["students", "s1", "class-7.xlsx"]);

    const details = await screen.findByRole("region", { name: "جزئیات class-7.xlsx" });
    expect(await within(details).findByText("ایمیل معتبر نیست")).toBeTruthy();
    expect(within(details).queryByText("a@example.com")).toBeNull(); // only problems by default
    await userEvent.click(within(details).getByRole("button", { name: "ثبت ۲ ردیف معتبر" }));
    expect(calls.some((c) => c.url.endsWith("/imports/b1/commit") && c.method === "POST")).toBe(true);
    expect(onImported).toHaveBeenCalled();
    expect((await axe.run(container)).violations).toEqual([]);
  });
});

describe("school setup workbook (D-112)", () => {
  it("offers both templates, previews counts per sheet and names the column of each error", async () => {
    const setupBatch: ImportBatch = {
      ...batch,
      id: "b2",
      kind: "school_setup",
      file_name: "school.xlsx",
      total_rows: 4,
      valid_rows: 2,
      invalid_rows: 2,
      sheets: ["classes", "timetable"],
      summary: { validation: { classes: { valid: 1, invalid: 1 }, timetable: { valid: 1, invalid: 1 } } },
    };
    const urls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      urls.push(`${init?.method ?? "GET"} ${url}`);
      if (url.includes("/imports/template")) return new Response(new Blob(["x"]), { status: 200 });
      if (url.endsWith("/imports")) return json(200, [setupBatch]);
      if (url.endsWith("/imports/b2")) {
        return json(200, {
          ...setupBatch,
          rows: [
            { sheet: "classes", row_number: 2, display_name: "هفتم ۱", email: null, phone: null, status: "valid", issues: [], data: {} },
            { sheet: "classes", row_number: 3, display_name: "هفتم ۲", email: null, phone: null, status: "invalid", issues: ["year_unknown:سال تحصیلی"], data: {} },
            { sheet: "timetable", row_number: 2, display_name: "هفتم ۱، شنبه 07:30", email: null, phone: null, status: "valid", issues: ["schedule_created"], data: {} },
            { sheet: "timetable", row_number: 3, display_name: "هفتم ۱، شنبه 08:00", email: null, phone: null, status: "invalid", issues: ["schedule_conflict"], data: {} },
          ],
        });
      }
      return json(404, { error: { code: "not_found" } });
    });
    vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:x");
    vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => undefined);
    const { container } = render(<ImportsSection tenantId="t1" schools={[school]} onImported={vi.fn()} />);
    const form = await screen.findByRole("form", { name: "بارگذاری فایل اکسل" });
    await userEvent.selectOptions(within(form).getByLabelText("نوع"), "school_setup");
    expect(screen.getByText(/یک برگه برای هر نوع اطلاعات/)).toBeTruthy();
    await userEvent.click(within(form).getByRole("button", { name: "دریافت مثال پرشده" }));
    expect(urls.some((u) => u.includes("/imports/template?kind=school_setup&sample=true"))).toBe(true);

    await userEvent.click(await screen.findByRole("button", { name: "جزئیات" }));
    const details = await screen.findByRole("region", { name: "جزئیات school.xlsx" });
    const summary = within(details).getByRole("table", { name: "خلاصه هر برگه" });
    expect(within(summary).getByText("برنامه هفتگی")).toBeTruthy();
    expect(await within(details).findByText("«سال تحصیلی»: این سال تحصیلی نه در فایل است نه در برنامه")).toBeTruthy();
    expect(within(details).getByText("با زنگ دیگری از همان کلاس، معلم یا مکان هم‌زمان است")).toBeTruthy();
    expect(within(details).queryByText("هفتم ۱")).toBeNull(); // only errors by default
    await userEvent.click(within(details).getByLabelText("فقط ردیف‌های دارای خطا"));
    await userEvent.selectOptions(within(details).getByLabelText("برگه"), "timetable");
    expect(within(details).getByText("برنامه هفتگی تازه (پیش‌نویس) ساخته می‌شود")).toBeTruthy();
    expect(within(details).queryByText("هفتم ۲")).toBeNull();
    expect(within(details).getByRole("button", { name: "ثبت ۲ ردیف" })).toBeTruthy();
    expect((await axe.run(container)).violations).toEqual([]);
  });
});

describe("profiles and account", () => {
  it("accepts common mobile spellings", async () => {
    const { looksLikeMobile } = await import("@/components/AccountForm");
    expect(looksLikeMobile("۰۹۱۲۱۲۳۴۵۶۷")).toBe(true);
    expect(looksLikeMobile("+98 912 123 4567")).toBe(true);
    expect(looksLikeMobile("12345")).toBe(false);
  });

  it("edits a student profile with a Jalali birth date", async () => {
    const { ProfilePanel } = await import("@/components/tenant/ProfilePanel");
    const calls: { url: string; method?: string; body: unknown }[] = [];
    const profile = {
      user_id: "u1",
      display_name: "دانش‌آموز نمونه",
      email: "kid@example.com",
      phone: null,
      roles: ["student"],
      student: { student_number: null, birth_date: null },
      teacher: null,
      can_edit: true,
    };
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      calls.push({ url: String(input), method: init?.method, body: init?.body ? JSON.parse(String(init.body)) : undefined });
      return json(200, profile);
    });
    const { container } = render(<ProfilePanel tenantId="t1" userId="u1" onClose={() => undefined} />);
    const form = await screen.findByRole("form", { name: "پروفایل دانش‌آموز" });
    await userEvent.type(within(form).getByLabelText("شماره دانش‌آموزی"), "1405001");
    await userEvent.type(within(form).getByLabelText("تاریخ تولد (شمسی)"), "۱۳۹۳/۰۱/۰۱");
    await userEvent.click(within(form).getByRole("button", { name: "ذخیره پروفایل دانش‌آموز" }));
    const put = calls.find((c) => c.method === "PUT")!;
    expect(put.url).toContain("/people/u1/profile/student");
    expect(put.body).toEqual({ student_number: "1405001", birth_date: "2014-03-21" });
    expect((await axe.run(container)).violations).toEqual([]);
  });
});
