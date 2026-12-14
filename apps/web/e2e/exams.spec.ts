import { expect, test, type Page } from "./fixtures";
import { fillJalaliDateTime } from "./jalali";

const adminEmail = process.env.E2E_ADMIN_EMAIL ?? "";
const adminPassword = process.env.E2E_ADMIN_PASSWORD ?? "";

test.skip(!adminEmail || !adminPassword, "E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD not set");
test.setTimeout(180_000);

// The API checks the first bytes of each file, not its name.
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

test("exam cycle: bank, build, publish, take with autosave, finish, grade an essay, change a score with a reason", async ({ page }, info) => {
  const slug = `ex-${info.project.name}-${Date.now()}`;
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

  // Teacher: a bank with an image question and three other kinds, then an exam built from it.
  await signIn(page, teacher, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  const card = page.getByRole("region", { name: "بانک سؤال و آزمون" });
  const bankForm = card.getByRole("form", { name: "بانک سؤال جدید" });
  await bankForm.getByLabel("نام بانک جدید").fill("علوم دهم");
  await bankForm.getByRole("button", { name: "ساخت بانک" }).click();
  await expect(card.getByRole("status").filter({ hasText: "بانک سؤال ساخته شد" })).toBeVisible();

  const q = card.getByRole("form", { name: "سؤال جدید", exact: true });
  const added = q.getByRole("status");
  await q.getByLabel("نوع سؤال").selectOption("image");
  await q.getByLabel("متن سؤال").fill("این شکل کدام حالت ماده است؟");
  await q.getByLabel(/^تصویر سؤال/).setInputFiles({ name: "halat.png", mimeType: "image/png", buffer: PNG });
  await expect(q).toContainText("بارگذاری شد: halat.png");
  await q.getByLabel("متن گزینه 1").fill("جامد");
  await q.getByLabel("متن گزینه 2").fill("مایع");
  await q.getByLabel("گزینه 1 درست است").check();
  await q.getByLabel("بارم").fill("۲");
  await q.getByRole("button", { name: "افزودن سؤال" }).click();
  await expect(added).toContainText("سؤال به بانک اضافه شد");

  await q.getByLabel("نوع سؤال").selectOption("true_false");
  await q.getByLabel("متن سؤال").fill("آب در صد درجه می‌جوشد.");
  await q.getByRole("radio", { name: "درست", exact: true }).check();
  await q.getByRole("button", { name: "افزودن سؤال" }).click();
  await expect(card.getByRole("table").filter({ hasText: "آب در صد درجه" })).toBeVisible();

  await q.getByLabel("نوع سؤال").selectOption("short_answer");
  await q.getByLabel("متن سؤال").fill("نماد شیمیایی آهن چیست؟");
  await q.getByLabel(/^پاسخ‌های پذیرفتنی/).fill("Fe");
  await q.getByRole("button", { name: "افزودن سؤال" }).click();
  await expect(card.getByRole("table").filter({ hasText: "نماد شیمیایی آهن" })).toBeVisible();

  await q.getByLabel("نوع سؤال").selectOption("essay");
  await q.getByLabel("متن سؤال").fill("چرا یخ روی آب شناور می‌ماند؟");
  await q.getByLabel("بارم").fill("5");
  await q.getByRole("button", { name: "افزودن سؤال" }).click();
  await expect(card.getByRole("table").filter({ hasText: "چرا یخ" })).toBeVisible();

  const examForm = card.getByRole("form", { name: "آزمون جدید", exact: true });
  await examForm.getByLabel("کلاس و درس").selectOption({ label: "دهم ۱ — علوم" });
  await examForm.getByLabel("عنوان آزمون").fill("آزمون فصل یک");
  await fillJalaliDateTime(examForm, "شروع", inDays(-1 / 144));
  await fillJalaliDateTime(examForm, "پایان", inDays(2));
  await examForm.getByLabel("نمایش نتیجه به دانش‌آموز").selectOption("after_submit");
  await examForm.getByRole("button", { name: "ساخت آزمون" }).click();
  const detail = card.getByRole("region", { name: "آزمون: آزمون فصل یک" });
  await expect(detail).toBeVisible();
  // Publishing needs questions.
  await detail.getByRole("button", { name: "انتشار" }).click();
  await expect(detail.getByRole("alert")).toBeVisible();
  for (const text of ["این شکل کدام", "آب در صد درجه", "نماد شیمیایی آهن", "چرا یخ"]) {
    await detail.getByRole("checkbox", { name: new RegExp(`انتخاب: ${text}`) }).check();
  }
  await detail.getByRole("button", { name: /افزودن ۴ سؤال انتخابی/ }).click();
  await expect(detail.getByRole("table", { name: "سؤال‌های آزمون" })).toContainText("چرا یخ");
  await detail.getByRole("button", { name: "انتشار" }).click();
  await expect(detail.getByRole("status").filter({ hasText: "آزمون منتشر شد" })).toBeVisible();
  await signOut(page);

  // Student: starts, answers (saved as they go), reloads without losing anything, finishes.
  await signIn(page, student, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  const my = page.getByRole("region", { name: "آزمون‌های من" });
  await my.getByRole("button", { name: "آزمون فصل یک" }).click();
  const mine = my.getByRole("region", { name: "آزمون فصل یک" });
  await mine.getByRole("button", { name: "شروع آزمون" }).click();
  const paper = mine.getByRole("region", { name: "برگه آزمون" });
  await expect(paper.getByRole("timer")).toBeVisible();
  await expect(paper.getByRole("img", { name: /تصویر سؤال/ })).toBeVisible();
  await paper.getByRole("radio", { name: "جامد" }).check();
  await paper.getByRole("radio", { name: "درست", exact: true }).check();
  await paper.locator("li", { hasText: "نماد شیمیایی آهن" }).getByRole("textbox").fill("fe");
  await paper.locator("li", { hasText: "چرا یخ" }).getByRole("textbox").fill("چون چگالی یخ از آب کمتر است.");
  await expect(paper).toContainText("همه پاسخ‌ها ذخیره شد", { timeout: 15_000 });

  await page.reload();
  await my.getByRole("button", { name: "آزمون فصل یک" }).click();
  await mine.getByRole("button", { name: "ادامه پاسخ" }).click();
  await expect(paper.getByRole("radio", { name: "جامد" })).toBeChecked();
  await expect(paper.locator("li", { hasText: "چرا یخ" }).getByRole("textbox")).toHaveValue("چون چگالی یخ از آب کمتر است.");
  await paper.getByRole("button", { name: "پایان آزمون" }).click();
  await paper.getByRole("button", { name: "بله، پایان آزمون" }).click();
  await expect(mine).toContainText("منتظر تصحیح");
  await expect(mine.getByRole("button", { name: "شروع آزمون" })).toHaveCount(0);
  await signOut(page);

  // Teacher: grades the essay, then changes an automatic score, which needs a reason.
  await signIn(page, teacher, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  await card.getByRole("button", { name: "آزمون فصل یک" }).click();
  await detail.getByRole("button", { name: "دانش‌آموز آزمایشی" }).click();
  const grade = detail.getByRole("form", { name: "تصحیح دانش‌آموز آزمایشی" });
  await expect(grade).toContainText("چگالی یخ از آب کمتر");
  await grade.locator("li", { hasText: "چرا یخ" }).getByLabel("نمره").fill("۴");
  await grade.locator("li", { hasText: "چرا یخ" }).getByLabel("بازخورد (اختیاری)").fill("خوب؛ به پیوند هیدروژنی هم اشاره کن");
  await grade.getByRole("button", { name: "ذخیره تصحیح" }).click();
  await expect(detail.getByRole("table", { name: "پاسخ‌نامه‌ها" })).toContainText("۱۰.۰۰ / ۱۱.۰۰");
  const regrade = detail.getByRole("form", { name: "تصحیح دانش‌آموز آزمایشی" });
  await regrade.locator("li", { hasText: "نماد شیمیایی آهن" }).getByLabel("نمره").fill("0.5");
  await regrade.getByRole("button", { name: "ذخیره تصحیح" }).click();
  await expect(regrade).toContainText("دلیل تغییر نمره را بنویسید");
  await regrade.getByLabel(/^دلیل تغییر نمره/).fill("حروف بزرگ و کوچک نماد رعایت نشده");
  await regrade.getByRole("button", { name: "ذخیره تصحیح" }).click();
  await expect(detail.getByRole("table", { name: "پاسخ‌نامه‌ها" })).toContainText("۸.۵۰");
  await detail.getByRole("form", { name: "تصحیح دانش‌آموز آزمایشی" }).getByRole("button", { name: "تاریخچه تغییر نمره" }).click();
  await expect(detail.getByRole("table", { name: "تاریخچه تغییر نمره" })).toContainText("حروف بزرگ و کوچک");
  await expect(detail.getByRole("table", { name: "تحلیل سؤال‌ها" })).toBeVisible();
  await signOut(page);

  // Student: the score is shown once graded (policy: after each student finishes).
  await signIn(page, student, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  await expect(my.getByRole("table")).toContainText("۸.۵۰");
  await my.getByRole("button", { name: "آزمون فصل یک" }).click();
  await expect(mine).toContainText("نمره شما: ۸.۵۰ از ۱۱.۰۰");
});
