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

test("school year, class, enrollment and teacher assignment end to end", async ({ page }, info) => {
  const slug = `ac-${info.project.name}-${Date.now()}`;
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

  await signIn(page, owner, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  const schoolForm = page.getByRole("form", { name: "افزودن مدرسه" });
  await schoolForm.getByLabel("نام مدرسه").fill("دبیرستان آزمایشی");
  await schoolForm.getByLabel("شناسه مدرسه (لاتین)").fill("main");
  await schoolForm.getByRole("button", { name: "افزودن مدرسه" }).click();
  await expect(page.getByRole("region", { name: "مدارس" }).getByRole("table")).toContainText("دبیرستان آزمایشی");
  await addMember(page, "معلم آزمایشی", teacher, "teacher", password);
  await addMember(page, "دانش‌آموز آزمایشی", student, "student", password);

  // Academic year typed in Jalali with Persian digits, then activated.
  const academicsCard = page.getByRole("region", { name: "ساختار آموزشی" });
  const yearForm = academicsCard.getByRole("form", { name: "افزودن سال تحصیلی" });
  await yearForm.getByLabel("نام سال تحصیلی").fill("۱۴۰۵-۱۴۰۶");
  await yearForm.getByLabel("تاریخ شروع (شمسی)").fill("۱۴۰۵/۰۷/۰۱");
  await yearForm.getByLabel("تاریخ پایان (شمسی)").fill("۱۴۰۶/۰۳/۳۱");
  await yearForm.getByRole("button", { name: "افزودن سال تحصیلی" }).click();
  const years = academicsCard.getByRole("region", { name: "سال‌های تحصیلی" });
  await expect(years.getByRole("table")).toContainText("۱ مهر ۱۴۰۵");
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
  await classForm.getByLabel(/نام کلاس/).fill("دهم ۱");
  await classForm.getByLabel("پایه", { exact: true }).selectOption({ label: "دهم" });
  await classForm.getByLabel("ظرفیت").fill("۲");
  await classForm.getByRole("button", { name: "افزودن کلاس" }).click();
  const classes = academicsCard.getByRole("region", { name: "کلاس‌ها" });
  await expect(classes.getByRole("table")).toContainText("۰ از ۲");

  // Enroll the student.
  await classes.getByRole("button", { name: "فهرست دانش‌آموزان دهم ۱" }).click();
  const roster = classes.getByRole("region", { name: "دانش‌آموزان دهم ۱" });
  await roster.getByLabel("دانش‌آموز", { exact: true }).selectOption({ label: `دانش‌آموز آزمایشی (${student})` });
  await roster.getByRole("button", { name: "ثبت‌نام در کلاس" }).click();
  await expect(roster.getByRole("table")).toContainText("حاضر در کلاس");
  await expect(classes.getByRole("table").first()).toContainText("۱ از ۲");

  // Assign the teacher.
  const assign = academicsCard.getByRole("form", { name: "تخصیص معلم" });
  await assign.getByLabel("کلاس", { exact: true }).selectOption({ label: "دهم ۱" });
  await assign.getByLabel("درس", { exact: true }).selectOption({ label: "ریاضی ۱" });
  await assign.getByLabel("معلم", { exact: true }).selectOption({ label: `معلم آزمایشی (${teacher})` });
  await assign.getByRole("button", { name: "تخصیص" }).click();
  await expect(academicsCard.getByRole("region", { name: "تخصیص معلم به کلاس و درس" }).getByRole("table")).toContainText(
    "معلم آزمایشی",
  );
  // Long names in pickers must not widen the page: on a phone that zooms the page out.
  const pageWidth = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(pageWidth).toBeLessThanOrEqual(page.viewportSize()!.width);
  await signOut(page);

  // Teacher: sees the class in "my classes" and its roster, but cannot change the structure.
  await signIn(page, teacher, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  await expect(page.getByRole("region", { name: "کلاس‌های من" })).toContainText("ریاضی ۱");
  const tCard = page.getByRole("region", { name: "ساختار آموزشی" });
  await expect(tCard.getByRole("form")).toHaveCount(0);
  await tCard.getByRole("button", { name: "فهرست دانش‌آموزان دهم ۱" }).click();
  await expect(tCard.getByRole("region", { name: "دانش‌آموزان دهم ۱" }).getByRole("table")).toContainText(
    "دانش‌آموز آزمایشی",
  );
  await signOut(page);

  // Student: sees only their own class, no academic administration.
  await signIn(page, student, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  await expect(page.getByRole("region", { name: "کلاس‌های من" })).toContainText("دهم ۱");
  await expect(page.getByRole("region", { name: "ساختار آموزشی" })).toHaveCount(0);
});
