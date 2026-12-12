import { expect, test, type Page } from "./fixtures";

const adminEmail = process.env.E2E_ADMIN_EMAIL ?? "";
const adminPassword = process.env.E2E_ADMIN_PASSWORD ?? "";

test.skip(!adminEmail || !adminPassword, "E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD not set");
test.setTimeout(120_000);

// A tiny, valid-looking PDF: the API checks the first bytes, not the name.
const PDF = Buffer.from("%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n" + "x".repeat(2048));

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

async function addMember(page: Page, name: string, email: string, role: string, password: string) {
  const form = page.getByRole("form", { name: "افزودن عضو" });
  await form.getByLabel("نام و نام خانوادگی").fill(name);
  await form.getByLabel("ایمیل عضو").fill(email);
  await form.getByLabel("نقش").selectOption(role);
  await form.getByLabel("مدرسه").selectOption({ label: "دبیرستان آزمایشی" });
  await form.getByLabel("رمز اولیه").fill(password);
  await form.getByRole("button", { name: "افزودن عضو" }).click();
  await expect(form.getByRole("status")).toContainText(name);
}

/** Wait until the service worker controls the page and has cached the offline page. */
async function serviceWorkerReady(page: Page) {
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready;
  });
  await page.reload();
  await expect.poll(() => page.evaluate(() => navigator.serviceWorker.controller !== null)).toBe(true);
  await expect.poll(() => page.evaluate(async () => (await caches.match("/learn")) !== undefined)).toBe(true);
}

test("content is published, kept offline, used without network and synced back", async ({ page, browser }, info) => {
  const slug = `lm-${info.project.name}-${Date.now()}`;
  const owner = `${slug}-owner@school.example.com`;
  const student = `${slug}-student@school.example.com`;
  const password = "e2e-member-password-123";

  await signIn(page, adminEmail, adminPassword);
  const boot = page.getByRole("form", { name: "ایجاد مستأجر" });
  await boot.getByLabel("نام سازمان").fill("سازمان آزمایشی");
  await boot.getByLabel("نام مدرسه / مستأجر").fill(`فضای ${slug}`);
  await boot.getByLabel("شناسه یکتا (لاتین)").fill(slug);
  await boot.getByLabel("نام مالک").fill("مالک آزمایشی");
  await boot.getByLabel("ایمیل مالک").fill(owner);
  await boot.getByLabel("رمز اولیه مالک").fill(password);
  await boot.getByRole("button", { name: "ایجاد مستأجر" }).click();
  await expect(page.getByRole("status").filter({ hasText: "ساخته شد" })).toBeVisible();
  await signOut(page);

  // A school with one class and a student in it.
  await signIn(page, owner, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  const schoolForm = page.getByRole("form", { name: "افزودن مدرسه" });
  await schoolForm.getByLabel("نام مدرسه").fill("دبیرستان آزمایشی");
  await schoolForm.getByLabel("شناسه مدرسه (لاتین)").fill("main");
  await schoolForm.getByRole("button", { name: "افزودن مدرسه" }).click();
  await expect(page.getByRole("region", { name: "مدارس" }).getByRole("table")).toContainText("دبیرستان آزمایشی");
  await addMember(page, "دانش‌آموز آزمایشی", student, "student", password);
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
  await roster.getByLabel("دانش‌آموز", { exact: true }).selectOption({ label: `دانش‌آموز آزمایشی (${student})` });
  await roster.getByRole("button", { name: "ثبت‌نام در کلاس" }).click();
  await expect(roster.getByRole("table")).toContainText("حاضر در کلاس");

  // Content: a lesson, and a PDF with an uploaded file; both published to the class.
  await page.reload();
  const contentCard = page.getByRole("region", { name: "محتوای آموزشی" });
  const newContent = contentCard.getByRole("region", { name: "محتوای جدید" });
  await newContent.getByLabel("نوع").selectOption({ label: "درسنامه" });
  await newContent.getByLabel("عنوان").fill("درسنامه معادله");
  await newContent.getByLabel("متن درسنامه").fill("معادله یعنی تساوی دو عبارت.");
  await newContent.getByRole("checkbox", { name: "دهم ۱" }).check();
  await newContent.getByRole("button", { name: "ساخت محتوا" }).click();
  await expect(newContent.getByRole("status")).toContainText("ساخته شد");
  const lessonDetail = contentCard.getByRole("region", { name: "جزئیات «درسنامه معادله»" });
  await lessonDetail.getByRole("button", { name: "انتشار" }).click();
  await expect(lessonDetail.getByRole("status")).toContainText("منتشر شد");

  await newContent.getByLabel("نوع").selectOption({ label: "PDF" });
  await newContent.getByLabel("عنوان").fill("جزوه معادله");
  await newContent.getByRole("checkbox", { name: "دهم ۱" }).check();
  await newContent.getByRole("button", { name: "ساخت محتوا" }).click();
  const pdfDetail = contentCard.getByRole("region", { name: "جزئیات «جزوه معادله»" });
  await pdfDetail.getByLabel("فایل", { exact: true }).setInputFiles({ name: "jozve.pdf", mimeType: "application/pdf", buffer: PDF });
  await pdfDetail.getByRole("button", { name: "بارگذاری فایل" }).click();
  await expect(pdfDetail.getByRole("status")).toContainText("نسخه ۱ بارگذاری شد");
  // A file that is not what it claims is refused.
  await pdfDetail.getByLabel("فایل", { exact: true }).setInputFiles({ name: "evil.pdf", mimeType: "application/pdf", buffer: Buffer.from("<html><script>alert(1)</script></html>") });
  await pdfDetail.getByRole("button", { name: "بارگذاری فایل" }).click();
  await expect(pdfDetail.getByRole("alert")).toContainText("نوع این فایل");
  await pdfDetail.getByRole("button", { name: "انتشار" }).click();
  await expect(pdfDetail.getByRole("status")).toContainText("منتشر شد");
  await signOut(page);

  // The student opens their library and keeps the PDF for offline use.
  const context = page.context();
  await signIn(page, student, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  await page.getByRole("link", { name: "رفتن به یادگیری من" }).click();
  // The space dashboard also has "یادگیری من" and "مسیر یادگیری من" headings,
  // so wait for the learning page itself before going on.
  await expect(page).toHaveURL(/\/learn(\?|$)/);
  await expect(page.getByRole("heading", { level: 1, name: "یادگیری من", exact: true })).toBeVisible();
  await serviceWorkerReady(page);
  const library = page.getByRole("region", { name: "محتوای آموزشی من" });
  await expect(library.getByRole("button", { name: "درسنامه معادله" })).toBeVisible();
  await library.getByRole("button", { name: "ذخیره جزوه معادله برای آفلاین" }).click();
  await expect(library.getByText("ذخیره‌شده برای آفلاین")).toBeVisible();

  // Offline: the page still opens, the lesson and the kept file are there, activity queues.
  await context.setOffline(true);
  await page.reload();
  await expect(page.getByText("حالت آفلاین")).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: "همه تغییرها ارسال شده‌اند" })).toBeVisible();
  await library.getByRole("button", { name: "درسنامه معادله" }).click();
  await expect(page.getByText("معادله یعنی تساوی دو عبارت.")).toBeVisible();
  await page.getByRole("button", { name: "علامت‌گذاری به‌عنوان تمام‌شده" }).click();
  await page.getByLabel("یادداشت من").fill("یادداشت دستگاه اول");
  await page.getByRole("button", { name: "ذخیره یادداشت" }).click();
  await expect(page.getByText("روی این دستگاه ذخیره شد")).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: "تغییر در انتظار ارسال" })).toBeVisible();
  await library.getByRole("button", { name: "جزوه معادله", exact: true }).click();
  const fileLink = page.getByRole("link", { name: "باز کردن فایل جزوه معادله" });
  const href = await fileLink.getAttribute("href");
  expect(href).toMatch(/^\/offline-files\//);
  const served = await page.evaluate(async (url) => {
    const res = await fetch(url!, { headers: { Range: "bytes=0-4" } });
    return { status: res.status, text: await res.text() };
  }, href);
  expect(served).toEqual({ status: 206, text: "%PDF-" });

  // Meanwhile the same student edits the same note on a second device, online.
  const other = await browser.newContext({ locale: "fa-IR", timezoneId: "Asia/Tehran" });
  const second = await other.newPage();
  await signIn(second, student, password);
  await second.goto("/learn");
  await second.getByRole("region", { name: "محتوای آموزشی من" }).getByRole("button", { name: "درسنامه معادله" }).click();
  await second.getByLabel("یادداشت من").fill("یادداشت دستگاه دوم");
  await second.getByRole("button", { name: "ذخیره یادداشت" }).click();
  await expect(second.getByRole("status").filter({ hasText: "همه تغییرها ارسال شده‌اند" })).toBeVisible();
  await other.close();

  // Back online: the queue goes out; progress merges, the note edit is a conflict to resolve.
  await context.setOffline(false);
  await expect(page.getByRole("status").filter({ hasText: "همه تغییرها ارسال شده‌اند" })).toBeVisible({ timeout: 20_000 });
  const conflict = page.getByRole("alert").filter({ hasText: "در دستگاه دیگری هم تغییر کرده است" });
  await expect(conflict).toContainText("یادداشت دستگاه دوم");
  await expect(conflict).toContainText("یادداشت دستگاه اول");
  await conflict.getByRole("button", { name: "جایگزینی با نسخه این دستگاه" }).click();
  await expect(conflict).toBeHidden();
  await expect(page.getByRole("status").filter({ hasText: "همه تغییرها ارسال شده‌اند" })).toBeVisible({ timeout: 20_000 });
  await expect(page.getByLabel("پیشرفت درسنامه معادله")).toContainText("تمام‌شده");

  // Signing out removes the device's copy.
  await page.goto("/");
  await signOut(page);
  const left = await page.evaluate(async () => (await indexedDB.databases()).map((d) => d.name));
  expect(left).not.toContain("school-offline");
});
