// Visual and runtime audit of every page, as a real user of each role, in a real browser.
// Development stacks only: it signs in with the seed-dev demo accounts.
//   node ui-audit/crawl.mjs <output directory>
// Environment: AUDIT_BASE_URL, AUDIT_ADMIN_PASSWORD, AUDIT_DEMO_PASSWORD, AUDIT_CHROME (optional),
// AUDIT_ROLES (optional, comma-separated). Passwords and tokens are never written out.
import { createRequire } from "node:module";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";

import { chromium } from "@playwright/test";

const base = process.env.AUDIT_BASE_URL ?? "http://localhost:8080";
if (!/^http:\/\/(localhost|127\.0\.0\.1)(:|\/|$)/.test(base)) throw new Error("local stacks only");
const out = path.resolve(process.argv[2] ?? "../../artifacts/ui-audit");
const axeSource = await readFile(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");

const VIEWPORTS = [
  ["desktop", 1440, 900],
  ["laptop", 1366, 768],
  ["tablet", 768, 1024],
  ["mobile", 390, 844],
  ["mobile-small", 360, 800],
];
const FOLDER = { desktop: "desktop", laptop: "desktop", tablet: "tablet", mobile: "mobile", "mobile-small": "mobile" };
const PUBLIC = [
  "login", "forgot-password", "reset-password", "signup", "pricing", "demo", "guide",
  "privacy", "terms", "support", "feedback", "welcome", "live-guest", "no-such-page",
];
const demo = process.env.AUDIT_DEMO_PASSWORD;
const ROLES = [
  { role: "anonymous" },
  { role: "super_admin", email: "admin@example.com", password: process.env.AUDIT_ADMIN_PASSWORD },
  { role: "owner", email: "owner@demo.example.com", password: demo },
  { role: "school_admin", email: "admin@demo.example.com", password: demo },
  { role: "teacher", email: "teacher1@demo.example.com", password: demo },
  { role: "student", email: "student1@demo.example.com", password: demo },
  { role: "parent", email: "parent1@demo.example.com", password: demo },
  { role: "auditor", email: "auditor@demo.example.com", password: demo },
];
const wanted = process.env.AUDIT_ROLES?.split(",");

const clean = (text) => text.replace(/\?[^\s'"]*/g, "?…").replace(/eyJ[\w.-]+/g, "<token>").slice(0, 400);

/** Waits for the page's own loading messages to go, then for two quiet frames. */
async function settle(page) {
  await page.waitForLoadState("networkidle", { timeout: 15_000 }).catch(() => {});
  await page
    .waitForFunction(() => !/در حال بارگذاری…/.test(document.body.innerText), null, { timeout: 10_000 })
    .catch(() => {});
  await page.evaluate(() => document.fonts.ready.then(() => undefined));
}

/** Layout facts a screenshot alone does not prove. */
function inspect() {
  const width = document.documentElement.clientWidth;
  const visible = (el) => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden";
  const label = (el) =>
    `${el.tagName.toLowerCase()}${el.id ? `#${el.id}` : ""} "${(el.getAttribute("aria-label") ?? el.textContent ?? "").trim().slice(0, 40)}"`;
  const scrolls = (el) => {
    for (let p = el.parentElement; p; p = p.parentElement) {
      if (/(auto|scroll|hidden)/.test(getComputedStyle(p).overflowX)) return true;
    }
    return false;
  };
  const all = [...document.body.querySelectorAll("*")].filter(visible);
  return {
    title: document.title,
    lang: document.documentElement.lang,
    dir: document.documentElement.dir,
    font: getComputedStyle(document.body).fontFamily.split(",")[0],
    fontLoaded: document.fonts.check('16px "Vazirmatn Variable"', "سلام"),
    headings: [...document.querySelectorAll("h1,h2,h3,h4")].filter(visible).map((h) => h.tagName).join(" "),
    height: document.documentElement.scrollHeight,
    overflowX: Math.max(0, document.documentElement.scrollWidth - width),
    overflowing: all
      .filter((el) => {
        const r = el.getBoundingClientRect();
        return (r.right > width + 1 || r.left < -1) && !scrolls(el);
      })
      .slice(0, 5)
      .map(label),
    smallTargets: all
      .filter((el) => el.matches("button,a[href],input:not([type=hidden]),select"))
      .filter((el) => {
        const r = el.getBoundingClientRect();
        return r.height < 24 && !(el.matches("a") && el.closest("p,li"));
      })
      .slice(0, 8)
      .map(label),
    brokenImages: [...document.images].filter((i) => i.complete && i.naturalWidth === 0).length,
    rawErrors: /Traceback|undefined is not|\[object Object\]|NaN|Invalid Date/.test(document.body.innerText),
    text: document.body.innerText.trim().slice(0, 160),
  };
}

const rows = [];
const browser = await chromium.launch({
  executablePath: process.env.AUDIT_CHROME || undefined,
});
for (const who of ROLES) {
  if (wanted && !wanted.includes(who.role)) continue;
  const context = await browser.newContext({
    locale: "fa-IR",
    timezoneId: "Asia/Tehran",
    bypassCSP: false,
    viewport: { width: 1440, height: 900 },
  });
  const page = await context.newPage();
  let events = [];
  page.on("console", (m) => {
    if (m.type() === "error" || m.type() === "warning") events.push(`console.${m.type()}: ${clean(m.text())}`);
  });
  page.on("pageerror", (e) => events.push(`pageerror: ${clean(String(e))}`));
  page.on("requestfailed", (r) => events.push(`failed: ${r.method()} ${clean(new URL(r.url()).pathname)} ${r.failure()?.errorText}`));
  page.on("response", (r) => {
    if (r.status() >= 400) events.push(`http ${r.status()}: ${r.request().method()} ${clean(new URL(r.url()).pathname)}`);
  });

  let paths = PUBLIC.map((p) => [p, `/${p}`]);
  if (who.email) {
    await page.goto(`${base}/login`);
    await page.getByLabel("ایمیل").fill(who.email);
    await page.getByLabel("رمز عبور").fill(who.password ?? "");
    await page.getByRole("button", { name: "ورود" }).click();
    await page.getByRole("heading", { name: "پیشخوان" }).waitFor({ timeout: 30_000 });
    const tenant = await page.locator('a[href^="/t/"]').first().getAttribute("href").catch(() => null);
    paths = [["dashboard", "/"], ["admin", "/admin"], ["learn", "/learn"]];
    if (tenant && who.role !== "super_admin") paths.push(["workspace", tenant], ["billing", `${tenant}/billing`]);
  }

  for (const theme of ["light", "dark"]) {
    await page.emulateMedia({ colorScheme: theme });
    for (const [name, url] of paths) {
      events = [];
      await page.setViewportSize({ width: 1440, height: 900 });
      const started = Date.now();
      const response = await page.goto(base + url, { waitUntil: "load" });
      await settle(page);
      const loadMs = Date.now() - started;
      for (const [device, width, height] of VIEWPORTS) {
        await page.setViewportSize({ width, height });
        await page.waitForTimeout(150);
        const facts = await page.evaluate(inspect);
        let axe = [];
        if (device === "desktop" || device === "mobile") {
          // Through the debugger, so the page's own Content-Security-Policy stays in force.
          await page.evaluate(axeSource);
          axe = await page.evaluate(async () => {
            const result = await window.axe.run(document, { resultTypes: ["violations"] });
            return result.violations.map((v) => ({
              id: v.id,
              impact: v.impact,
              count: v.nodes.length,
              nodes: v.nodes.slice(0, 4).map((n) => n.target.join(" ")),
              why: v.nodes[0]?.failureSummary?.split("\n")[1]?.trim(),
            }));
          });
        }
        const file = path.join("screenshots", FOLDER[device], `${who.role}__${name}__${width}x${height}__${theme}.png`);
        await mkdir(path.dirname(path.join(out, file)), { recursive: true });
        await page.screenshot({ path: path.join(out, file), fullPage: facts.height < 12_000 });
        rows.push({
          role: who.role, page: name, device, size: `${width}x${height}`, theme,
          status: response?.status(), finalPath: new URL(page.url()).pathname.replace(/[0-9a-f-]{36}/g, "{id}"),
          loadMs, ...facts, axe, events: device === "desktop" ? [...events] : [], screenshot: file.replaceAll("\\", "/"),
        });
      }
      console.log(who.role, theme, name, response?.status(), `${loadMs}ms`, events.length, "events");
    }
  }
  await context.close();
  await mkdir(path.join(out, "reports"), { recursive: true });
  await writeFile(path.join(out, "reports", `crawl-${who.role}.json`), JSON.stringify(rows.filter((r) => r.role === who.role), null, 1));
}
await browser.close();
