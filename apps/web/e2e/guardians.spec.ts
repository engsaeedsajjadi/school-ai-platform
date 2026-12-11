import { expect, test, type Page } from "@playwright/test";

const adminEmail = process.env.E2E_ADMIN_EMAIL ?? "";
const adminPassword = process.env.E2E_ADMIN_PASSWORD ?? "";

test.skip(!adminEmail || !adminPassword, "E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD not set");

async function signIn(page: Page, email: string, password: string) {
  await page.goto("/login");
  await page.getByLabel("ایمیل").fill(email);
  await page.getByLabel("رمز عبور").fill(password);
  await page.getByRole("button", { name: "ورود" }).click();
  await expect(page.getByRole("heading", { name: "پیشخوان" })).toBeVisible();
}

async function signOut(page: Page) {
  await page.getByRole("button", { name: "خروج" }).click();
  await expect(page).toHaveURL(/\/login$/);
}

async function openTenant(page: Page, name: string) {
  await page.getByRole("link", { name: new RegExp(name) }).click();
  await expect(page.getByRole("heading", { name })).toBeVisible();
}

test("a guardian sees the child only after verification, then records consent", async ({ page }, info) => {
  const slug = `gd-${info.project.name}-${Date.now()}`;
  const tenantName = `فضای ${slug}`;
  const ownerEmail = `${slug}-owner@school.example.com`;
  const parentEmail = `${slug}-parent@school.example.com`;
  const studentEmail = `${slug}-student@school.example.com`;
  const password = "e2e-member-password-123";

  await signIn(page, adminEmail, adminPassword);
  const form = page.getByRole("form", { name: "ایجاد مستأجر" });
  await form.getByLabel("نام سازمان").fill("سازمان آزمایشی");
  await form.getByLabel("نام مدرسه / مستأجر").fill(tenantName);
  await form.getByLabel("شناسه یکتا (لاتین)").fill(slug);
  await form.getByLabel("نام مالک").fill("مالک آزمایشی");
  await form.getByLabel("ایمیل مالک").fill(ownerEmail);
  await form.getByLabel("رمز اولیه مالک").fill(password);
  await form.getByRole("button", { name: "ایجاد مستأجر" }).click();
  await expect(page.getByRole("status").filter({ hasText: "ساخته شد" })).toBeVisible();
  await signOut(page);

  // Owner: a school, a student, a parent, and a pending link between them.
  await signIn(page, ownerEmail, password);
  await openTenant(page, tenantName);
  const schoolForm = page.getByRole("form", { name: "افزودن مدرسه" });
  await schoolForm.getByLabel("نام مدرسه").fill("دبستان آزمایشی");
  await schoolForm.getByLabel("شناسه مدرسه (لاتین)").fill("main");
  await schoolForm.getByRole("button", { name: "افزودن مدرسه" }).click();
  await expect(page.getByRole("region", { name: "مدارس" }).getByRole("table")).toContainText("دبستان آزمایشی");

  const memberForm = page.getByRole("form", { name: "افزودن عضو" });
  for (const [name, email, role] of [
    ["دانش‌آموز آزمایشی", studentEmail, "student"],
    ["ولی آزمایشی", parentEmail, "parent_guardian"],
  ] as const) {
    await memberForm.getByLabel("نام و نام خانوادگی").fill(name);
    await memberForm.getByLabel("ایمیل عضو").fill(email);
    await memberForm.getByLabel("نقش").selectOption(role);
    if (role === "student") await memberForm.getByLabel("مدرسه").selectOption({ label: "دبستان آزمایشی" });
    await memberForm.getByLabel("رمز اولیه").fill(password);
    await memberForm.getByRole("button", { name: "افزودن عضو" }).click();
    await expect(memberForm.getByRole("status")).toContainText(name);
  }

  const guardians = page.getByRole("region", { name: "اولیا و دانش‌آموزان" });
  const linkForm = guardians.getByRole("form", { name: "ثبت رابطه ولی" });
  await linkForm.getByRole("combobox", { name: "ولی", exact: true }).selectOption({ label: `ولی آزمایشی (${parentEmail})` });
  await linkForm
    .getByRole("combobox", { name: "دانش‌آموز", exact: true })
    .selectOption({ label: `دانش‌آموز آزمایشی (${studentEmail})` });
  await linkForm.getByLabel("نسبت").selectOption("father");
  await linkForm.getByRole("button", { name: "ثبت رابطه" }).click();
  await expect(guardians.getByRole("table")).toContainText("در انتظار تأیید");
  await signOut(page);

  // Parent before verification: no child.
  await signIn(page, parentEmail, password);
  await openTenant(page, tenantName);
  await expect(page.getByRole("region", { name: "فرزندان من" })).toContainText("موردی ثبت نشده است.");
  await signOut(page);

  // Owner verifies with the method used at the school office.
  await signIn(page, ownerEmail, password);
  await openTenant(page, tenantName);
  const rows = page.getByRole("region", { name: "اولیا و دانش‌آموزان" });
  await rows.getByLabel(/روش تأیید رابطه/).selectOption("school_records");
  await rows.getByRole("button", { name: /^تأیید رابطه/ }).click();
  await expect(rows.getByRole("table")).toContainText("تأییدشده");
  await expect(rows.getByRole("table")).toContainText("سوابق پرونده مدرسه");
  await signOut(page);

  // Parent: sees the child and gives consent to class recording.
  await signIn(page, parentEmail, password);
  await openTenant(page, tenantName);
  const children = page.getByRole("region", { name: "فرزندان من" });
  await expect(children).toContainText("دانش‌آموز آزمایشی");
  await children.getByRole("button", { name: "رضایت‌نامه‌ها" }).click();
  const consents = page.getByRole("region", { name: "رضایت‌نامه‌های دانش‌آموز آزمایشی" });
  await consents.getByRole("button", { name: "رضایت می‌دهم: ضبط کلاس آنلاین" }).click();
  await expect(consents.getByRole("status").or(consents.getByText("تصمیم شما ثبت شد."))).toBeVisible();
  await expect(consents.getByText("(توسط شما)")).toBeVisible();
  const scrollWidth = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(scrollWidth).toBeLessThanOrEqual(page.viewportSize()!.width);
  await signOut(page);

  // Owner: the decision appears in the consent history.
  await signIn(page, ownerEmail, password);
  await openTenant(page, tenantName);
  const history = page.getByRole("region", { name: "سابقه رضایت‌های اولیا" });
  await expect(history.getByRole("table")).toContainText("ضبط کلاس آنلاین");
  await expect(history.getByRole("table")).toContainText("رضایت داده شده");

  // The management report counts the student and the verified guardian, without names.
  const report = page.getByRole("region", { name: "گزارش‌های مدیریتی" });
  const schoolRow = report.getByRole("table", { name: "گزارش مدارس" }).getByRole("row", { name: /دبستان آزمایشی/ });
  await expect(schoolRow).toBeVisible();
  await expect(schoolRow.getByRole("cell").nth(1)).toHaveText("۱"); // students
  await expect(schoolRow.getByRole("cell").nth(7)).toHaveText("۱"); // verified guardians
  await expect(report).not.toContainText("دانش‌آموز آزمایشی");
  const reportWidth = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(reportWidth).toBeLessThanOrEqual(page.viewportSize()!.width);
});
