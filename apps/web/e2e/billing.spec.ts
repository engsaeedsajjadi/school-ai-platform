import { expect, test, type Page } from "@playwright/test";

const adminEmail = process.env.E2E_ADMIN_EMAIL ?? "";
const adminPassword = process.env.E2E_ADMIN_PASSWORD ?? "";
const billingOn = process.env.E2E_BILLING === "1";

test.skip(!adminEmail || !adminPassword, "E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD not set");
test.skip(!billingOn, "E2E_BILLING=1 (the API running with SCHOOL_BILLING_MODE=saas) not set");

async function signIn(page: Page, email: string, password: string, heading = "پیشخوان") {
  await page.goto("/login");
  await page.getByLabel("ایمیل").fill(email);
  await page.getByLabel("رمز عبور").fill(password);
  await page.getByRole("button", { name: "ورود" }).click();
  await expect(page.getByRole("heading", { name: heading })).toBeVisible();
}

async function signOut(page: Page) {
  await page.getByRole("button", { name: "خروج" }).click();
  await expect(page).toHaveURL(/\/login$/);
}

test("a school finds a plan, signs up, is approved, meets its limit and pays by bank transfer", async ({ page }, info) => {
  test.setTimeout(150_000);
  const tag = `${info.project.name}-${Date.now()}`;
  const code = `e2e-${tag}`.slice(0, 32).replace(/-+$/, "");
  const planName = `پلن آزمون ${tag}`;
  const orgName = `دبستان صورت‌حساب ${tag}`;
  const slug = `bill-${tag}`;
  const ownerEmail = `${slug}@school.example.com`;
  const temporary = "temporary-owner-password-1";
  const ownPassword = "owner-own-password-123";

  // 1. The super admin publishes a small plan: one school, one student, manual payment.
  await signIn(page, adminEmail, adminPassword);
  await page.getByRole("link", { name: "مدیریت پلتفرم" }).click();
  await expect(page.getByRole("heading", { name: "گزارش‌های تجاری" })).toBeVisible();
  await page.getByRole("tab", { name: "پلن‌ها" }).click();
  await page.getByRole("button", { name: "پلن تازه" }).click();
  const planForm = page.getByRole("form", { name: "فرم پلن" });
  await planForm.getByLabel("کد").fill(code);
  await planForm.getByLabel("نام فارسی").fill(planName);
  await planForm.getByLabel("نام انگلیسی").fill(`E2E plan ${tag}`);
  await planForm.getByLabel("قیمت هر دوره").fill("1,500,000");
  await planForm.getByLabel("ارز").fill("IRR");
  await planForm.getByLabel("روزهای آزمایشی").fill("0");
  await planForm.getByLabel("دانش‌آموز فعال").fill("1");
  await planForm.getByLabel("مدرسه", { exact: true }).fill("1");
  await planForm.getByRole("button", { name: "ذخیره" }).click();
  await expect(page.getByRole("table", { name: "پلن‌ها" })).toContainText(planName);
  await signOut(page);

  // 2. A visitor sees it on the pricing page and asks for a school space on it.
  await page.goto("/pricing");
  const card = page.getByRole("listitem").filter({ has: page.getByRole("heading", { name: planName }) });
  await expect(card).toContainText("۱٬۵۰۰٬۰۰۰");
  await card.getByRole("link", { name: "شروع با این پلن" }).click();
  await expect(page).toHaveURL(new RegExp(`/signup\\?plan=${code}`));
  const lead = page.getByRole("form", { name: "فرم ثبت‌نام مدرسه" });
  await expect(lead.getByLabel("پلن")).toHaveValue(code);
  await lead.getByLabel("نام مدرسه یا سازمان").fill(orgName);
  await lead.getByLabel("نام و نام خانوادگی").fill("مدیر صورت‌حساب");
  await lead.getByLabel("ایمیل").fill(ownerEmail);
  await lead.getByLabel("شناسه دلخواه (اختیاری)").fill(slug);
  await lead.getByRole("button", { name: "ارسال درخواست ثبت‌نام" }).click();
  await expect(lead.getByText("برای ارسال، موافقت با تماس لازم است.")).toBeVisible();
  await lead.getByLabel(/موافقم/).check();
  await lead.getByRole("button", { name: "ارسال درخواست ثبت‌نام" }).click();
  await expect(page.getByText("درخواست شما ثبت شد")).toBeVisible();

  // 3. The super admin approves it: the tenant, its owner and the subscription are created.
  await signIn(page, adminEmail, adminPassword);
  await page.goto("/admin");
  await page.getByRole("tab", { name: "درخواست‌ها و بازخورد" }).click();
  const request = page.getByRole("listitem").filter({ hasText: orgName });
  await expect(request).toContainText("ثبت‌نام مدرسه");
  await request.getByRole("button", { name: "ساخت سازمان" }).click();
  await expect(request.getByLabel("شناسه نشانی")).toHaveValue(slug);
  await expect(request.getByLabel("پلن")).toHaveValue(code);
  await request.getByLabel("رمز موقت مالک (اگر حساب ندارد)").fill(temporary);
  await request.getByRole("button", { name: "تأیید و ساخت" }).click();
  await expect(page.getByRole("status").filter({ hasText: "سازمان و حساب مالک ساخته شد" })).toBeVisible();
  await signOut(page);

  // 4. The owner replaces the temporary password and opens the billing page.
  await signIn(page, ownerEmail, temporary, "تعیین رمز عبور جدید");
  await page.getByLabel("رمز موقت").fill(temporary);
  await page.getByLabel("رمز عبور جدید", { exact: true }).fill(ownPassword);
  await page.getByLabel("تکرار رمز عبور جدید").fill(ownPassword);
  await page.getByRole("button", { name: "ذخیره رمز جدید" }).click();
  await expect(page.getByRole("heading", { name: "پیشخوان" })).toBeVisible();
  await page.getByRole("link", { name: new RegExp(orgName) }).click();
  await expect(page.getByRole("heading", { name: orgName })).toBeVisible();
  await page.getByRole("link", { name: "اشتراک و صورت‌حساب" }).click();
  await expect(page.getByRole("heading", { name: "اشتراک و صورت‌حساب" })).toBeVisible();
  const current = page.getByRole("region", { name: "پلن فعلی" });
  await expect(current).toContainText(planName);
  await expect(current).toContainText("فعال");
  const open = page.getByRole("region", { name: "صورت‌حساب‌های باز" });
  await expect(open).toContainText("۱٬۵۰۰٬۰۰۰");
  await expect(open).toContainText("حواله بانکی");
  // Bank transfer is the only provider configured, so there is no online pay button.
  await expect(open.getByRole("button", { name: /پرداخت با/ })).toHaveCount(0);
  const invoiceNumber = (await open.locator("[dir=ltr]").first().innerText()).trim();
  expect(invoiceNumber).toMatch(/^INV-\d{4}-\d{6}$/);

  // 5. The plan's limits hold: one school, then one student, and a second student is refused.
  await page.goBack();
  const schoolForm = page.getByRole("form", { name: "افزودن مدرسه" });
  await schoolForm.getByLabel("نام مدرسه").fill("دبستان اصلی");
  await schoolForm.getByLabel("شناسه مدرسه (لاتین)").fill("main");
  await schoolForm.getByRole("button", { name: "افزودن مدرسه" }).click();
  await expect(page.getByRole("region", { name: "مدارس" }).getByRole("table")).toContainText("دبستان اصلی");
  await schoolForm.getByLabel("نام مدرسه").fill("دبستان دوم");
  await schoolForm.getByLabel("شناسه مدرسه (لاتین)").fill("second");
  await schoolForm.getByRole("button", { name: "افزودن مدرسه" }).click();
  await expect(schoolForm).toContainText("به سقف پلن فعلی رسیده‌اید");

  const memberForm = page.getByRole("form", { name: "افزودن عضو" });
  const addStudent = async (name: string, email: string) => {
    await memberForm.getByLabel("نام و نام خانوادگی").fill(name);
    await memberForm.getByLabel("ایمیل عضو").fill(email);
    await memberForm.getByLabel("نقش").selectOption("student");
    await memberForm.getByLabel("مدرسه").selectOption({ label: "دبستان اصلی" });
    await memberForm.getByLabel("رمز اولیه").fill("e2e-student-password-1");
    await memberForm.getByRole("button", { name: "افزودن عضو" }).click();
  };
  await addStudent("دانش‌آموز یکم", `${slug}-s1@school.example.com`);
  await expect(memberForm.getByRole("status")).toContainText("دانش‌آموز یکم");
  await addStudent("دانش‌آموز دوم", `${slug}-s2@school.example.com`);
  await expect(memberForm).toContainText("به سقف پلن فعلی رسیده‌اید");
  await expect(page.getByRole("region", { name: "اعضا" }).getByRole("table")).not.toContainText(`${slug}-s2@school.example.com`);
  await signOut(page);

  // 6. The super admin records the bank transfer; the invoice is paid.
  await signIn(page, adminEmail, adminPassword);
  await page.goto("/admin");
  await page.getByRole("tab", { name: "سازمان‌ها" }).click();
  const row = page.getByRole("row").filter({ hasText: orgName });
  await expect(row).toContainText(code);
  await row.getByRole("button", { name: "جزئیات" }).click();
  const invoiceRow = page.getByRole("row").filter({ hasText: invoiceNumber });
  await invoiceRow.getByRole("button", { name: "ثبت حواله" }).click();
  await page.getByLabel("شماره پیگیری بانک").fill(`TRX-${tag}`);
  await page.getByLabel("مبلغ (IRR)").fill("1500000");
  await page.getByRole("button", { name: "ثبت پرداخت" }).click();
  await expect(page.getByRole("status").filter({ hasText: "پرداخت ثبت شد" })).toBeVisible();
  await expect(invoiceRow).toContainText("پرداخت‌شده");
  await signOut(page);

  // 7. The owner sees the paid invoice and the payment, and no open debt.
  await signIn(page, ownerEmail, ownPassword);
  await page.getByRole("link", { name: new RegExp(orgName) }).click();
  await page.getByRole("link", { name: "اشتراک و صورت‌حساب" }).click();
  await expect(page.getByRole("region", { name: "پلن فعلی" })).toContainText(planName);
  await expect(page.getByRole("region", { name: "صورت‌حساب‌های باز" })).toHaveCount(0);
  await expect(page.getByRole("table", { name: "صورت‌حساب‌ها" })).toContainText(invoiceNumber);
  await expect(page.getByRole("table", { name: "صورت‌حساب‌ها" })).toContainText("پرداخت‌شده");
  await expect(page.getByRole("table", { name: "پرداخت‌ها" })).toContainText("حواله بانکی");
  const scrollWidth = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(scrollWidth).toBeLessThanOrEqual(page.viewportSize()!.width);
});

test("the public pages load, link to each other and keep the bot trap hidden", async ({ page }) => {
  await page.goto("/welcome");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  for (const [name, heading] of [
    ["قیمت‌ها", /پلن/],
    ["راهنمای شروع", "از ثبت‌نام تا اولین کلاس"],
    ["پشتیبانی", "چطور کمکتان کنیم؟"],
  ] as const) {
    await page.getByRole("navigation", { name: "صفحه‌های اصلی" }).getByRole("link", { name }).click();
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
  }
  await page.getByRole("contentinfo").getByRole("link", { name: "حریم خصوصی" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "سیاست حریم خصوصی" })).toBeVisible();
  await page.getByRole("contentinfo").getByRole("link", { name: "شرایط استفاده" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "شرایط استفاده از خدمات" })).toBeVisible();

  await page.goto("/feedback");
  // The bot trap sits outside the page, out of the tab order and out of the accessibility tree.
  const trap = page.locator("#fb-website");
  await expect(trap).not.toBeInViewport();
  await expect(trap).toHaveAttribute("tabindex", "-1");
  await expect(page.getByRole("textbox", { name: "Website" })).toHaveCount(0);
  await page.getByLabel("پیام").fill("فرم بازخورد از آزمون سرتاسری");
  await page.getByRole("button", { name: "ارسال بازخورد" }).click();
  await expect(page.getByText("سپاس! بازخورد شما ثبت شد.")).toBeVisible();
});
