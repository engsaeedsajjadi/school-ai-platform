import { expect, test, type Page } from "./fixtures";
import { fillJalaliDateTime } from "./jalali";

const adminEmail = process.env.E2E_ADMIN_EMAIL ?? "";
const adminPassword = process.env.E2E_ADMIN_PASSWORD ?? "";

test.skip(!adminEmail || !adminPassword, "E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD not set");
test.setTimeout(180_000);

// The API checks the first bytes of each file, not its name.
const PDF = Buffer.from("%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n" + "x".repeat(2048));
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4z8AAAAMBAQDJ/pLvAAAAAElFTkSuQmCC", "base64");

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

/** A datetime-local value some days from now, in the browser's own time zone. */
function inDays(days: number): string {
  const d = new Date(Date.now() + days * 86_400_000);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

test("assignment cycle: set, send, return, resend, grade with a rubric, change with a reason", async ({ page }, info) => {
  const slug = `hw-${info.project.name}-${Date.now()}`;
  const owner = `${slug}-owner@school.example.com`;
  const teacher = `${slug}-teacher@school.example.com`;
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

  // Owner: a school, a class with one student, a subject and its teacher.
  await signIn(page, owner, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  const schoolForm = page.getByRole("form", { name: "افزودن مدرسه" });
  await schoolForm.getByLabel("نام مدرسه").fill("دبیرستان آزمایشی");
  await schoolForm.getByLabel("شناسه مدرسه (لاتین)").fill("main");
  await schoolForm.getByRole("button", { name: "افزودن مدرسه" }).click();
  await expect(page.getByRole("region", { name: "مدارس" }).getByRole("table")).toContainText("دبیرستان آزمایشی");
  await addMember(page, "معلم آزمایشی", teacher, "teacher", password);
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
  const subjectForm = academicsCard.getByRole("form", { name: "افزودن درس" });
  await subjectForm.getByLabel("نام درس").fill("علوم");
  await subjectForm.getByLabel("شناسه درس (لاتین)").fill("sci-10");
  await subjectForm.getByRole("button", { name: "افزودن درس" }).click();
  await expect(academicsCard.getByRole("region", { name: "دروس" })).toContainText("علوم");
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
  const assign = academicsCard.getByRole("form", { name: "تخصیص معلم" });
  await assign.getByLabel("کلاس", { exact: true }).selectOption({ label: "دهم ۱" });
  await assign.getByLabel("درس", { exact: true }).selectOption({ label: "علوم" });
  await assign.getByLabel("معلم", { exact: true }).selectOption({ label: `معلم آزمایشی (${teacher})` });
  await assign.getByRole("button", { name: "تخصیص" }).click();
  await expect(academicsCard.getByRole("region", { name: "تخصیص معلم به کلاس و درس" }).getByRole("table")).toContainText("معلم آزمایشی");
  await signOut(page);

  // Teacher: a rubric, then an assignment that uses it, with a file and a private note.
  await signIn(page, teacher, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  const hw = page.getByRole("region", { name: "تکالیف و نمره‌ها" });
  const rubricForm = hw.getByRole("form", { name: "روبریک جدید" });
  await rubricForm.getByLabel("عنوان روبریک").fill("روبریک گزارش");
  await rubricForm.getByLabel("معیار ۱").fill("محتوا");
  await rubricForm.getByLabel("امتیاز").first().fill("۱۵");
  await rubricForm.getByRole("button", { name: "معیار دیگر" }).click();
  await rubricForm.getByLabel("معیار ۲").fill("نگارش");
  await rubricForm.getByLabel("امتیاز").nth(1).fill("5");
  await rubricForm.getByRole("button", { name: "ساخت روبریک" }).click();
  await expect(rubricForm.getByRole("status")).toContainText("روبریک ساخته شد");

  const form = hw.getByRole("form", { name: "تکلیف جدید" });
  await form.getByLabel("کلاس و درس").selectOption({ label: "دهم ۱ — علوم" });
  await form.getByLabel("عنوان تکلیف").fill("گزارش آزمایش");
  await form.getByLabel("شرح تکلیف").fill("گزارش آزمایش چگالی را بنویسید.");
  await fillJalaliDateTime(form, "مهلت تحویل", inDays(2));
  await form.getByLabel("روبریک (اختیاری)").selectOption({ label: "روبریک گزارش (۲۰.۰۰)" });
  await form.getByRole("checkbox", { name: "دانش‌آموز آزمایشی" }).check();
  await form.getByLabel("توضیح ویژه برای دانش‌آموز آزمایشی").fill("جدول اندازه‌گیری را فراموش نکن");
  await form.getByRole("button", { name: "ساخت تکلیف" }).click();
  const detail = hw.getByRole("region", { name: "جزئیات «گزارش آزمایش»" });
  await expect(detail).toBeVisible();
  await detail.getByLabel("فایل پیوست").setInputFiles({ name: "rahnama.pdf", mimeType: "application/pdf", buffer: PDF });
  await detail.getByRole("button", { name: "افزودن پیوست" }).click();
  await expect(detail.getByRole("status")).toContainText("پیوست اضافه شد");
  await detail.getByRole("button", { name: "انتشار" }).click();
  await expect(detail.getByRole("status")).toContainText("منتشر شد");
  await expect(detail.getByRole("table")).toContainText("ارسال نشده");
  await signOut(page);

  // Student: sees the work, the note and the file; sends text and a photo of handwriting.
  await signIn(page, student, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  const my = page.getByRole("region", { name: "تکالیف من" });
  await my.getByRole("button", { name: "گزارش آزمایش" }).click();
  const mine = my.getByRole("region", { name: "گزارش آزمایش" });
  await expect(mine).toContainText("جدول اندازه‌گیری را فراموش نکن");
  await expect(mine.getByRole("button", { name: "باز کردن rahnama.pdf" })).toBeVisible();
  await expect(mine).toContainText("محتوا");
  await mine.getByLabel("متن پاسخ").fill("چگالی آب یک گرم بر سانتی‌متر مکعب است.");
  await mine.getByLabel(/^فایل‌ها/).setInputFiles({ name: "dastnevis.png", mimeType: "image/png", buffer: PNG });
  await mine.getByRole("button", { name: "ارسال", exact: true }).click();
  await expect(mine.getByRole("status")).toContainText("کار شما ارسال شد");
  await expect(mine).toContainText("نسخه ۱");
  await expect(mine.getByRole("button", { name: "باز کردن dastnevis.png" })).toBeVisible();
  // The file opens through a short-lived link.
  const popup = page.waitForEvent("popup");
  await mine.getByRole("button", { name: "باز کردن dastnevis.png" }).click();
  const filePage = await popup;
  await filePage.waitForLoadState();
  expect(filePage.url()).toContain("/api/v1/files/");
  await filePage.close();
  await signOut(page);

  // Teacher: returns it for correction.
  await signIn(page, teacher, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  await hw.getByRole("button", { name: "گزارش آزمایش" }).click();
  await detail.getByRole("button", { name: "دانش‌آموز آزمایشی" }).click();
  const work = detail.getByRole("region", { name: "کار دانش‌آموز آزمایشی" });
  await expect(work).toContainText("چگالی آب");
  await work.getByLabel("چه چیزی اصلاح شود").fill("نتیجه‌گیری را اضافه کن");
  await work.getByRole("button", { name: "برگرداندن" }).click();
  // Once returned, the form gives way to the note the student will see.
  await expect(work).toContainText("یادداشت برگشت: نتیجه‌گیری را اضافه کن");
  await expect(work.getByRole("button", { name: "برگرداندن" })).toHaveCount(0);
  await signOut(page);

  // Student: sees why, and sends a second version.
  await signIn(page, student, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  await expect(my.getByRole("table")).toContainText("برگشت برای اصلاح");
  await my.getByRole("button", { name: "گزارش آزمایش" }).click();
  await expect(mine).toContainText("نتیجه‌گیری را اضافه کن");
  await mine.getByLabel("متن پاسخ").fill("نتیجه‌گیری: چگالی به جنس ماده بستگی دارد.");
  await mine.getByRole("button", { name: "ارسال", exact: true }).click();
  await expect(mine.getByRole("status")).toContainText("کار شما ارسال شد");
  await expect(mine).toContainText("نسخه ۲");
  await signOut(page);

  // Teacher: grades with the rubric, then changes the grade, which needs a reason.
  await signIn(page, teacher, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  await hw.getByRole("button", { name: "گزارش آزمایش" }).click();
  await detail.getByRole("button", { name: "دانش‌آموز آزمایشی" }).click();
  await expect(work).toContainText("نسخه ۲");
  await work.getByLabel("محتوا (از ۱۵.۰۰)").fill("۱۲");
  await work.getByLabel("نگارش (از ۵.۰۰)").fill("۴");
  await work.getByLabel("بازخورد برای دانش‌آموز").fill("گزارش خوبی بود.");
  await work.getByRole("button", { name: "ثبت نمره" }).click();
  await expect(work.getByRole("status")).toContainText("نمره ثبت شد");
  await expect(detail.getByRole("table")).toContainText("۱۶.۰۰");
  await work.getByLabel("محتوا (از ۱۵.۰۰)").fill("۱۳/۵");
  await work.getByRole("button", { name: "ثبت نمره" }).click();
  await expect(work.getByRole("alert")).toContainText("دلیل تغییر نمره");
  await work.getByLabel("دلیل تغییر نمره").fill("بازبینی جدول");
  await work.getByRole("button", { name: "ثبت نمره" }).click();
  await expect(work.getByRole("status")).toContainText("نمره ثبت شد");
  await expect(work.getByRole("region", { name: "تاریخچه نمره" })).toContainText("بازبینی جدول");
  await signOut(page);

  // Student: sees the grade, the points per criterion and the feedback; sending is closed.
  await signIn(page, student, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  await expect(my.getByRole("table")).toContainText("۱۷.۵۰ / ۲۰.۰۰");
  await my.getByRole("button", { name: "گزارش آزمایش" }).click();
  await expect(mine).toContainText("گزارش خوبی بود.");
  await expect(mine).toContainText("این کار نمره گرفته است");
  await expect(mine.getByLabel("متن پاسخ")).toHaveCount(0);
});
