import path from "node:path";

import { expect, test, type Page } from "./fixtures";

const adminEmail = process.env.E2E_ADMIN_EMAIL ?? "";
const adminPassword = process.env.E2E_ADMIN_PASSWORD ?? "";
// Set where the API has a real model behind it (CI runs Ollama with a small local model).
const withModel = process.env.E2E_AI === "1";

test.skip(!adminEmail || !adminPassword, "E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD not set");
test.skip(!withModel, "E2E_AI not set: no model is configured for the API");
// A small local model on a CI runner can take a while per answer.
test.setTimeout(240_000);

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

async function openTenant(page: Page, name: string) {
  await page.getByRole("link", { name: new RegExp(name) }).click();
  await expect(page.getByRole("heading", { name })).toBeVisible();
  // The tutor takes voice questions: coming from sign-in, the page must have the workspace's own
  // Permissions-Policy, not the closed one of the page before it.
  const mic = await page.evaluate(() =>
    (document as unknown as { featurePolicy: { allowsFeature(f: string): boolean } }).featurePolicy.allowsFeature("microphone"),
  );
  expect(mic).toBe(true);
}

test("owner sets the AI policy and gets a draft, a student asks the tutor, usage counts both", async ({ page }, info) => {
  const slug = `ai-${info.project.name}-${Date.now()}`;
  const tenantName = `فضای ${slug}`;
  const ownerEmail = `${slug}-owner@school.example.com`;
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

  // Owner: a school and an adult student (born 1380, so no guardian consent is needed).
  await signIn(page, ownerEmail, password);
  await openTenant(page, tenantName);
  const schoolForm = page.getByRole("form", { name: "افزودن مدرسه" });
  await schoolForm.getByLabel("نام مدرسه").fill("هنرستان آزمایشی");
  await schoolForm.getByLabel("شناسه مدرسه (لاتین)").fill("main");
  await schoolForm.getByRole("button", { name: "افزودن مدرسه" }).click();
  await expect(page.getByRole("region", { name: "مدارس" }).getByRole("table")).toContainText("هنرستان آزمایشی");
  const memberForm = page.getByRole("form", { name: "افزودن عضو" });
  await memberForm.getByLabel("نام و نام خانوادگی").fill("هنرجوی آزمایشی");
  await memberForm.getByLabel("ایمیل عضو").fill(studentEmail);
  await memberForm.getByLabel("نقش").selectOption("student");
  await memberForm.getByLabel("مدرسه").selectOption({ label: "هنرستان آزمایشی" });
  await memberForm.getByLabel("رمز اولیه").fill(password);
  await memberForm.getByRole("button", { name: "افزودن عضو" }).click();
  await expect(memberForm.getByRole("status")).toContainText("هنرجوی آزمایشی");
  await page.getByRole("button", { name: "پروفایل هنرجوی آزمایشی" }).click();
  const profile = page.getByRole("form", { name: "پروفایل دانش‌آموز" });
  await profile.getByLabel("شماره دانش‌آموزی").fill(`${slug}-1`);
  await profile.getByLabel("تاریخ تولد (شمسی)").fill("1380/01/01");
  await profile.getByRole("button", { name: "ذخیره پروفایل دانش‌آموز" }).click();
  await expect(profile.getByRole("status")).toBeVisible();

  // The tutor is for students in a class, so the student joins one.
  const academicsCard = page.getByRole("region", { name: "ساختار آموزشی" });
  const yearForm = academicsCard.getByRole("form", { name: "افزودن سال تحصیلی" });
  await yearForm.getByLabel("نام سال تحصیلی").fill("۱۴۰۵-۱۴۰۶");
  await yearForm.getByLabel("تاریخ شروع (شمسی)").fill("۱۴۰۵/۰۷/۰۱");
  await yearForm.getByLabel("تاریخ پایان (شمسی)").fill("۱۴۰۶/۰۳/۳۱");
  await yearForm.getByRole("button", { name: "افزودن سال تحصیلی" }).click();
  const years = academicsCard.getByRole("region", { name: "سال‌های تحصیلی" });
  await years.getByRole("button", { name: "فعال‌سازی ۱۴۰۵-۱۴۰۶" }).click();
  await expect(years.getByRole("table")).toContainText("فعال");
  const gradeForm = academicsCard.getByRole("form", { name: "افزودن پایه" });
  await gradeForm.getByLabel("نام پایه").fill("دهم");
  await gradeForm.getByLabel("عدد پایه (۱ تا ۱۲)").fill("۱۰");
  await gradeForm.getByRole("button", { name: "افزودن پایه" }).click();
  await expect(academicsCard.getByRole("region", { name: "پایه‌ها" })).toContainText("دهم");
  const classForm = academicsCard.getByRole("form", { name: "افزودن کلاس" });
  const classes = academicsCard.getByRole("region", { name: "کلاس‌ها" });
  await classForm.getByLabel(/نام کلاس/).fill("دهم ۱");
  await classForm.getByLabel("پایه", { exact: true }).selectOption({ label: "دهم" });
  await classForm.getByLabel("ظرفیت").fill("۳۰");
  await classForm.getByRole("button", { name: "افزودن کلاس" }).click();
  await expect(classes.getByRole("table").first()).toContainText("دهم ۱");
  await classes.getByRole("button", { name: "فهرست دانش‌آموزان دهم ۱" }).click();
  const roster = classes.getByRole("region", { name: "دانش‌آموزان دهم ۱" });
  await roster.getByLabel("دانش‌آموز", { exact: true }).selectOption({ label: `هنرجوی آزمایشی (${studentEmail})` });
  await roster.getByRole("button", { name: "ثبت‌نام در کلاس" }).click();
  await expect(roster.getByRole("table")).toContainText("حاضر در کلاس");

  // AI settings: the server's local model is listed and in use; the policy saves.
  const settings = page.getByRole("region", { name: "تنظیمات هوش مصنوعی" });
  await expect(settings.getByRole("table", { name: "مدل‌ها" })).toContainText("سرور خود سازمان");
  await expect(settings.getByRole("table", { name: "مدل‌ها" })).toContainText("قابل استفاده");
  await settings.getByLabel(/سقف هزینه ماهانه/).fill("5");
  await settings.getByRole("button", { name: "ذخیره سیاست" }).click();
  await expect(settings.getByText("سیاست ذخیره شد.")).toBeVisible();

  // The teacher's assistant writes a summary in the background; it stays a draft.
  const assistant = page.getByRole("region", { name: "دستیار هوشمند معلم" });
  const request = assistant.getByRole("form", { name: "درخواست پیش‌نویس" });
  await request.getByLabel("نوع").selectOption("summary");
  await request.getByLabel("موضوع").fill("چرخه آب");
  await request
    .getByLabel("متن مرجع (اختیاری)")
    .fill("آب دریا با گرمای خورشید بخار می‌شود. بخار در آسمان سرد می‌شود و ابر می‌سازد. ابرها باران می‌بارند و آب به دریا برمی‌گردد.");
  await request.getByRole("button", { name: "بنویس" }).click();
  await expect(request.getByText(/درخواست ثبت شد/)).toBeVisible();
  const draft = assistant.getByRole("listitem").filter({ hasText: "چرخه آب" });
  // The worker picks the job up; the list looks again every few seconds by itself.
  await expect(draft.getByText(/^(آماده|ناموفق)$/)).toBeVisible({ timeout: 180_000 });
  if (await draft.getByText("ناموفق", { exact: true }).isVisible()) {
    // A very small model can write output that fails the checks; trying again is the way on.
    await draft.getByRole("button", { name: "تلاش دوباره" }).click();
    await expect(draft.getByText("در حال آماده‌سازی", { exact: true })).toBeVisible();
    await expect(draft.getByText(/^(آماده|ناموفق)$/)).toBeVisible({ timeout: 180_000 });
  }
  await expect(draft.getByText("آماده", { exact: true })).toBeVisible();
  await expect(draft.getByRole("button", { name: "کنار گذاشتن" })).toBeVisible();
  await signOut(page);

  // Student: the tutor answers in Persian and the answer can be rated.
  await signIn(page, studentEmail, password);
  await openTenant(page, tenantName);
  const tutor = page.getByRole("region", { name: "معلم هوشمند" });
  await tutor.getByLabel("چه کمکی می‌خواهید؟").selectOption("explain");
  await tutor.getByLabel("پرسش شما").fill("باران چگونه درست می‌شود؟");
  // REM-012: the server streams the answer (server-sent events) through the web tier.
  const streamed = page.waitForResponse((r) => r.url().endsWith("/ai/tutor/stream"), { timeout: 180_000 });
  await tutor.getByRole("button", { name: "بپرس" }).click();
  const stream = await streamed;
  expect(stream.status()).toBe(200);
  expect(stream.headers()["content-type"]).toContain("text/event-stream");
  const answer = tutor.getByRole("listitem").filter({ hasText: "معلم هوشمند" }).last();
  await expect(answer.getByRole("button", { name: "مفید بود" })).toBeVisible({ timeout: 180_000 });
  await answer.getByRole("button", { name: "مفید بود" }).click();
  await expect(answer.getByRole("button", { name: "مفید بود" })).toHaveAttribute("aria-pressed", "true");
  await expect(tutor.getByRole("navigation", { name: "گفتگوهای من" })).toContainText("باران چگونه درست می‌شود؟");
  if (process.env.E2E_MEDIA === "1") {
    // REM-007 with real engines on the server: Tesseract reads a photographed page into the
    // question, and eSpeak NG reads the answer aloud.
    await tutor.getByTestId("ocr-input").setInputFiles(path.join(import.meta.dirname, "fixtures", "ocr-page.png"));
    await expect(tutor.getByLabel("پرسش شما")).toHaveValue(/کتاب ریاضی مدرسه/, { timeout: 60_000 });
    const spoken = page.waitForResponse((r) => r.url().endsWith("/ai/speech") && r.request().method() === "POST");
    await answer.getByRole("button", { name: "شنیدن" }).click();
    const audio = await spoken;
    expect(audio.status()).toBe(200);
    expect(audio.headers()["content-type"]).toBe("audio/wav");
  }
  const width = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(width).toBeLessThanOrEqual(page.viewportSize()!.width);
  // The student sees no AI settings or teacher's assistant.
  await expect(page.getByRole("region", { name: "تنظیمات هوش مصنوعی" })).toHaveCount(0);
  await expect(page.getByRole("region", { name: "دستیار هوشمند معلم" })).toHaveCount(0);
  await signOut(page);

  // Owner: the usage report counts the tutor answer, with no question text in it.
  await signIn(page, ownerEmail, password);
  await openTenant(page, tenantName);
  const report = page.getByRole("region", { name: "تنظیمات هوش مصنوعی" }).getByRole("region", { name: "گزارش مصرف" });
  await expect(report.getByRole("table", { name: "مصرف روزانه" })).toContainText("معلم هوشمند");
  await expect(report).not.toContainText("باران چگونه درست می‌شود؟");
  await signOut(page);
});
