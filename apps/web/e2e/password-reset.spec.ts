import { expect, test, type Page } from "./fixtures";

const adminEmail = process.env.E2E_ADMIN_EMAIL ?? "";
const adminPassword = process.env.E2E_ADMIN_PASSWORD ?? "";
// The link arrives by e-mail: the API must send to a Mailpit catcher (CI does).
const mailpit = process.env.E2E_MAILPIT_URL ?? "";

test.skip(!adminEmail || !adminPassword, "E2E_ADMIN_EMAIL / E2E_ADMIN_PASSWORD not set");
test.skip(!mailpit, "E2E_MAILPIT_URL not set: the reset e-mail cannot be read");

async function signIn(page: Page, email: string, password: string) {
  await page.goto("/login");
  await page.getByLabel("ایمیل").fill(email);
  await page.getByLabel("رمز عبور").fill(password);
  await page.getByRole("button", { name: "ورود" }).click();
  await expect(page.getByRole("heading", { name: "پیشخوان" })).toBeVisible();
}

test("a forgotten password is reset with a one-time e-mailed link", async ({ page, request }, info) => {
  const slug = `pr-${info.project.name}-${Date.now()}`;
  const ownerEmail = `${slug}-owner@school.example.com`;
  const oldPassword = "e2e-member-password-123";
  const newPassword = "e2e-brand-new-password-456";

  await signIn(page, adminEmail, adminPassword);
  const form = page.getByRole("form", { name: "ایجاد مستأجر" });
  await form.getByLabel("نام سازمان").fill("سازمان آزمایشی");
  await form.getByLabel("نام مدرسه / مستأجر").fill(`فضای ${slug}`);
  await form.getByLabel("شناسه یکتا (لاتین)").fill(slug);
  await form.getByLabel("نام مالک").fill("مالک آزمایشی");
  await form.getByLabel("ایمیل مالک").fill(ownerEmail);
  await form.getByLabel("رمز اولیه مالک").fill(oldPassword);
  await form.getByRole("button", { name: "ایجاد مستأجر" }).click();
  await expect(page.getByRole("status").filter({ hasText: "ساخته شد" })).toBeVisible();
  await page.getByRole("button", { name: "خروج", exact: true }).click();
  await expect(page).toHaveURL(/\/login$/);

  // The owner forgot the password: the sign-in page leads to the request form.
  await page.getByRole("link", { name: "رمز عبور را فراموش کرده‌ام" }).click();
  await expect(page.getByRole("heading", { name: "بازیابی رمز عبور" })).toBeVisible();
  await page.getByLabel("ایمیل حساب").fill(ownerEmail);
  await page.getByRole("button", { name: "فرستادن پیوند بازیابی" }).click();
  await expect(page.getByText(/اگر این ایمیل در سامانه ثبت شده باشد/)).toBeVisible();

  // The e-mail carries the link; its token is in the fragment.
  let link = "";
  await expect
    .poll(async () => {
      const res = await request.get(`${mailpit}/api/v1/search?query=${encodeURIComponent(`to:${ownerEmail}`)}`);
      const data = (await res.json()) as { messages: { ID: string }[] };
      if (data.messages.length === 0) return "";
      const msg = (await (await request.get(`${mailpit}/api/v1/message/${data.messages[0]!.ID}`)).json()) as { Text: string };
      link = /https?:\/\/\S+\/reset-password#token=[A-Za-z0-9_-]+/.exec(msg.Text)?.[0] ?? "";
      return link;
    }, { timeout: 30_000 })
    .not.toBe("");
  const url = new URL(link);
  await page.goto(url.pathname + url.hash);
  await expect(page.getByRole("heading", { name: "تعیین رمز تازه" })).toBeVisible();
  await expect(page).toHaveURL(/\/reset-password$/); // the token left the address bar
  await page.getByLabel("رمز تازه").fill(newPassword);
  await page.getByLabel("تکرار رمز").fill(newPassword);
  await page.getByRole("button", { name: "ثبت رمز تازه" }).click();
  await expect(page.getByText(/رمز تازه ثبت شد/)).toBeVisible();

  // The old password no longer works; the new one does.
  await page.goto("/login");
  await page.getByLabel("ایمیل").fill(ownerEmail);
  await page.getByLabel("رمز عبور").fill(oldPassword);
  await page.getByRole("button", { name: "ورود" }).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await signIn(page, ownerEmail, newPassword);

  // The same link a second time is refused.
  await page.getByRole("button", { name: "خروج", exact: true }).click();
  await page.goto(url.pathname + url.hash);
  await page.getByLabel("رمز تازه").fill(newPassword + "x");
  await page.getByLabel("تکرار رمز").fill(newPassword + "x");
  await page.getByRole("button", { name: "ثبت رمز تازه" }).click();
  await expect(page.getByText(/این پیوند دیگر معتبر نیست/)).toBeVisible();
});
