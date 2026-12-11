import { expect, test } from "@playwright/test";

const adminEmail = process.env.E2E_ADMIN_EMAIL ?? "";
const adminPassword = process.env.E2E_ADMIN_PASSWORD ?? "";

test.skip(!adminEmail || !adminPassword, "E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD not set");

test("unauthenticated visitor is sent to login and wrong password is rejected", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  // An unknown account, so repeated runs never lock out the real admin.
  await page.getByLabel("ایمیل").fill(`nobody-${Date.now()}@example.com`);
  await page.getByLabel("رمز عبور").fill("definitely-wrong-password");
  await page.getByRole("button", { name: "ورود" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "ایمیل" })).toContainText("ایمیل یا رمز عبور درست نیست");
});

test("platform admin creates a tenant; its owner signs in and sees only that tenant", async ({ page }, info) => {
  const slug = `e2e-${info.project.name}-${Date.now()}`;
  const ownerEmail = `${slug}@school.example.com`;
  const ownerPassword = "e2e-owner-password-123";

  await page.goto("/login");
  await page.getByLabel("ایمیل").fill(adminEmail);
  await page.getByLabel("رمز عبور").fill(adminPassword);
  await page.getByRole("button", { name: "ورود" }).click();
  await expect(page.getByRole("heading", { name: "پیشخوان" })).toBeVisible();
  await expect(page.getByRole("region", { name: "سلامت سامانه" })).toContainText("آماده");

  const form = page.getByRole("form", { name: "ایجاد مستأجر" });
  await form.getByLabel("نام سازمان").fill("سازمان آزمایشی");
  await form.getByLabel("نام مدرسه / مستأجر").fill(`مدرسه ${slug}`);
  await form.getByLabel("شناسه یکتا (لاتین)").fill(slug);
  await form.getByLabel("نام مالک").fill("مالک آزمایشی");
  await form.getByLabel("ایمیل مالک").fill(ownerEmail);
  await form.getByLabel("رمز اولیه مالک").fill(ownerPassword);
  await form.getByRole("button", { name: "ایجاد مستأجر" }).click();
  await expect(page.getByRole("status").filter({ hasText: "ساخته شد" })).toBeVisible();
  await expect(page.getByRole("table")).toContainText(slug);

  // Session survives a reload through the HttpOnly refresh cookie.
  await page.reload();
  await expect(page.getByRole("heading", { name: "پیشخوان" })).toBeVisible();

  await page.getByRole("button", { name: "خروج" }).click();
  await expect(page).toHaveURL(/\/login$/);

  await page.getByLabel("ایمیل").fill(ownerEmail);
  await page.getByLabel("رمز عبور").fill(ownerPassword);
  await page.getByRole("button", { name: "ورود" }).click();
  const account = page.getByRole("region", { name: "حساب من" });
  await expect(account).toContainText(`مدرسه ${slug}`);
  await expect(account).toContainText("مالک سازمان");
  await expect(page.getByRole("form", { name: "ایجاد مستأجر" })).toHaveCount(0);
});
