import { expect, test, type Page } from "./fixtures";

// REM-011: a student moves to another school of the organization in two steps.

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

test("an owner moves a student to another school after asking and accepting (REM-011)", async ({ page }, info) => {
  const slug = `move-${info.project.name}-${Date.now()}`;
  const ownerEmail = `${slug}-owner@school.example.com`;
  const studentEmail = `${slug}-student@school.example.com`;
  const password = "e2e-member-password-123";

  await signIn(page, adminEmail, adminPassword);
  const form = page.getByRole("form", { name: "ایجاد مستأجر" });
  await form.getByLabel("نام سازمان").fill("سازمان جابه‌جایی");
  await form.getByLabel("نام مدرسه / مستأجر").fill(`فضای ${slug}`);
  await form.getByLabel("شناسه یکتا (لاتین)").fill(slug);
  await form.getByLabel("نام مالک").fill("مالک جابه‌جایی");
  await form.getByLabel("ایمیل مالک").fill(ownerEmail);
  await form.getByLabel("رمز اولیه مالک").fill(password);
  await form.getByRole("button", { name: "ایجاد مستأجر" }).click();
  await expect(page.getByRole("status").filter({ hasText: "ساخته شد" })).toBeVisible();
  await page.getByRole("button", { name: "خروج" }).click();

  await signIn(page, ownerEmail, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  const schoolForm = page.getByRole("form", { name: "افزودن مدرسه" });
  const newSchools: [string, string][] = [
    ["دبستان جنوب", "south"],
    ["دبستان شمال", "north"],
  ];
  for (const [name, code] of newSchools) {
    await schoolForm.getByLabel("نام مدرسه").fill(name);
    await schoolForm.getByLabel("شناسه مدرسه (لاتین)").fill(code);
    await schoolForm.getByRole("button", { name: "افزودن مدرسه" }).click();
    await expect(page.getByRole("region", { name: "مدارس" }).getByRole("table")).toContainText(name);
  }
  const memberForm = page.getByRole("form", { name: "افزودن عضو" });
  await memberForm.getByLabel("نام و نام خانوادگی").fill("سارا جابه‌جا");
  await memberForm.getByLabel("ایمیل عضو").fill(studentEmail);
  await memberForm.getByLabel("نقش").selectOption("student");
  await memberForm.getByLabel("مدرسه").selectOption({ label: "دبستان جنوب" });
  await memberForm.getByLabel("رمز اولیه").fill(password);
  await memberForm.getByRole("button", { name: "افزودن عضو" }).click();
  await expect(memberForm.getByRole("status")).toContainText("سارا جابه‌جا");

  // The page was loaded before the schools existed: reload so the transfer card offers them.
  await page.reload();
  const card = page.getByRole("region", { name: "جابه‌جایی‌های تحصیلی" });
  await card.getByLabel("واحد مبدأ").selectOption({ label: "دبستان جنوب" });
  await card.getByLabel("واحد مقصد").selectOption({ label: "دبستان شمال" });
  await expect(card.getByLabel("فرد منتقل‌شونده", { exact: true })).toContainText("سارا جابه‌جا");
  await card.getByLabel("فرد منتقل‌شونده", { exact: true }).selectOption({ label: `سارا جابه‌جا (${studentEmail})` });
  await card.getByLabel("علت انتقال").fill("جابه‌جایی محل زندگی خانواده");
  await card.getByRole("button", { name: "فرستادن درخواست جابه‌جایی" }).click();
  await expect(card.getByRole("status")).toContainText("درخواست جابه‌جایی فرستاده شد.");
  const row = card.getByRole("row", { name: /سارا جابه‌جا/ });
  await expect(row).toContainText("در انتظار پاسخ");

  await row.getByRole("button", { name: "جزئیات" }).click();
  await card.getByRole("button", { name: "قبول جابه‌جایی" }).click();
  await expect(card.getByRole("status").filter({ hasText: "جابه‌جایی انجام شد." })).toBeVisible();
  await expect(card.getByRole("row", { name: /سارا جابه‌جا/ }).first()).toContainText("انجام شد");

  // The members list follows at once: the student's role is at the new school too.
  const members = page.getByRole("region", { name: "اعضا" }).getByRole("table");
  await expect(members.getByRole("row", { name: /دبستان شمال/ })).toContainText(studentEmail);
  // And after a reload the history stays.
  await page.reload();
  await expect(page.getByRole("region", { name: "جابه‌جایی‌های تحصیلی" }).getByRole("row", { name: /سارا جابه‌جا/ })).toContainText("انجام شد");
});
