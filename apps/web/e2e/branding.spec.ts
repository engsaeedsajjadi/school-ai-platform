import path from "node:path";

import { expect, test, type Page } from "./fixtures";

// REM-010: an organization owner brands the workspace; members see the name, color and logo.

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

test("an owner sets the organization's name, color and logo (REM-010)", async ({ page }, info) => {
  const slug = `brand-${info.project.name}-${Date.now()}`;
  const ownerEmail = `${slug}-owner@school.example.com`;
  const password = "e2e-member-password-123";

  await signIn(page, adminEmail, adminPassword);
  const form = page.getByRole("form", { name: "ایجاد مستأجر" });
  await form.getByLabel("نام سازمان").fill("سازمان برند");
  await form.getByLabel("نام مدرسه / مستأجر").fill(`فضای ${slug}`);
  await form.getByLabel("شناسه یکتا (لاتین)").fill(slug);
  await form.getByLabel("نام مالک").fill("مالک برند");
  await form.getByLabel("ایمیل مالک").fill(ownerEmail);
  await form.getByLabel("رمز اولیه مالک").fill(password);
  await form.getByRole("button", { name: "ایجاد مستأجر" }).click();
  await expect(page.getByRole("status").filter({ hasText: "ساخته شد" })).toBeVisible();
  await page.getByRole("button", { name: "خروج" }).click();

  await signIn(page, ownerEmail, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  await expect(page.getByRole("heading", { name: `فضای ${slug}` })).toBeVisible();

  const card = page.getByRole("region", { name: "برند و ظاهر" });
  await card.getByLabel("اسم روی سربرگ").fill("مدارس درخشان");
  await card.getByLabel("رنگ برند").fill("#fde047");
  await expect(card.getByRole("button", { name: "ثبت برند" })).toBeDisabled();
  await card.getByLabel("رنگ برند").fill("#1d4ed8");
  await card.getByRole("button", { name: "ثبت برند" }).click();
  await expect(card.getByRole("status")).toContainText("برند ذخیره شد.");

  // The page heading and the primary buttons now carry the brand.
  await expect(page.getByRole("heading", { level: 1, name: "مدارس درخشان" })).toBeVisible();
  // Polled: the button's color transition runs for a moment after the change. The pointer
  // moves away first, or the hover shade (the brand's darker tone) shows.
  await page.mouse.move(0, 0);
  const save = card.getByRole("button", { name: "ثبت برند" });
  await expect.poll(() => save.evaluate((b) => getComputedStyle(b).backgroundColor)).toBe("rgb(29, 78, 216)");

  await card.getByLabel("پرونده لوگو").setInputFiles(path.join(import.meta.dirname, "fixtures", "logo.png"));
  await expect(card.getByRole("status")).toContainText("لوگو بارگذاری شد.");
  const logo = page.getByRole("img", { name: "لوگوی مدارس درخشان" });
  await expect(logo).toBeVisible();
  await expect.poll(() => logo.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(96);

  // An SVG is refused with a readable reason.
  await card.getByLabel("پرونده لوگو").setInputFiles({
    name: "logo.svg",
    mimeType: "image/svg+xml",
    buffer: Buffer.from('<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'),
  });
  await expect(card.getByRole("alert")).toContainText("نوع این فایل");

  // After a reload the brand stays; removing the logo takes it off the header.
  await page.reload();
  await expect(page.getByRole("heading", { level: 1, name: "مدارس درخشان" })).toBeVisible();
  await expect(logo).toBeVisible();
  await page.getByRole("region", { name: "برند و ظاهر" }).getByRole("button", { name: "برداشتن لوگو" }).click();
  await expect(logo).toHaveCount(0);
});
