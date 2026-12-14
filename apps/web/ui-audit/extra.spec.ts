import path from "node:path";

import { expect, test, type Page } from "../e2e/fixtures";

// Parts the crawl cannot reach: a running live class, keyboard use, and impatient users.
const out = process.env.AUDIT_OUT ?? "../../artifacts/ui-audit";
const password = process.env.AUDIT_DEMO_PASSWORD ?? "";
const run = process.env.AUDIT_RUN ?? "";

test.skip(!password, "AUDIT_DEMO_PASSWORD not set");
test.use({
  permissions: ["camera", "microphone"],
  launchOptions: {
    ...(process.env.AUDIT_CHROME ? { executablePath: process.env.AUDIT_CHROME } : {}),
    args: [
      "--use-fake-ui-for-media-stream",
      "--use-fake-device-for-media-stream",
      // A spoken question (WAV) as the microphone, for the voice test.
      ...(process.env.AUDIT_VOICE ? [`--use-file-for-fake-audio-capture=${process.env.AUDIT_VOICE}`] : []),
    ],
  },
});

const shot = (page: Page, name: string) => page.screenshot({ path: path.join(out, "screenshots", "flows", `${name}.png`) });

async function demo(page: Page, who: string) {
  await page.context().clearCookies();
  await page.goto("/login");
  await page.getByLabel("ایمیل").fill(`${who}@demo.example.com`);
  await page.getByLabel("رمز عبور").fill(password);
  await page.getByRole("button", { name: "ورود" }).click();
  await page.getByRole("link", { name: /مدارس نمونه/ }).first().click();
  await expect(page.getByRole("region", { name: "مدارس" }).getByRole("table")).toBeVisible({ timeout: 20_000 });
}

const local = (minutes: number) => {
  const d = new Date(Date.now() + minutes * 60_000);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
};

test("live class on LiveKit: teacher and student connected, desktop and mobile", async ({ page, browser }, info) => {
  test.setTimeout(300_000);
  const title = `کلاس ممیزی ${run}`;
  await demo(page, "teacher1");
  const card = page.getByRole("region", { name: "کلاس‌های زنده", exact: true });
  const form = card.getByRole("region", { name: "برنامه‌ریزی کلاس زنده" });
  await form.getByLabel("کلاس و درس").selectOption({ index: 1 });
  await form.getByLabel("عنوان").fill(title);
  await form.getByLabel("زمان شروع").fill(local(0));
  await form.getByLabel("مدت (دقیقه)").fill("30");
  await form.getByRole("button", { name: "برنامه‌ریزی" }).click();
  await expect(form.getByRole("status")).toContainText("برنامه‌ریزی شد");
  await card.getByRole("region", { name: `کلاس «${title}»` }).getByRole("link", { name: "شروع و ورود" }).click();
  await page.getByRole("button", { name: "شروع کلاس و ورود" }).click();
  await expect(page.getByText("به کلاس وصل هستید")).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "روشن کردن دوربین" }).click();

  const ctx = await browser.newContext({ baseURL: info.project.use.baseURL, locale: "fa-IR", viewport: { width: 390, height: 844 }, permissions: ["camera", "microphone"] });
  const s = await ctx.newPage();
  await demo(s, "student1");
  await s.getByRole("region", { name: "کلاس‌های زنده من" }).getByRole("row").filter({ hasText: title }).getByRole("link", { name: "ورود به کلاس" }).click();
  await s.getByRole("button", { name: "ورود به کلاس" }).click();
  await expect(s.getByText("به کلاس وصل هستید")).toBeVisible({ timeout: 30_000 });
  const video = s.getByRole("figure").locator("video").first();
  await expect.poll(() => video.evaluate((v: HTMLVideoElement) => v.videoWidth), { timeout: 30_000 }).toBeGreaterThan(0);
  await shot(page, "G1-live-teacher-desktop");
  await shot(s, "G2-live-student-mobile");
  expect(await s.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);

  // Everyone leaves and the media server drops the empty room (after a minute); the class is
  // still running, so whoever comes back must get in again.
  await s.getByRole("button", { name: "خروج از کلاس" }).click();
  await page.getByRole("button", { name: "خروج از کلاس" }).click();
  await page.waitForTimeout(90_000);
  await page.getByRole("button", { name: "ورود به کلاس" }).click();
  await expect(page.getByText("به کلاس وصل هستید")).toBeVisible({ timeout: 30_000 });
  await s.getByRole("button", { name: "ورود به کلاس" }).click();
  await expect(s.getByText("به کلاس وصل هستید")).toBeVisible({ timeout: 30_000 });
  await shot(page, "G4-live-rejoined-teacher");

  await page.getByRole("button", { name: "پایان کلاس برای همه" }).click();
  await expect(s.getByText("این کلاس به پایان رسید.")).toBeVisible({ timeout: 30_000 });
  await shot(s, "G3-live-ended-student");
  await ctx.close();
});

test("the section list works from the keyboard and lands on the section", async ({ page }) => {
  await demo(page, "owner");
  const toggle = page.getByRole("button", { name: "رفتن به بخش…" });
  await toggle.focus();
  await page.keyboard.press("Enter");
  await shot(page, "section-list-open");
  const target = page.getByRole("navigation", { name: "بخش‌های این صفحه" }).getByRole("button", { name: "اعضا", exact: true });
  await target.focus();
  await page.keyboard.press("Enter");
  const members = page.getByRole("region", { name: "اعضا", exact: true });
  await expect(members).toBeFocused();
  // Below the sticky bar, not under it.
  const bar = (await toggle.boundingBox())!;
  await expect.poll(async () => (await members.boundingBox())!.y).toBeGreaterThanOrEqual(bar.height - 1);
  expect((await members.boundingBox())!.y).toBeLessThan(200);
  await shot(page, "section-list-jumped");
});

test("a double click on a slow network creates one assignment", async ({ page }) => {
  const title = `تکلیف دوکلیک ${run}`;
  await demo(page, "teacher1");
  let posts = 0;
  await page.route(/\/assignments$/, async (route) => {
    if (route.request().method() === "POST") {
      posts += 1;
      await new Promise((r) => setTimeout(r, 1500));
    }
    await route.continue();
  });
  const hw = page.getByRole("region", { name: "تکالیف و نمره‌ها" });
  const form = hw.getByRole("form", { name: "تکلیف جدید" });
  await form.getByLabel("کلاس و درس").selectOption({ label: "دهم ۱ — ریاضی ۱" });
  await form.getByLabel("عنوان تکلیف").fill(title);
  await form.getByLabel("شرح تکلیف").fill("آزمون دوکلیک");
  await form.getByLabel("مهلت تحویل").fill(local(2880));
  await form.getByRole("button", { name: "ساخت تکلیف" }).dblclick();
  await expect(hw.getByRole("button", { name: title })).toBeVisible();
  expect(posts).toBe(1);
  await expect(hw.getByRole("button", { name: title })).toHaveCount(1);
});

test("voice: the microphone becomes text and the answer is read aloud", async ({ page }) => {
  test.skip(!process.env.AUDIT_VOICE, "AUDIT_VOICE not set");
  test.setTimeout(300_000);
  await demo(page, "teacher1");
  const tutor = page.getByRole("region", { name: "معلم هوشمند" });
  await tutor.getByRole("button", { name: "پرسش با صدا" }).click();
  await page.waitForTimeout(5_000);
  const heard = page.waitForResponse((r) => r.url().endsWith("/ai/transcribe"), { timeout: 120_000 });
  await tutor.getByRole("button", { name: "پایان ضبط" }).click();
  const r = await heard;
  console.log("transcribe", r.status(), await r.text());
  expect(r.status()).toBe(200);
  await expect(tutor.getByLabel("پرسش شما")).not.toHaveValue("", { timeout: 15_000 });
  await tutor.scrollIntoViewIfNeeded();
  await shot(page, "F1-voice-question");
  await tutor.getByLabel("پرسش شما").fill("باران چگونه درست می‌شود؟");
  await tutor.getByRole("button", { name: "بپرس" }).click();
  const listen = tutor.getByRole("button", { name: "شنیدن" }).last();
  await expect(listen).toBeVisible({ timeout: 180_000 });
  const spoken = page.waitForResponse((x) => x.url().endsWith("/ai/speech"), { timeout: 60_000 });
  await listen.click();
  const audio = await spoken;
  console.log("speech", audio.status(), audio.headers()["content-type"]);
  expect(audio.status()).toBe(200);
  await expect(tutor.getByRole("button", { name: "توقف" })).toBeVisible();
  await shot(page, "F2-voice-answer");
});
