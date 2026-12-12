import { expect, test, type Page } from "@playwright/test";

const adminEmail = process.env.E2E_ADMIN_EMAIL ?? "";
const adminPassword = process.env.E2E_ADMIN_PASSWORD ?? "";
// Set where the API sends mail to a Mailpit catcher (CI does), so the email channel is checked too.
const mailpit = process.env.E2E_MAILPIT_URL ?? "";

test.skip(!adminEmail || !adminPassword, "E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD not set");

async function signIn(page: Page, email: string, password: string) {
  await page.goto("/login");
  await page.getByLabel("ایمیل").fill(email);
  await page.getByLabel("رمز عبور").fill(password);
  await page.getByRole("button", { name: "ورود" }).click();
  await expect(page.getByRole("heading", { name: "پیشخوان" })).toBeVisible();
}

async function signOut(page: Page) {
  await page.getByRole("button", { name: "خروج" }).click();
  await expect(page).toHaveURL(/\/login$/);
}

async function openTenant(page: Page, name: string) {
  await page.getByRole("link", { name: new RegExp(name) }).click();
  await expect(page.getByRole("heading", { name })).toBeVisible();
}

test("guardian links a child by request, reads the record, gets notified and talks to the school", async ({ page, request }, info) => {
  const slug = `pp-${info.project.name}-${Date.now()}`;
  const tenantName = `فضای ${slug}`;
  const ownerEmail = `${slug}-owner@school.example.com`;
  const parentEmail = `${slug}-parent@school.example.com`;
  const otherParentEmail = `${slug}-other@school.example.com`;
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

  // Owner: a school, a student with a student number and birth date, and two parents.
  await signIn(page, ownerEmail, password);
  await openTenant(page, tenantName);
  const schoolForm = page.getByRole("form", { name: "افزودن مدرسه" });
  await schoolForm.getByLabel("نام مدرسه").fill("دبستان آزمایشی");
  await schoolForm.getByLabel("شناسه مدرسه (لاتین)").fill("main");
  await schoolForm.getByRole("button", { name: "افزودن مدرسه" }).click();
  await expect(page.getByRole("region", { name: "مدارس" }).getByRole("table")).toContainText("دبستان آزمایشی");

  const memberForm = page.getByRole("form", { name: "افزودن عضو" });
  for (const [name, email, role] of [
    ["دانش‌آموز آزمایشی", studentEmail, "student"],
    ["ولی آزمایشی", parentEmail, "parent_guardian"],
    ["ولی دیگر", otherParentEmail, "parent_guardian"],
  ] as const) {
    await memberForm.getByLabel("نام و نام خانوادگی").fill(name);
    await memberForm.getByLabel("ایمیل عضو").fill(email);
    await memberForm.getByLabel("نقش").selectOption(role);
    if (role === "student") await memberForm.getByLabel("مدرسه").selectOption({ label: "دبستان آزمایشی" });
    await memberForm.getByLabel("رمز اولیه").fill(password);
    await memberForm.getByRole("button", { name: "افزودن عضو" }).click();
    await expect(memberForm.getByRole("status")).toContainText(name);
  }
  await page.getByRole("button", { name: "پروفایل دانش‌آموز آزمایشی" }).click();
  const profile = page.getByRole("form", { name: "پروفایل دانش‌آموز" });
  await profile.getByLabel("شماره دانش‌آموزی").fill(`${slug}-17`);
  await profile.getByLabel("تاریخ تولد (شمسی)").fill("1393/01/01");
  await profile.getByRole("button", { name: "ذخیره پروفایل دانش‌آموز" }).click();
  await expect(profile.getByRole("status").or(profile.getByRole("alert"))).toBeVisible();
  await signOut(page);

  // Parent asks to be linked, giving the child's number and birth date.
  await signIn(page, parentEmail, password);
  await openTenant(page, tenantName);
  await expect(page.getByRole("region", { name: "فرزندان من" })).toContainText("موردی ثبت نشده است.");
  const ask = page.getByRole("region", { name: "درخواست اتصال به فرزند" });
  await ask.getByLabel("شماره دانش‌آموزی").fill(`${slug}-17`);
  await ask.getByLabel("تاریخ تولد فرزند").fill("1393/01/01");
  await ask.getByLabel("نسبت").selectOption("father");
  await ask.getByRole("button", { name: "ثبت درخواست" }).click();
  await expect(ask.getByText(/درخواست ثبت شد/)).toBeVisible();
  await expect(ask.getByRole("table")).toContainText("در انتظار بررسی");
  await signOut(page);

  // Owner checks documents and approves; the queue shows the matching student.
  await signIn(page, ownerEmail, password);
  await openTenant(page, tenantName);
  const queue = page.getByRole("region", { name: "درخواست‌های اتصال اولیا" });
  await expect(queue).toContainText("مطابق با دانش‌آموز آزمایشی");
  await queue.getByLabel("روش احراز").selectOption("in_person_documents");
  await queue.getByRole("button", { name: "تأیید و اتصال" }).click();
  await expect(queue.getByText("ولی به دانش‌آموز متصل شد.")).toBeVisible();

  // A school message to the verified guardians of the school.
  const messages = page.getByRole("region", { name: "پیام به کلاس‌ها و مدرسه" });
  const compose = messages.getByRole("form", { name: "پیام تازه" });
  await compose.getByLabel("دانش‌آموزان").uncheck();
  await compose.getByLabel("اولیای تأییدشده").check();
  await compose.getByLabel("عنوان").fill("جلسه اولیا");
  await compose.locator("#bc-body").fill("جلسه اولیا پنجشنبه ساعت ۱۰ برگزار می‌شود.");
  await compose.getByRole("button", { name: /ارسال/ }).click();
  await expect(messages.getByRole("table")).toContainText("جلسه اولیا");
  await signOut(page);

  // Parent: the bell and inbox show the approval and the message; the child's record opens.
  await signIn(page, parentEmail, password);
  await openTenant(page, tenantName);
  const inbox = page.getByRole("region", { name: "اعلان‌های من" });
  // The background worker sends the school message a moment after it is saved.
  await expect(async () => {
    await page.reload();
    await expect(inbox).toContainText("جلسه اولیا", { timeout: 2_000 });
  }).toPass({ timeout: 30_000 });
  await expect(page.getByRole("link", { name: /اعلان خوانده‌نشده/ })).toBeVisible();
  const children = page.getByRole("region", { name: "فرزندان من" });
  await expect(children).toContainText("دانش‌آموز آزمایشی");
  await children.getByRole("button", { name: "پرونده تحصیلی" }).click();
  const record = page.getByRole("region", { name: "پرونده تحصیلی دانش‌آموز آزمایشی" });
  await expect(record.getByText("میانگین نمرات")).toBeVisible();
  await record.getByRole("tab", { name: "پیام به مدرسه" }).click();
  const write = record.getByRole("form", { name: "پیام تازه به مدرسه" });
  await write.getByLabel("موضوع").fill("غیبت فردا");
  await write.getByLabel("متن پیام").fill("فرزندم فردا به دکتر می‌رود.");
  await write.getByRole("button", { name: "ارسال پیام" }).click();
  await expect(write.getByText(/پیام فرستاده شد/)).toBeVisible();
  await inbox.getByRole("button", { name: "خواندن همه" }).click();
  await expect(page.getByRole("link", { name: "اعلان‌ها", exact: true })).toBeVisible();
  const width = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(width).toBeLessThanOrEqual(page.viewportSize()!.width);
  await signOut(page);

  // Owner answers in the conversation.
  await signIn(page, ownerEmail, password);
  await openTenant(page, tenantName);
  const talks = page.getByRole("region", { name: "گفتگو با مدرسه و اولیا" });
  await talks.getByRole("button", { name: /غیبت فردا/ }).click();
  const thread = page.getByRole("region", { name: "گفتگو: غیبت فردا" });
  await expect(thread).toContainText("فرزندم فردا به دکتر می‌رود.");
  await thread.getByLabel("پاسخ").fill("ممنون، ثبت شد.");
  await thread.getByRole("button", { name: "ارسال پاسخ" }).click();
  await expect(thread).toContainText("ممنون، ثبت شد.");
  await signOut(page);

  // Parent gets the reply as a notification whose link opens the conversations section.
  await signIn(page, parentEmail, password);
  await openTenant(page, tenantName);
  const reply = page.getByRole("region", { name: "اعلان‌های من" }).getByRole("listitem").filter({ hasText: "غیبت فردا" }).first();
  await expect(async () => {
    await page.reload();
    await expect(reply).toBeVisible({ timeout: 2_000 });
  }).toPass({ timeout: 30_000 });
  await reply.getByRole("link", { name: "مشاهده" }).click();
  await expect(page).toHaveURL(/#conversations$/);
  await expect(page.getByRole("region", { name: "گفتگو با مدرسه و اولیا" })).toBeInViewport();
  await signOut(page);

  // Another guardian of the same tenant sees no child and no conversation.
  await signIn(page, otherParentEmail, password);
  await openTenant(page, tenantName);
  await expect(page.getByRole("region", { name: "فرزندان من" })).toContainText("موردی ثبت نشده است.");
  await expect(page.getByRole("region", { name: "گفتگو با مدرسه و اولیا" })).toContainText("موردی ثبت نشده است.");
  await expect(page.getByRole("region", { name: "اعلان‌های من" })).not.toContainText("جلسه اولیا");
  await signOut(page);

  if (mailpit) {
    // The approval and the school message also went out by email to the linked parent only.
    await expect
      .poll(async () => {
        const res = await request.get(`${mailpit}/api/v1/search?query=${encodeURIComponent(`to:${parentEmail}`)}`);
        const data = (await res.json()) as { messages: { Subject: string }[] };
        return data.messages.map((m) => m.Subject).join(" | ");
      }, { timeout: 30_000 })
      .toContain("جلسه اولیا");
    const other = await request.get(`${mailpit}/api/v1/search?query=${encodeURIComponent(`to:${otherParentEmail}`)}`);
    expect(((await other.json()) as { messages: unknown[] }).messages).toHaveLength(0);
  }
});
