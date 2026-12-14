import path from "node:path";

import { expect, test, type Page } from "../e2e/fixtures";

// Audit flows through the real UI on the seed-dev demo tenant: what the e2e specs do not join up
// (a grade reaching the guardian, forbidden pages per role, a lost session or server).
const out = process.env.AUDIT_OUT ?? "../../artifacts/ui-audit";
const adminPassword = process.env.AUDIT_ADMIN_PASSWORD ?? "";
const demoPassword = process.env.AUDIT_DEMO_PASSWORD ?? "";
const run = process.env.AUDIT_RUN ?? ""; // one id for the whole run, set by the config
const title = `تمرین ممیزی ${run}`;
const otherSlug = `audit-${run}`;
const otherOwner = `${otherSlug}-owner@school.example.com`;
const otherPassword = "audit-member-password-123";

test.describe.configure({ mode: "default" });
test.skip(!adminPassword || !demoPassword, "AUDIT_ADMIN_PASSWORD / AUDIT_DEMO_PASSWORD not set");

const shot = (page: Page, name: string, folder = "flows") =>
  page.screenshot({ path: path.join(out, "screenshots", folder, `${name}.png`) });

async function signIn(page: Page, email: string, password: string) {
  // /login sends a signed-in visitor to the dashboard, so each person starts without a session.
  await page.context().clearCookies();
  await page.goto("/login");
  await page.getByLabel("ایمیل").fill(email);
  await page.getByLabel("رمز عبور").fill(password);
  await page.getByRole("button", { name: "ورود" }).click();
  await expect(page.getByRole("heading", { name: "پیشخوان" })).toBeVisible({ timeout: 20_000 });
}

async function demo(page: Page, who: string) {
  await signIn(page, `${who}@demo.example.com`, demoPassword);
  await page.getByRole("link", { name: /مدارس نمونه/ }).click();
  await expect(page.getByText("نقش شما:")).toBeVisible();
}

function inDays(days: number): string {
  const d = new Date(Date.now() + days * 86_400_000);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

test("setup: the owner adds a read-only auditor; the admin creates a second organization", async ({ page }) => {
  await demo(page, "owner");
  const form = page.getByRole("form", { name: "افزودن عضو" });
  await form.getByLabel("نام و نام خانوادگی").fill("ناظر نمونه");
  await form.getByLabel("ایمیل عضو").fill("auditor@demo.example.com");
  await form.getByLabel("نقش").selectOption("auditor");
  await form.getByLabel("رمز اولیه").fill(demoPassword);
  await form.getByRole("button", { name: "افزودن عضو" }).click();
  await expect(form.getByRole("status").or(form.getByRole("alert"))).toBeVisible();

  await signIn(page, "admin@example.com", adminPassword);
  const boot = page.getByRole("form", { name: "ایجاد مستأجر" });
  await boot.getByLabel("نام سازمان").fill("سازمان دوم ممیزی");
  await boot.getByLabel("نام مدرسه / مستأجر").fill(`فضای ${otherSlug}`);
  await boot.getByLabel("شناسه یکتا (لاتین)").fill(otherSlug);
  await boot.getByLabel("نام مالک").fill("مالک سازمان دوم");
  await boot.getByLabel("ایمیل مالک").fill(otherOwner);
  await boot.getByLabel("رمز اولیه مالک").fill(otherPassword);
  await boot.getByRole("button", { name: "ایجاد مستأجر" }).click();
  await expect(page.getByRole("status").filter({ hasText: "ساخته شد" })).toBeVisible();
  await shot(page, "setup-second-organization");
});

test("scenario C: assignment, submission, grade, and the guardian sees the grade", async ({ page }) => {
  await demo(page, "teacher1");
  const hw = page.getByRole("region", { name: "تکالیف و نمره‌ها" });
  const form = hw.getByRole("form", { name: "تکلیف جدید" });
  await form.getByLabel("کلاس و درس").selectOption({ label: "دهم ۱ — ریاضی ۱" });
  await form.getByLabel("عنوان تکلیف").fill(title);
  await form.getByLabel("شرح تکلیف").fill("معادله درجه دو x² − 5x + 6 = 0 را حل کنید.");
  await form.getByLabel("مهلت تحویل").fill(inDays(2));
  await form.getByRole("button", { name: "ساخت تکلیف" }).click();
  const detail = hw.getByRole("region", { name: `جزئیات «${title}»` });
  await detail.getByRole("button", { name: "انتشار" }).click();
  await expect(detail.getByRole("status")).toContainText("منتشر شد");
  await detail.scrollIntoViewIfNeeded();
  await shot(page, "C1-teacher-published");

  await demo(page, "student1");
  const my = page.getByRole("region", { name: "تکالیف من" });
  await my.getByRole("button", { name: title }).click();
  const mine = my.getByRole("region", { name: title });
  await mine.getByLabel("متن پاسخ").fill("x=2 و x=3 <img src=x onerror=window.__xss=1>");
  await mine.getByRole("button", { name: "ارسال", exact: true }).click();
  await expect(mine.getByRole("status")).toContainText("کار شما ارسال شد");
  await mine.scrollIntoViewIfNeeded();
  await shot(page, "C2-student-sent");

  await demo(page, "teacher1");
  await hw.getByRole("button", { name: title }).click();
  await detail.getByRole("button", { name: "دانش‌آموز یک" }).click();
  const work = detail.getByRole("region", { name: "کار دانش‌آموز یک" });
  await expect(work).toContainText("<img src=x onerror");
  expect(await page.evaluate(() => (window as { __xss?: number }).__xss)).toBeUndefined();
  await work.getByRole("textbox", { name: /^نمره/ }).first().fill("۱۸");
  await work.getByLabel("بازخورد برای دانش‌آموز").fill("آفرین، راه حل کامل است.");
  await work.getByRole("button", { name: "ثبت نمره" }).click();
  await expect(work.getByRole("status")).toContainText("نمره ثبت شد");
  await work.scrollIntoViewIfNeeded();
  await shot(page, "C3-teacher-graded");

  await demo(page, "student1");
  await expect(my.getByRole("row").filter({ hasText: title })).toContainText("۱۸");
  await my.scrollIntoViewIfNeeded();
  await shot(page, "C4-student-sees-grade");

  await demo(page, "parent1");
  const children = page.getByRole("region", { name: "فرزندان من" });
  await children.getByRole("listitem").filter({ hasText: "دانش‌آموز یک" }).getByRole("button", { name: "پرونده تحصیلی" }).click();
  const record = page.getByRole("region", { name: "پرونده تحصیلی دانش‌آموز یک" });
  await record.getByRole("tab", { name: "نمرات و کارنامه" }).click();
  await expect(record.getByRole("row").filter({ hasText: title })).toContainText("۱۸");
  await record.scrollIntoViewIfNeeded();
  await shot(page, "C5-parent-sees-grade");

  // A guardian of another child sees nothing of it.
  await demo(page, "parent2");
  await expect(page.getByRole("region", { name: "فرزندان من" })).not.toContainText("دانش‌آموز یک");
  await expect(page.locator("main")).not.toContainText(title);
});

test("a disguised upload is refused with a readable message", async ({ page }) => {
  await demo(page, "teacher1");
  const hw = page.getByRole("region", { name: "تکالیف و نمره‌ها" });
  await hw.getByRole("button", { name: title }).click();
  const detail = hw.getByRole("region", { name: `جزئیات «${title}»` });
  await detail.getByLabel("فایل پیوست").setInputFiles({
    name: "rahnama.pdf", mimeType: "application/pdf", buffer: Buffer.from("MZ" + "\0".repeat(600) + "not a pdf"),
  });
  await detail.getByRole("button", { name: "افزودن پیوست" }).click();
  await expect(detail.getByRole("alert")).toContainText("نوع این فایل");
  await detail.getByRole("alert").scrollIntoViewIfNeeded();
  await shot(page, "upload-disguised-file", "errors");
});

test("each role sees only its own sections", async ({ page }) => {
  const manage = ["افزودن عضو", "افزودن مدرسه"];
  for (const who of ["teacher1", "student1", "parent1", "auditor"]) {
    await demo(page, who);
    await expect(page.getByRole("region", { name: "مدارس" }).getByRole("table")).toBeVisible();
    for (const name of manage) await expect(page.getByRole("form", { name }), `${who}: ${name}`).toHaveCount(0);
    await expect(page.getByRole("region", { name: "پاک‌سازی اطلاعات فردی" }), who).toHaveCount(0);
  }
  // The auditor reads members but has no action on them.
  const members = page.getByRole("region", { name: "اعضا", exact: true });
  await expect(members).toBeVisible();
  await expect(members.getByRole("button", { name: /تعلیق|پروفایل/ })).toHaveCount(0);
});

test("forbidden pages answer with a message, not data", async ({ page }) => {
  await signIn(page, otherOwner, otherPassword);
  const other = await page.locator('a[href^="/t/"]').first().getAttribute("href");
  await demo(page, "teacher1");
  const own = new URL(page.url()).pathname;
  for (const [name, url] of [["admin", "/admin"], ["billing", `${own}/billing`], ["other-tenant", other!]] as const) {
    await page.goto(url);
    await expect(page.getByText("در حال بارگذاری…")).toHaveCount(0);
    await expect(page.locator("body"), name).not.toContainText("سازمان دوم ممیزی");
    await expect(page.locator("body"), name).toContainText(/اجازه|پیدا نشد|دسترسی/);
    await shot(page, `teacher-forbidden-${name}`, "errors");
  }
});

test("a lost session returns to sign-in; a lost server shows a friendly message", async ({ page, context }) => {
  await demo(page, "student1");
  await context.route("**/api/v1/**", (route) => route.abort());
  await page.reload();
  await expect(page.getByText("ارتباط با سرور برقرار نشد")).toBeVisible();
  await shot(page, "api-down", "errors");
  await context.unroute("**/api/v1/**");
  await page.getByRole("button", { name: "تلاش دوباره" }).click();
  await expect(page.getByText("نقش شما:")).toBeVisible();
  await context.clearCookies();
  await page.reload();
  await expect(page).toHaveURL(/\/login$/);
});

test("sign-in: validation, no open redirect, and a limit on repeated failures", async ({ page }) => {
  await page.goto("/login?next=https://evil.example/&returnTo=//evil.example");
  await page.getByRole("button", { name: "ورود" }).click();
  await expect(page.getByText("ایمیل را وارد کنید.")).toBeVisible();
  await shot(page, "login-validation", "errors");
  // A throw-away address, so no demo account is locked.
  const email = `nobody-${run}@example.com`;
  for (let i = 0; i < 6; i++) {
    await page.getByLabel("ایمیل").fill(email);
    await page.getByLabel("رمز عبور").fill("wrong-password-123");
    await page.getByRole("button", { name: "ورود" }).click();
    await expect(page.getByLabel("رمز عبور")).toHaveValue("");
    await expect(page.getByRole("button", { name: "ورود" })).toBeEnabled();
  }
  await expect(page.getByText("تلاش‌های ناموفق زیاد بود")).toBeVisible();
  await shot(page, "login-rate-limited", "errors");
  expect(new URL(page.url()).hostname).toBe("localhost");
});
