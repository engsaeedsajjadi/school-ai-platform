import { readFile } from "node:fs/promises";

import { expect, test, type Page } from "@playwright/test";

import { buildXlsx } from "./xlsx";

const adminEmail = process.env.E2E_ADMIN_EMAIL ?? "";
const adminPassword = process.env.E2E_ADMIN_PASSWORD ?? "";

test.skip(!adminEmail || !adminPassword, "E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD not set");

async function signIn(page: Page, email: string, password: string, heading = "پیشخوان") {
  await page.goto("/login");
  await page.getByLabel("ایمیل").fill(email);
  await page.getByLabel("رمز عبور").fill(password);
  await page.getByRole("button", { name: "ورود" }).click();
  await expect(page.getByRole("heading", { name: heading })).toBeVisible();
}

async function signOut(page: Page) {
  await page.getByRole("button", { name: "خروج" }).click();
  await expect(page).toHaveURL(/\/login$/);
}

test("students imported from Excel sign in with a temporary password and must change it", async ({ page }, info) => {
  const slug = `im-${info.project.name}-${Date.now()}`;
  const tenantName = `فضای ${slug}`;
  const ownerEmail = `${slug}-owner@school.example.com`;
  const studentEmail = `${slug}-kid@school.example.com`;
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
  const schoolForm = page.getByRole("form", { name: "افزودن مدرسه" });
  await schoolForm.getByLabel("نام مدرسه").fill("دبستان آزمایشی");
  await schoolForm.getByLabel("شناسه مدرسه (لاتین)").fill("main");
  await schoolForm.getByRole("button", { name: "افزودن مدرسه" }).click();

  const section = page.getByRole("region", { name: "ورود گروهی از اکسل" });
  const upload = section.getByRole("form", { name: "بارگذاری فایل اکسل" });
  await upload.getByLabel("نوع").selectOption("students");
  await upload.getByLabel("فایل اکسل").setInputFiles({
    name: "class-1.xlsx",
    mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    buffer: buildXlsx([
      ["نام و نام خانوادگی", "ایمیل", "تلفن همراه"],
      ["دانش‌آموز آزمایشی", studentEmail, ""],
      ["ردیف خراب", "not-an-email", ""],
    ]),
  });
  await upload.getByRole("button", { name: "بارگذاری و بررسی" }).click();

  // The worker validates in the background; the page polls until the batch is ready.
  const details = section.getByRole("region", { name: "جزئیات class-1.xlsx" });
  await expect(details.getByRole("button", { name: "ثبت ۱ ردیف معتبر" })).toBeVisible({ timeout: 20_000 });
  await expect(details).toContainText("ایمیل معتبر نیست");
  await details.getByRole("button", { name: "ثبت ۱ ردیف معتبر" }).click();
  const take = details.getByRole("button", { name: "دریافت رمزهای موقت (یک‌بار)" });
  await expect(take).toBeVisible({ timeout: 20_000 });
  await expect(details).toContainText("۱ حساب جدید ساخته شد");

  const downloadPromise = page.waitForEvent("download");
  await take.click();
  const download = await downloadPromise;
  const csv = (await readFile(await download.path())).toString("utf8").replace(/^﻿/, "");
  const line = csv.split(/\r?\n/).find((l) => l.includes(studentEmail));
  expect(line).toBeTruthy();
  const temporary = line!.split(",")[2]!;
  await expect(take).toHaveCount(0); // once only
  await expect(page.getByRole("region", { name: "اعضا" }).getByRole("table")).toContainText(studentEmail);
  await signOut(page);

  // The student signs in with the temporary password and has to replace it first.
  await signIn(page, studentEmail, temporary, "تعیین رمز عبور جدید");
  await page.getByLabel("رمز موقت").fill(temporary);
  await page.getByLabel("رمز عبور جدید", { exact: true }).fill("student-own-password-1");
  await page.getByLabel("تکرار رمز عبور جدید").fill("student-own-password-1");
  await page.getByRole("button", { name: "ذخیره رمز جدید" }).click();
  await expect(page.getByRole("heading", { name: "پیشخوان" })).toBeVisible();
  await expect(page.getByRole("link", { name: new RegExp(tenantName) })).toBeVisible();
  const scrollWidth = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(scrollWidth).toBeLessThanOrEqual(page.viewportSize()!.width);
});
