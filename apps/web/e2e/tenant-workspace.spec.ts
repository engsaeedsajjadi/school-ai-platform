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
  await page.getByRole("button", { name: "خروج" }).click();
  await expect(page).toHaveURL(/\/login$/);
}

test("owner sets up a school and a teacher; the teacher sees only what the role allows", async ({ page }, info) => {
  const slug = `ws-${info.project.name}-${Date.now()}`;
  const ownerEmail = `${slug}-owner@school.example.com`;
  const teacherEmail = `${slug}-teacher@school.example.com`;
  const password = "e2e-member-password-123";

  await signIn(page, adminEmail, adminPassword);
  const form = page.getByRole("form", { name: "ایجاد مستأجر" });
  await form.getByLabel("نام سازمان").fill("سازمان آزمایشی");
  await form.getByLabel("نام مدرسه / مستأجر").fill(`فضای ${slug}`);
  await form.getByLabel("شناسه یکتا (لاتین)").fill(slug);
  await form.getByLabel("نام مالک").fill("مالک آزمایشی");
  await form.getByLabel("ایمیل مالک").fill(ownerEmail);
  await form.getByLabel("رمز اولیه مالک").fill(password);
  await form.getByRole("button", { name: "ایجاد مستأجر" }).click();
  await expect(page.getByRole("status").filter({ hasText: "ساخته شد" })).toBeVisible();
  await signOut(page);

  // Owner: open the tenant workspace from the dashboard.
  await signIn(page, ownerEmail, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  await expect(page.getByRole("heading", { name: `فضای ${slug}` })).toBeVisible();

  const schoolForm = page.getByRole("form", { name: "افزودن مدرسه" });
  await schoolForm.getByLabel("نام مدرسه").fill("دبیرستان آزمایشی");
  await schoolForm.getByLabel("شناسه مدرسه (لاتین)").fill("main");
  await schoolForm.getByRole("button", { name: "افزودن مدرسه" }).click();
  await expect(page.getByRole("region", { name: "مدارس" }).getByRole("table")).toContainText("دبیرستان آزمایشی");

  const memberForm = page.getByRole("form", { name: "افزودن عضو" });
  await memberForm.getByLabel("نام و نام خانوادگی").fill("معلم آزمایشی");
  await memberForm.getByLabel("ایمیل عضو").fill(teacherEmail);
  await memberForm.getByLabel("نقش").selectOption("teacher");
  // A teacher must belong to a school: the form says so before calling the API.
  await memberForm.getByRole("button", { name: "افزودن عضو" }).click();
  await expect(memberForm).toContainText("این نقش باید به یک مدرسه وصل باشد.");
  await memberForm.getByLabel("مدرسه").selectOption({ label: "دبیرستان آزمایشی" });
  await memberForm.getByLabel("رمز اولیه").fill(password);
  await memberForm.getByRole("button", { name: "افزودن عضو" }).click();
  await expect(memberForm.getByRole("status")).toContainText("معلم آزمایشی");
  const members = page.getByRole("region", { name: "اعضا" }).getByRole("table");
  await expect(members).toContainText(teacherEmail);
  await expect(members).toContainText("دبیرستان آزمایشی");
  await signOut(page);

  // Teacher: sees the tenant, but no member management (the API would refuse it anyway).
  await signIn(page, teacherEmail, password);
  await page.getByRole("link", { name: new RegExp(`فضای ${slug}`) }).click();
  await expect(page.getByText("نقش شما: معلم")).toBeVisible();
  await expect(page.getByRole("region", { name: "مدارس" })).toContainText("دبیرستان آزمایشی");
  await expect(page.getByRole("region", { name: "اعضا" })).toHaveCount(0);
  await expect(page.getByRole("form", { name: "افزودن مدرسه" })).toHaveCount(0);
});
