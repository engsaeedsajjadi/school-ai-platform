import { expect, test, type Page } from "@playwright/test";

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

test("weekly schedule with conflict detection, holidays, calendar and own timetables", async ({ page }, info) => {
  const slug = `pl-${info.project.name}-${Date.now()}`;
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

  // Structure: an active year, grade 10, one subject, two classes, one teacher in both.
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
  await subjectForm.getByLabel("نام درس").fill("ریاضی ۱");
  await subjectForm.getByLabel("شناسه درس (لاتین)").fill("math-10");
  await subjectForm.getByRole("button", { name: "افزودن درس" }).click();
  await expect(academicsCard.getByRole("region", { name: "دروس" })).toContainText("ریاضی ۱");
  const classForm = academicsCard.getByRole("form", { name: "افزودن کلاس" });
  const classes = academicsCard.getByRole("region", { name: "کلاس‌ها" });
  for (const name of ["دهم ۱", "دهم ۲"]) {
    await classForm.getByLabel(/نام کلاس/).fill(name);
    await classForm.getByLabel("پایه", { exact: true }).selectOption({ label: "دهم" });
    await classForm.getByLabel("ظرفیت").fill("۳۰");
    await classForm.getByRole("button", { name: "افزودن کلاس" }).click();
    await expect(classes.getByRole("table").first()).toContainText(name);
  }
  await classes.getByRole("button", { name: "فهرست دانش‌آموزان دهم ۱" }).click();
  const roster = classes.getByRole("region", { name: "دانش‌آموزان دهم ۱" });
  await roster.getByLabel("دانش‌آموز", { exact: true }).selectOption({ label: `دانش‌آموز آزمایشی (${student})` });
  await roster.getByRole("button", { name: "ثبت‌نام در کلاس" }).click();
  await expect(roster.getByRole("table")).toContainText("حاضر در کلاس");
  const assign = academicsCard.getByRole("form", { name: "تخصیص معلم" });
  const assignments = academicsCard.getByRole("region", { name: "تخصیص معلم به کلاس و درس" });
  for (const name of ["دهم ۱", "دهم ۲"]) {
    await assign.getByLabel("کلاس", { exact: true }).selectOption({ label: name });
    await assign.getByLabel("درس", { exact: true }).selectOption({ label: "ریاضی ۱" });
    await assign.getByLabel("معلم", { exact: true }).selectOption({ label: `معلم آزمایشی (${teacher})` });
    await assign.getByRole("button", { name: "تخصیص" }).click();
    await expect(assignments.getByRole("table")).toContainText(name);
  }

  // Planning: a weekly schedule; a clash for the same teacher is refused and explained.
  await page.reload();
  const planningCard = page.getByRole("region", { name: "برنامه‌ریزی آموزشی" });
  const weekly = planningCard.getByRole("region", { name: "برنامه هفتگی" });
  const create = weekly.getByRole("form", { name: "ساخت برنامه هفتگی" });
  await create.getByLabel("نام برنامه").fill("برنامه نیمسال اول");
  await create.getByRole("button", { name: "ساخت برنامه" }).click();
  await expect(weekly.getByRole("table")).toContainText("پیش‌نویس");
  const period = weekly.getByRole("form", { name: "افزودن زنگ" });
  const addPeriod = async (klass: string, day: string, start: string, end: string, room = "") => {
    await period.getByLabel("کلاس، درس و معلم").selectOption({ label: `${klass} – ریاضی ۱ – معلم آزمایشی` });
    await period.getByLabel("روز").selectOption({ label: day });
    await period.getByLabel("شروع").fill(start);
    await period.getByLabel("پایان").fill(end);
    await period.getByLabel("مکان (اختیاری)").fill(room);
    await period.getByRole("button", { name: "افزودن زنگ" }).click();
  };
  await addPeriod("دهم ۱", "شنبه", "۰۷:۳۰", "۰۸:۱۵", "کلاس ۱۰۱");
  await expect(weekly.getByRole("status").filter({ hasText: "زنگ به برنامه اضافه شد" })).toBeVisible();
  await addPeriod("دهم ۲", "شنبه", "08:00", "08:45");
  const clash = weekly.getByRole("alert").filter({ hasText: "تداخل دارد" });
  await expect(clash).toContainText("همان معلم");
  await expect(clash).toContainText("دهم ۱");
  await addPeriod("دهم ۲", "شنبه", "08:15", "09:00");
  await expect(weekly.getByRole("status").filter({ hasText: "زنگ به برنامه اضافه شد" })).toBeVisible();
  const saturday = weekly.getByRole("region", { name: "شنبه", exact: true });
  await expect(saturday.getByRole("listitem")).toHaveCount(2);
  await expect(saturday.getByRole("listitem").first()).toContainText("۰۷:۳۰");
  await weekly.getByRole("button", { name: "فعال‌سازی برنامه نیمسال اول" }).click();
  await expect(weekly.getByRole("button", { name: "بایگانی برنامه نیمسال اول" })).toBeVisible();

  // A school holiday, shown with its Jalali date; the calendar starts the week on Saturday.
  const holidays = planningCard.getByRole("region", { name: "تعطیلات" });
  const holidayForm = holidays.getByRole("form", { name: "ثبت تعطیلی" });
  await holidayForm.getByLabel("عنوان").fill("اردوی مدرسه");
  await holidayForm.getByLabel("از تاریخ (شمسی)").fill("۱۴۰۵/۰۹/۲۵");
  await holidayForm.getByRole("button", { name: "ثبت تعطیلی" }).click();
  await expect(holidays.getByRole("table")).toContainText("۲۵ آذر ۱۴۰۵");
  const calendar = planningCard.getByRole("region", { name: "تقویم مدرسه" });
  await expect(calendar.getByRole("columnheader").first()).toHaveText("شنبه");

  // Course with curriculum units in teaching order.
  const courses = planningCard.getByRole("region", { name: "دوره‌ها و سرفصل‌ها" });
  const courseForm = courses.getByRole("form", { name: "ساخت دوره" });
  await courseForm.getByLabel("درس", { exact: true }).selectOption({ label: "ریاضی ۱" });
  await courseForm.getByLabel("عنوان دوره").fill("ریاضی دهم");
  await courseForm.getByRole("button", { name: "ساخت دوره" }).click();
  const unitForm = courses.getByRole("form", { name: "افزودن سرفصل" });
  for (const title of ["مجموعه، الگو و دنباله", "مثلثات"]) {
    await unitForm.getByLabel("عنوان سرفصل").fill(title);
    await unitForm.getByRole("button", { name: "افزودن سرفصل" }).click();
    await expect(courses.getByRole("list", { name: "سرفصل‌ها به ترتیب تدریس" })).toContainText(title);
  }
  await courses.getByRole("button", { name: "بالا بردن مثلثات" }).click();
  await expect(courses.getByRole("list", { name: "سرفصل‌ها به ترتیب تدریس" }).getByRole("listitem").first()).toContainText("مثلثات");
  const pageWidth = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(pageWidth).toBeLessThanOrEqual(page.viewportSize()!.width);
  await signOut(page);

  // Teacher: both classes in their week; planning is read-only for them.
  await signIn(page, teacher, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  const mine = page.getByRole("region", { name: "برنامه هفتگی من" });
  await expect(mine.getByRole("region", { name: "شنبه", exact: true }).getByRole("listitem")).toHaveCount(2);
  await expect(page.getByRole("region", { name: "برنامه‌ریزی آموزشی" }).getByRole("form")).toHaveCount(0);
  await signOut(page);

  // Student: only their own class.
  await signIn(page, student, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  const studentWeek = page.getByRole("region", { name: "برنامه هفتگی من" }).getByRole("region", { name: "شنبه", exact: true });
  await expect(studentWeek.getByRole("listitem")).toHaveCount(1);
  await expect(studentWeek).toContainText("دهم ۱");
  await expect(page.getByRole("region", { name: "برنامه‌ریزی آموزشی" })).toHaveCount(0);
});
