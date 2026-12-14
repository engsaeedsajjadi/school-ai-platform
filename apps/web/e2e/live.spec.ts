import { expect, test, type Browser, type Page } from "./fixtures";
import { fillJalaliDateTime } from "./jalali";

// A real live class: the API issues LiveKit tokens, two browsers (teacher and student) send
// fake camera/microphone media through a real LiveKit server, and the class state (chat,
// polls, hands, attendance) goes through the API. Needs the stack plus a LiveKit server the
// API is configured for (see docs/operations/LIVE_CLASSROOM.md).
const adminEmail = process.env.E2E_ADMIN_EMAIL ?? "";
const adminPassword = process.env.E2E_ADMIN_PASSWORD ?? "";
const liveKit = process.env.E2E_LIVEKIT === "1";

test.skip(!adminEmail || !adminPassword, "E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD not set");
test.skip(!liveKit, "E2E_LIVEKIT=1 (a LiveKit server configured for the API) not set");
test.setTimeout(240_000);

const MEDIA_ARGS = ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"];
test.use({
  permissions: ["camera", "microphone"],
  launchOptions: {
    args: MEDIA_ARGS,
    ...(process.env.PLAYWRIGHT_CHROME_PATH ? { executablePath: process.env.PLAYWRIGHT_CHROME_PATH } : {}),
  },
});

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

/** A datetime-local value for now, in the browser's own time zone. */
function now(): string {
  const d = new Date();
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}

async function setUpSchool(page: Page, slug: string, owner: string, teacher: string, student: string, password: string) {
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
}

async function studentPage(browser: Browser, baseURL: string | undefined): Promise<Page> {
  const ctx = await browser.newContext({
    baseURL,
    locale: "fa-IR",
    timezoneId: "Asia/Tehran",
    permissions: ["camera", "microphone"],
  });
  return ctx.newPage();
}

test("live class: schedule, start, two people connected over LiveKit, interact, remove, end, attendance", async ({ page, browser }, info) => {
  const slug = `lv-${info.project.name}-${Date.now()}`;
  const owner = `${slug}-owner@school.example.com`;
  const teacher = `${slug}-teacher@school.example.com`;
  const student = `${slug}-student@school.example.com`;
  const password = "e2e-member-password-123";
  await setUpSchool(page, slug, owner, teacher, student, password);

  // Teacher schedules a class starting now and opens it.
  await signIn(page, teacher, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  const card = page.getByRole("region", { name: "کلاس‌های زنده" });
  const form = card.getByRole("region", { name: "برنامه‌ریزی کلاس زنده" });
  await form.getByLabel("کلاس و درس").selectOption({ index: 1 });
  await form.getByLabel("عنوان").fill("کلاس زنده فتوسنتز");
  await fillJalaliDateTime(form, "زمان شروع", now());
  await form.getByLabel("مدت (دقیقه)").fill("60");
  await form.getByRole("button", { name: "برنامه‌ریزی" }).click();
  await expect(form.getByRole("status")).toContainText("برنامه‌ریزی شد");
  await card.getByRole("link", { name: "شروع و ورود" }).click();
  await expect(page).toHaveURL(/\/live\//);
  await page.getByRole("button", { name: "شروع کلاس و ورود" }).click();
  await expect(page.getByText("به کلاس وصل هستید")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("در حال برگزاری", { exact: true })).toBeVisible();
  // The teacher may share everything; turn the (fake) microphone and camera on.
  await page.getByRole("button", { name: "روشن کردن میکروفون" }).click();
  await expect(page.getByRole("button", { name: "خاموش کردن میکروفون" })).toBeVisible();
  await page.getByRole("button", { name: "روشن کردن دوربین" }).click();
  await expect(page.getByRole("button", { name: "خاموش کردن دوربین" })).toBeVisible();

  // Student, in a second browser: finds the class and joins.
  const s = await studentPage(browser, info.project.use.baseURL);
  await signIn(s, student, password);
  await s.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  await s.getByRole("region", { name: "کلاس‌های زنده من" }).getByRole("link", { name: "ورود به کلاس" }).click();
  await s.getByRole("button", { name: "ورود به کلاس" }).click();
  await expect(s.getByText("به کلاس وصل هستید")).toBeVisible({ timeout: 30_000 });

  // Media flows both ways through LiveKit: each sees the other's tile, the teacher's video plays.
  const teacherTile = s.getByRole("figure").filter({ hasText: "معلم آزمایشی" });
  await expect(teacherTile).toBeVisible({ timeout: 30_000 });
  await expect(teacherTile.locator("video")).toBeVisible({ timeout: 30_000 });
  await expect
    .poll(async () => teacherTile.locator("video").evaluate((v: HTMLVideoElement) => v.videoWidth), { timeout: 30_000 })
    .toBeGreaterThan(0);
  await expect(teacherTile.getByLabel("میکروفون روشن")).toBeVisible();
  await expect(page.getByRole("figure").filter({ hasText: "دانش‌آموز آزمایشی" })).toBeVisible({ timeout: 30_000 });
  // The teacher turns the camera off and on again: the student gets the picture back.
  await page.getByRole("button", { name: "خاموش کردن دوربین" }).click();
  await expect(teacherTile.getByText("بدون تصویر")).toBeVisible({ timeout: 15_000 });
  await page.getByRole("button", { name: "روشن کردن دوربین" }).click();
  await expect(teacherTile.locator("video")).toBeVisible({ timeout: 15_000 });
  await expect
    .poll(async () => teacherTile.locator("video").evaluate((v: HTMLVideoElement) => v.videoWidth), { timeout: 30_000 })
    .toBeGreaterThan(0);
  // The student has the microphone but not screen sharing (the teacher did not allow it).
  await expect(s.getByRole("button", { name: "اشتراک صفحه" })).toBeDisabled();
  await s.getByRole("button", { name: "روشن کردن میکروفون" }).click();
  await expect(s.getByRole("button", { name: "خاموش کردن میکروفون" })).toBeVisible();

  // A question reaches the teacher through the API and a LiveKit nudge.
  await s.getByLabel("پرسش از معلم").check();
  await s.getByLabel("متن پیام").fill("چرا برگ‌ها سبزند؟");
  await s.getByRole("button", { name: "ارسال" }).click();
  const chat = page.getByRole("region", { name: "گفتگو و پرسش" });
  await expect(chat).toContainText("چرا برگ‌ها سبزند؟", { timeout: 15_000 });
  await chat.getByRole("button", { name: "پاسخ داده شد" }).click();
  await expect(s.getByRole("region", { name: "گفتگو و پرسش" }).getByText("پاسخ داده شد")).toBeVisible({ timeout: 15_000 });

  // A poll: the teacher opens it, the student votes, the teacher sees one voter.
  const polls = page.getByRole("region", { name: "نظرسنجی" });
  await polls.getByLabel("پرسش").fill("درس امروز روشن بود؟");
  await polls.getByLabel("گزینه‌ها (هر خط یک گزینه)").fill("بله\nنه");
  await polls.getByLabel("نمایش نتیجه").selectOption("live");
  await polls.getByRole("button", { name: "ساخت و باز کردن" }).click();
  const sPolls = s.getByRole("region", { name: "نظرسنجی" });
  await sPolls.getByLabel("بله").check({ timeout: 15_000 });
  await sPolls.getByRole("button", { name: "ثبت رأی" }).click();
  await expect(polls).toContainText("۱ رأی‌دهنده", { timeout: 15_000 });

  // A raised hand shows for the teacher.
  await s.getByRole("button", { name: "بالا بردن دست" }).click();
  await expect(page.getByRole("region", { name: "دست‌های بالا" })).toContainText("دانش‌آموز آزمایشی", { timeout: 15_000 });

  // The teacher removes the student: LiveKit drops them and the API refuses a new token.
  await page.getByRole("region", { name: /شرکت‌کنندگان/ }).getByRole("button", { name: "خارج کردن" }).click();
  await expect(s.getByText("معلم شما را از این کلاس خارج کرده است.")).toBeVisible({ timeout: 30_000 });
  await s.reload();
  await s.getByRole("button", { name: "ورود به کلاس" }).click();
  await expect(s.getByText("معلم شما را از این کلاس خارج کرده است.")).toBeVisible({ timeout: 15_000 });

  // The teacher ends the class for everyone and reads the attendance report.
  await page.getByRole("button", { name: "پایان کلاس برای همه" }).click();
  await expect(page.getByText("این کلاس به پایان رسید.")).toBeVisible({ timeout: 15_000 });
  await page.getByRole("link", { name: "بازگشت", exact: true }).click();
  const live = page.getByRole("region", { name: "کلاس‌های زنده" });
  await live.getByRole("button", { name: "کلاس زنده فتوسنتز" }).click();
  await expect(live.getByText("پایان‌یافته").first()).toBeVisible();
  const report = live.getByRole("table", { name: "گزارش حضور و غیاب" });
  await expect(report).toContainText("دانش‌آموز آزمایشی");
  await expect(report).toContainText("اخراج‌شده");
  await s.context().close();
});

test("live class extras: private messages, shared files and an admitted guest (REM-008)", async ({ page, browser }, info) => {
  const slug = `lg-${info.project.name}-${Date.now()}`;
  const owner = `${slug}-owner@school.example.com`;
  const teacher = `${slug}-teacher@school.example.com`;
  const student = `${slug}-student@school.example.com`;
  const password = "e2e-member-password-123";
  await setUpSchool(page, slug, owner, teacher, student, password);

  await signIn(page, teacher, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  const card = page.getByRole("region", { name: "کلاس‌های زنده" });
  const form = card.getByRole("region", { name: "برنامه‌ریزی کلاس زنده" });
  await form.getByLabel("کلاس و درس").selectOption({ index: 1 });
  await form.getByLabel("عنوان").fill("کلاس با مهمان");
  await fillJalaliDateTime(form, "زمان شروع", now());
  await form.getByLabel("مدت (دقیقه)").fill("60");
  await form.getByRole("button", { name: "برنامه‌ریزی" }).click();
  await expect(form.getByRole("status")).toContainText("برنامه‌ریزی شد");
  await card.getByRole("link", { name: "شروع و ورود" }).click();
  await page.getByRole("button", { name: "شروع کلاس و ورود" }).click();
  await expect(page.getByText("به کلاس وصل هستید")).toBeVisible({ timeout: 30_000 });

  // The teacher shares a file; students cannot upload while the setting is off.
  const files = page.getByRole("region", { name: "فایل‌های کلاس" });
  await files.locator("input[type=file]").setInputFiles({ name: "worksheet.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n") });
  await expect(files.getByRole("button", { name: "worksheet.pdf" })).toBeVisible({ timeout: 15_000 });

  const s = await studentPage(browser, info.project.use.baseURL);
  await signIn(s, student, password);
  await s.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  await s.getByRole("region", { name: "کلاس‌های زنده من" }).getByRole("link", { name: "ورود به کلاس" }).click();
  await s.getByRole("button", { name: "ورود به کلاس" }).click();
  await expect(s.getByText("به کلاس وصل هستید")).toBeVisible({ timeout: 30_000 });
  const sFiles = s.getByRole("region", { name: "فایل‌های کلاس" });
  await expect(sFiles.getByRole("button", { name: "worksheet.pdf" })).toBeVisible({ timeout: 15_000 });
  await expect(sFiles.locator("input[type=file]")).toHaveCount(0);

  // A private message from the student reaches the teacher only; the notice says staff can read it.
  const sDm = s.getByRole("region", { name: "پیام خصوصی" });
  await expect(sDm.getByRole("note")).toContainText("مسئول حفاظت");
  await sDm.getByLabel("نوشتن پیام خصوصی").fill("سؤال خصوصی دارم");
  await sDm.getByRole("button", { name: "فرستادن پیام خصوصی" }).click();
  await expect(page.getByRole("region", { name: "پیام خصوصی" })).toContainText("سؤال خصوصی دارم", { timeout: 15_000 });
  await expect(page.getByRole("region", { name: "گفتگو و پرسش" })).not.toContainText("سؤال خصوصی دارم");

  // Guests: the teacher allows them and makes a one-use invite.
  // The box follows the saved setting, so it ticks once the API has answered.
  const allowGuests = page.getByRole("region", { name: "تنظیمات کلاس" }).getByLabel("ورود مهمان با لینک دعوت و تأیید معلم");
  await allowGuests.click();
  await expect(allowGuests).toBeChecked({ timeout: 15_000 });
  const guests = page.getByRole("region", { name: "مهمان‌ها" });
  await guests.getByLabel("برای چه کسی؟ (فقط برای شما نمایش داده می‌شود)").fill("ناظر آموزشی");
  await guests.getByRole("button", { name: "ساخت لینک دعوت" }).click();
  const link = await guests.getByLabel("لینک دعوت").inputValue();
  expect(link).toMatch(/\/live-guest#/);

  // The guest has no account: a fresh browser opens the link and asks to join.
  const g = await studentPage(browser, info.project.use.baseURL);
  await g.goto(link);
  await expect(g).toHaveURL(/\/live-guest$/);
  await g.getByLabel("نام نمایشی").fill("ناظر مهمان");
  await g.getByRole("button", { name: "درخواست ورود" }).click();
  await expect(g.getByText(/منتظر تأیید معلم/)).toBeVisible();
  await expect(guests.getByRole("region", { name: "در انتظار تأیید" })).toContainText("ناظر مهمان", { timeout: 15_000 });
  await guests.getByRole("button", { name: "پذیرش" }).click();

  // Admitted: the guest connects over LiveKit; everyone sees the guest banner.
  await expect(g.getByText("در کلاس", { exact: true })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/مهمان در کلاس حضور دارد/)).toContainText("ناظر مهمان", { timeout: 15_000 });
  await expect(s.getByText(/مهمان در کلاس حضور دارد/)).toContainText("ناظر مهمان", { timeout: 15_000 });
  await expect(page.getByRole("figure").filter({ hasText: "ناظر مهمان" })).toBeVisible({ timeout: 30_000 });
  // The guest sees no chat, files or private messages.
  await expect(g.getByRole("region", { name: "فایل‌های کلاس" })).toHaveCount(0);
  await expect(g.getByRole("region", { name: "گفتگو و پرسش" })).toHaveCount(0);

  // The teacher removes the guest; the guest is told and drops out of the room.
  await guests.getByRole("button", { name: "خارج کردن" }).click();
  await expect(g.getByText("معلم ورود شما را نپذیرفت یا شما را از کلاس خارج کرد.")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/مهمان در کلاس حضور دارد/)).toHaveCount(0, { timeout: 15_000 });

  await page.getByRole("button", { name: "پایان کلاس برای همه" }).click();
  await expect(page.getByText("این کلاس به پایان رسید.")).toBeVisible({ timeout: 15_000 });
  await g.context().close();
  await s.context().close();
});

test("live class recording: everyone's consent, record, stop, play the file, delete it", async ({ page, browser }, info) => {
  test.skip(process.env.E2E_RECORDING !== "1", "E2E_RECORDING=1 (LiveKit Egress and object storage for the API) not set");
  test.setTimeout(420_000);
  const slug = `lr-${info.project.name}-${Date.now()}`;
  const owner = `${slug}-owner@school.example.com`;
  const teacher = `${slug}-teacher@school.example.com`;
  const student = `${slug}-student@school.example.com`;
  const parent = `${slug}-parent@school.example.com`;
  const password = "e2e-member-password-123";
  await setUpSchool(page, slug, owner, teacher, student, password);
  const open = async (p: Page) => p.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();

  // The school links a guardian to the student.
  await signIn(page, owner, password);
  await open(page);
  const members = page.getByRole("form", { name: "افزودن عضو" });
  await members.getByLabel("نام و نام خانوادگی").fill("ولی آزمایشی");
  await members.getByLabel("ایمیل عضو").fill(parent);
  await members.getByLabel("نقش").selectOption("parent_guardian");
  await members.getByLabel("رمز اولیه").fill(password);
  await members.getByRole("button", { name: "افزودن عضو" }).click();
  await expect(members.getByRole("status")).toContainText("ولی آزمایشی");
  const guardians = page.getByRole("region", { name: "اولیا و دانش‌آموزان" });
  const link = guardians.getByRole("form", { name: "ثبت رابطه ولی" });
  await link.getByRole("combobox", { name: "ولی", exact: true }).selectOption({ label: `ولی آزمایشی (${parent})` });
  await link.getByRole("combobox", { name: "دانش‌آموز", exact: true }).selectOption({ label: `دانش‌آموز آزمایشی (${student})` });
  await link.getByLabel("نسبت").selectOption("father");
  await link.getByRole("button", { name: "ثبت رابطه" }).click();
  await guardians.getByLabel(/روش تأیید رابطه/).selectOption("school_records");
  await guardians.getByRole("button", { name: /^تأیید رابطه/ }).click();
  await expect(guardians.getByRole("table")).toContainText("تأییدشده");
  await signOut(page);

  // The teacher opens a class that may be recorded and agrees to it.
  await signIn(page, teacher, password);
  await open(page);
  const tenantUrl = page.url();
  const card = page.getByRole("region", { name: "کلاس‌های زنده" });
  const form = card.getByRole("region", { name: "برنامه‌ریزی کلاس زنده" });
  await form.getByLabel("کلاس و درس").selectOption({ index: 1 });
  await form.getByLabel("عنوان").fill("کلاس ضبط‌شده");
  await fillJalaliDateTime(form, "زمان شروع", now());
  await form.getByLabel("مدت (دقیقه)").fill("60");
  await form.getByLabel("ضبط با رضایت شرکت‌کنندگان مجاز باشد").check();
  await form.getByRole("button", { name: "برنامه‌ریزی" }).click();
  await expect(form.getByRole("status")).toContainText("برنامه‌ریزی شد");
  await card.getByRole("link", { name: "شروع و ورود" }).click();
  await page.getByRole("button", { name: "شروع کلاس و ورود" }).click();
  await expect(page.getByText("به کلاس وصل هستید")).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "روشن کردن میکروفون" }).click();
  await page.getByRole("button", { name: "روشن کردن دوربین" }).click();
  await expect(page.getByRole("button", { name: "خاموش کردن دوربین" })).toBeVisible();
  await page.getByRole("region", { name: "رضایت ضبط" }).getByRole("button", { name: "موافقم" }).click();
  await expect(page.getByRole("region", { name: "رضایت ضبط" })).toContainText("موافقت کرده‌اید");

  // The class page, in a second tab: no recording without the guardian's consent.
  const manage = await page.context().newPage();
  await manage.goto(tenantUrl);
  const live = manage.getByRole("region", { name: "کلاس‌های زنده" });
  await live.getByRole("button", { name: "کلاس ضبط‌شده" }).click();
  const start = live.getByRole("button", { name: "شروع ضبط" });
  await expect(live.getByText(/برای همه دانش‌آموزان رضایت ضبط ثبت نشده است/)).toBeVisible();
  await expect(start).toBeDisabled();

  const p = await studentPage(browser, info.project.use.baseURL);
  await signIn(p, parent, password);
  await open(p);
  await p.getByRole("region", { name: "فرزندان من" }).getByRole("button", { name: "رضایت‌نامه‌ها" }).click();
  await p.getByRole("region", { name: "رضایت‌نامه‌های دانش‌آموز آزمایشی" }).getByRole("button", { name: "رضایت می‌دهم: ضبط کلاس آنلاین" }).click();
  await expect(p.getByText("(توسط شما)")).toBeVisible();
  await p.context().close();

  await start.locator("xpath=..").getByRole("button", { name: "به‌روزرسانی" }).click();
  await start.click();
  const files = live.getByRole("table", { name: "فایل‌های ضبط" });
  // The status follows the recorder by itself, and people in the class see that it records.
  await expect(files).toContainText("در حال ضبط", { timeout: 120_000 });
  await expect(page.getByText("● در حال ضبط")).toBeVisible({ timeout: 30_000 });
  await manage.waitForTimeout(6_000);
  await live.getByRole("button", { name: "توقف ضبط" }).click();
  await expect(files).toContainText("کامل", { timeout: 120_000 });

  // "Watch" hands out a short-lived link to a whole, playable MP4.
  const issued = manage.waitForResponse((r) => /\/recordings\/[^/]+\/link$/.test(r.url()));
  const opened = manage.context().waitForEvent("page");
  await files.getByRole("button", { name: "مشاهده" }).click();
  const tab = await opened;
  const url = ((await (await issued).json()) as { url: string }).url;
  const file = await manage.request.get(url);
  expect(file.headers()["content-type"]).toBe("video/mp4");
  const body = await file.body();
  expect(body.subarray(4, 8).toString("latin1")).toBe("ftyp");
  expect(body.includes("moov")).toBe(true);
  // Playwright's own Chromium has no H.264 decoder; Chrome has, and there the file must play.
  const played = await manage.evaluate(async (src) => {
    const v = document.createElement("video");
    if (!v.canPlayType('video/mp4; codecs="avc1.4D401F, mp4a.40.2"')) return null;
    v.muted = true;
    v.src = src;
    await new Promise<void>((ok, fail) => {
      v.onloadeddata = () => ok();
      v.onerror = () => fail(new Error(v.error?.message ?? "video error"));
    });
    return { width: v.videoWidth, seconds: v.duration };
  }, url);
  info.annotations.push({ type: "playback", description: played ? `${played.width}px, ${played.seconds}s` : "no H.264 in this browser" });
  if (played) {
    expect(played.width).toBeGreaterThan(0);
    expect(played.seconds).toBeGreaterThan(3);
    // The tab that "Watch" opened plays it too.
    await expect.poll(() => tab.locator("video").evaluate((v: HTMLVideoElement) => v.readyState), { timeout: 20_000 }).toBeGreaterThan(1);
  }
  await tab.close().catch(() => undefined);

  await files.getByRole("button", { name: "حذف" }).click();
  await expect(live.getByText("فایل ضبط حذف شد.")).toBeVisible();
  expect((await manage.request.get(url)).status()).toBe(404);
});
