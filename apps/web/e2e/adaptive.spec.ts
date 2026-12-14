import { expect, test, type Page } from "./fixtures";
import { fillJalaliDateTime } from "./jalali";

const adminEmail = process.env.E2E_ADMIN_EMAIL ?? "";
const adminPassword = process.env.E2E_ADMIN_PASSWORD ?? "";

test.skip(!adminEmail || !adminPassword, "E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD not set");
test.setTimeout(180_000);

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

test("adaptive learning: a weak unit becomes a suggestion, the teacher corrects the engine, no label reaches the learner", async ({ page }, info) => {
  const slug = `al-${info.project.name}-${Date.now()}`;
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

  // Owner: a course of two units in teaching order; «فشار» needs «چگالی». The planning
  // card reads the school's subjects when it loads.
  await page.reload();
  const planningCard = page.getByRole("region", { name: "برنامه‌ریزی آموزشی" });
  const courses = planningCard.getByRole("region", { name: "دوره‌ها و سرفصل‌ها" });
  const courseForm = courses.getByRole("form", { name: "ساخت دوره" });
  await courseForm.getByLabel("درس", { exact: true }).selectOption({ label: "علوم" });
  await courseForm.getByLabel("عنوان دوره").fill("علوم دهم");
  await courseForm.getByRole("button", { name: "ساخت دوره" }).click();
  const unitForm = courses.getByRole("form", { name: "افزودن سرفصل" });
  const unitList = courses.getByRole("list", { name: "سرفصل‌ها به ترتیب تدریس" });
  for (const title of ["چگالی", "فشار"]) {
    await unitForm.getByLabel("عنوان سرفصل").fill(title);
    await unitForm.getByRole("button", { name: "افزودن سرفصل" }).click();
    await expect(unitList).toContainText(title);
  }
  await courses.getByRole("button", { name: "پیش‌نیازهای فشار" }).click();
  const prereq = courses.getByRole("group", { name: "پیش‌نیازهای «فشار»" });
  await prereq.getByRole("checkbox", { name: "چگالی" }).check();
  await prereq.getByRole("button", { name: "ذخیره پیش‌نیازها" }).click();
  await expect(prereq).toContainText("پیش‌نیازها ذخیره شد");
  await signOut(page);

  // Teacher: an assignment on «چگالی».
  await signIn(page, teacher, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  const hw = page.getByRole("region", { name: "تکالیف و نمره‌ها" });
  const form = hw.getByRole("form", { name: "تکلیف جدید" });
  await form.getByLabel("کلاس و درس").selectOption({ label: "دهم ۱ — علوم" });
  await form.getByLabel("عنوان تکلیف").fill("تمرین چگالی");
  await form.getByLabel("شرح تکلیف").fill("چگالی سه جسم را حساب کنید.");
  await fillJalaliDateTime(form, "مهلت تحویل", inDays(2));
  await form.getByLabel("سرفصل (برای یادگیری تطبیقی)").selectOption({ label: "علوم دهم · چگالی" });
  await form.getByRole("button", { name: "ساخت تکلیف" }).click();
  const detail = hw.getByRole("region", { name: "جزئیات «تمرین چگالی»" });
  await detail.getByRole("button", { name: "انتشار" }).click();
  await expect(detail.getByRole("status")).toContainText("منتشر شد");
  await signOut(page);

  // Student: sends the work. Their learning path has nothing to judge yet.
  await signIn(page, student, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  const path = page.getByRole("region", { name: "مسیر یادگیری من" });
  await expect(path).toContainText("علوم دهم");
  await expect(path.getByRole("meter")).toHaveCount(0);
  const my = page.getByRole("region", { name: "تکالیف من" });
  await my.getByRole("button", { name: "تمرین چگالی" }).click();
  const mine = my.getByRole("region", { name: "تمرین چگالی" });
  await mine.getByLabel("متن پاسخ").fill("چگالی برابر جرم تقسیم بر حجم است.");
  await mine.getByRole("button", { name: "ارسال", exact: true }).click();
  await expect(mine.getByRole("status")).toContainText("کار شما ارسال شد");
  await signOut(page);

  // Teacher: a low grade.
  await signIn(page, teacher, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  await hw.getByRole("button", { name: "تمرین چگالی" }).click();
  await detail.getByRole("button", { name: "دانش‌آموز آزمایشی" }).click();
  const work = detail.getByRole("region", { name: "کار دانش‌آموز آزمایشی" });
  await work.getByLabel(/^نمره \(از/).fill("۲");
  await work.getByRole("button", { name: "ثبت نمره" }).click();
  await expect(work.getByRole("status")).toContainText("نمره ثبت شد");

  // The grade reaches the worker, which rebuilds the learner's picture. The learner already
  // has one open suggestion (start the course) from opening their path, so the open count
  // alone does not show that the grade was taken in: wait for the unit to become hard.
  const insights = page.getByRole("region", { name: "یادگیری تطبیقی کلاس‌ها" });
  await expect(async () => {
    await page.reload();
    await expect(insights.getByRole("table", { name: "سرفصل‌های دشوار" })).toContainText("چگالی", { timeout: 2_000 });
  }).toPass({ timeout: 60_000 });
  await expect(insights.getByRole("table").filter({ hasText: "دانش‌آموز آزمایشی" })).toContainText("۱");
  const row = insights.getByRole("row").filter({ hasText: "دانش‌آموز آزمایشی" });
  await row.getByRole("button", { name: "جزئیات" }).click();
  const learner = insights.getByRole("region", { name: "جزئیات دانش‌آموز" });
  await expect(learner).toContainText("تمرین جبرانی");
  // The teacher's judgement needs a reason, and stands over the engine's.
  const judge = learner.getByRole("form", { name: "نظر معلم درباره نیاز" });
  await judge.getByLabel("نظر شما").selectOption({ label: "نیاز به حمایت" });
  await judge.getByLabel("دلیل (برای ثبت نظر لازم است)").fill("در کلاس هم در این مبحث سؤال دارد");
  await judge.getByRole("button", { name: "ثبت نظر" }).click();
  await expect(row).toContainText("نیاز به حمایت");
  await signOut(page);

  // Student: a plain suggestion with the unit, and no word about any need.
  await signIn(page, student, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  await expect(path).toContainText("تمرین جبرانی");
  await expect(path).toContainText("نتیجه کارهای این سرفصل هنوز پایین است.");
  await expect(path.getByRole("meter", { name: "تسلط چگالی" })).toBeVisible();
  await expect(path).not.toContainText("نیاز به حمایت");
  await expect(path).not.toContainText("زیر نظر");
  const pageWidth = await page.evaluate(() => document.documentElement.scrollWidth);
  const viewport = page.viewportSize()?.width ?? 0;
  expect(pageWidth).toBeLessThanOrEqual(viewport + 1);
});
