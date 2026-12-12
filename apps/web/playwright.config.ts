import { defineConfig, devices } from "@playwright/test";

// Runs against a live stack (web + API + PostgreSQL + Redis). See docs/operations/LOCAL_SETUP.md.
export default defineConfig({
  testDir: "e2e",
  globalSetup: "./e2e/global-setup.ts",
  timeout: 30_000,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    locale: "fa-IR",
    timezoneId: "Asia/Tehran",
    trace: "retain-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        launchOptions: process.env.PLAYWRIGHT_CHROME_PATH
          ? { executablePath: process.env.PLAYWRIGHT_CHROME_PATH }
          : {},
      },
    },
    { name: "mobile", use: { ...devices["Pixel 7"], launchOptions: process.env.PLAYWRIGHT_CHROME_PATH ? { executablePath: process.env.PLAYWRIGHT_CHROME_PATH } : {} } },
  ],
});
