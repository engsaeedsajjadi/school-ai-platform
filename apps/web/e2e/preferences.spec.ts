import { createRequire } from "node:module";

import { expect, test, type Page } from "@playwright/test";

const adminEmail = process.env.E2E_ADMIN_EMAIL ?? "";
const adminPassword = process.env.E2E_ADMIN_PASSWORD ?? "";
const axePath = createRequire(import.meta.url).resolve("axe-core/axe.min.js");

test.skip(!adminEmail || !adminPassword, "E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD not set");

async function signIn(page: Page, email: string, password: string, labels = { email: "ایمیل", password: "رمز عبور", submit: "ورود" }) {
  await page.getByLabel(labels.email).fill(email);
  await page.getByLabel(labels.password, { exact: true }).fill(password);
  await page.getByRole("button", { name: labels.submit, exact: true }).click();
}

async function axeViolations(page: Page) {
  await page.addScriptTag({ path: axePath });
  return page.evaluate(async () => {
    const w = window as unknown as { axe: { run: () => Promise<{ violations: { id: string; nodes: unknown[] }[] }> } };
    const r = await w.axe.run();
    return r.violations.map((v) => `${v.id} (${v.nodes.length})`);
  });
}

test("language and theme follow the account across devices", async ({ page, browser }, info) => {
  const slug = `pref-${info.project.name}-${Date.now()}`;
  const ownerEmail = `${slug}-owner@school.example.com`;
  const password = "e2e-member-password-123";

  // Before sign-in the choice applies to this device only.
  await page.goto("/login");
  await page.getByRole("button", { name: "English" }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(page.locator("html")).toHaveAttribute("dir", "ltr");
  await expect(page.getByRole("heading", { name: "Sign in to your account" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Sign in to your account" })).toBeVisible();

  // The admin's account says Persian, and the account wins once signed in.
  await signIn(page, adminEmail, adminPassword, { email: "Email", password: "Password", submit: "Sign in" });
  await expect(page.getByRole("heading", { name: "پیشخوان" })).toBeVisible();
  await expect(page.locator("html")).toHaveAttribute("dir", "rtl");
  const form = page.getByRole("form", { name: "ایجاد مستأجر" });
  await form.getByLabel("نام سازمان").fill("سازمان آزمایشی");
  await form.getByLabel("نام مدرسه / مستأجر").fill(`فضای ${slug}`);
  await form.getByLabel("شناسه یکتا (لاتین)").fill(slug);
  await form.getByLabel("نام مالک").fill("مالک آزمایشی");
  await form.getByLabel("ایمیل مالک").fill(ownerEmail);
  await form.getByLabel("رمز اولیه مالک").fill(password);
  await form.getByRole("button", { name: "ایجاد مستأجر" }).click();
  await expect(page.getByRole("status").filter({ hasText: "ساخته شد" })).toBeVisible();
  await page.getByRole("button", { name: "خروج" }).click();
  await expect(page).toHaveURL(/\/login$/);

  // The owner picks English and the dark theme; both are saved to the account.
  await signIn(page, ownerEmail, password);
  await expect(page.getByRole("heading", { name: "پیشخوان" })).toBeVisible();
  await page.getByRole("button", { name: "English" }).click();
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  await page.getByLabel("Appearance").selectOption("dark");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.getByRole("region", { name: "My account" })).toBeVisible();
  const background = await page.evaluate(() => getComputedStyle(document.documentElement).backgroundColor);
  expect(background).toBe("rgb(17, 22, 20)");
  expect(await axeViolations(page)).toEqual([]);
  const scrollWidth = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(scrollWidth).toBeLessThanOrEqual(page.viewportSize()!.width);

  // A fresh device (no stored choice) gets the account's language and theme after sign-in.
  const other = await browser.newContext({ baseURL: info.project.use.baseURL, viewport: page.viewportSize() ?? undefined });
  const second = await other.newPage();
  await second.goto("/login");
  await expect(second.locator("html")).toHaveAttribute("lang", "fa");
  await signIn(second, ownerEmail, password);
  await expect(second.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  await expect(second.locator("html")).toHaveAttribute("dir", "ltr");
  await expect(second.locator("html")).toHaveAttribute("data-theme", "dark");
  await other.close();
});
