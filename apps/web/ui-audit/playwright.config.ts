import { defineConfig, devices } from "@playwright/test";

// Workers restart after a failure; they inherit this, so every test shares one run id.
process.env.AUDIT_RUN ??= Date.now().toString(36);

// The audit's own flows on the seed-dev demo tenant (development stacks only). They keep state
// between steps and leave data behind for the screenshots, so they are not part of e2e/.
export default defineConfig({
  testDir: ".",
  timeout: 120_000,
  retries: 0,
  workers: 1,
  reporter: [["list"], ["json", { outputFile: process.env.AUDIT_FLOW_REPORT ?? "flow-report.json" }]],
  use: {
    ...devices["Desktop Chrome"],
    viewport: { width: 1440, height: 900 },
    baseURL: process.env.AUDIT_BASE_URL ?? "http://localhost:8080",
    locale: "fa-IR",
    timezoneId: "Asia/Tehran",
    launchOptions: process.env.AUDIT_CHROME ? { executablePath: process.env.AUDIT_CHROME } : {},
  },
});
