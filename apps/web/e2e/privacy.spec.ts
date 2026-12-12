import { expect, test, type Page } from "./fixtures";

const adminEmail = process.env.E2E_ADMIN_EMAIL ?? "";
const adminPassword = process.env.E2E_ADMIN_PASSWORD ?? "";
// Set where the API runs with SCHOOL_DATA_ERASURE_GRACE_DAYS=0, so the erasure runs at once.
const runsNow = process.env.E2E_ERASURE_NOW === "1";

test.skip(!adminEmail || !adminPassword, "E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD not set");

async function signIn(page: Page, email: string, password: string) {
  await page.goto("/login");
  await page.getByLabel("ایمیل").fill(email);
  await page.getByLabel("رمز عبور").fill(password);
  await page.getByRole("button", { name: "ورود" }).click();
  await expect(page.getByRole("heading", { name: "پیشخوان" })).toBeVisible();
}

async function signOut(page: Page) {
  await page.getByRole("button", { name: "خروج", exact: true }).click();
  await expect(page).toHaveURL(/\/login$/);
}

test("an organization owner schedules, cancels and runs a member's data erasure", async ({ page }, info) => {
  const slug = `er-${info.project.name}-${Date.now()}`;
  const tenantName = `فضای ${slug}`;
  const ownerEmail = `${slug}-owner@school.example.com`;
  const parentEmail = `${slug}-parent@school.example.com`;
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

  await signIn(page, ownerEmail, password);
  await page.getByRole("link", { name: new RegExp(tenantName) }).click();
  await expect(page.getByRole("heading", { name: tenantName })).toBeVisible();
  const memberForm = page.getByRole("form", { name: "افزودن عضو" });
  await memberForm.getByLabel("نام و نام خانوادگی").fill("ولی آزمایشی");
  await memberForm.getByLabel("ایمیل عضو").fill(parentEmail);
  await memberForm.getByLabel("نقش").selectOption("parent_guardian");
  await memberForm.getByLabel("رمز اولیه").fill(password);
  await memberForm.getByRole("button", { name: "افزودن عضو" }).click();
  await expect(memberForm.getByRole("status")).toContainText("ولی آزمایشی");

  const card = page.getByRole("region", { name: "پاک‌سازی اطلاعات فردی" });
  await expect(card.getByRole("region", { name: "سیاست نگهداری" })).toContainText("گفتگوهای معلم هوشمند");
  const request = card.getByRole("form", { name: "درخواست پاک‌سازی" });
  async function schedule() {
    await request.getByLabel("گروه کاربری").selectOption("parent_guardian");
    await request.getByLabel("شخص مورد نظر", { exact: true }).selectOption({ label: `ولی آزمایشی (${parentEmail})` });
    await request.getByLabel("دلیل پاک‌سازی").fill("درخواست کتبی خود ولی");
    await request.getByLabel("تأیید نشانی الکترونیکی").fill(parentEmail);
    await request.getByRole("button", { name: "زمان‌بندی پاک‌سازی" }).click();
  }
  // A wrong address is refused before anything is scheduled.
  await request.getByLabel("گروه کاربری").selectOption("parent_guardian");
  await request.getByLabel("شخص مورد نظر", { exact: true }).selectOption({ label: `ولی آزمایشی (${parentEmail})` });
  await request.getByLabel("دلیل پاک‌سازی").fill("آزمایش");
  await request.getByLabel("تأیید نشانی الکترونیکی").fill("someone-else@school.example.com");
  await request.getByRole("button", { name: "زمان‌بندی پاک‌سازی" }).click();
  await expect(request.getByRole("alert")).toContainText("یکی نیست");

  const table = card.getByRole("table", { name: "پاک‌سازی‌ها" });
  if (!runsNow) {
    await schedule();
    await expect(request.getByRole("status")).toContainText("قابل لغو است");
    await expect(table).toContainText("در انتظار اجرا");
    await table.getByRole("button", { name: "انصراف از پاک‌سازی" }).click();
    await expect(table).toContainText("لغو شد");
    await signOut(page);
    await signIn(page, parentEmail, password); // nothing was erased
    return;
  }
  await schedule();
  // The worker runs it at once; the list shows the result after a reload.
  await expect
    .poll(async () => {
      await page.reload();
      return (await page.getByRole("table", { name: "پاک‌سازی‌ها" }).textContent()) ?? "";
    }, { timeout: 30_000 })
    .toContain("انجام شد");
  await expect(page.getByRole("table", { name: "پاک‌سازی‌ها" })).toContainText("حساب حذف‌شده");
  await signOut(page);
  // The erased person cannot sign in any more.
  await page.getByLabel("ایمیل").fill(parentEmail);
  await page.getByLabel("رمز عبور").fill(password);
  await page.getByRole("button", { name: "ورود" }).click();
  await expect(page.getByRole("alert")).toBeVisible();
});
