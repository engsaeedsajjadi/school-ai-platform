// Lab performance of real pages of a locally running stack (median of 3 cold loads).
//   node ui-audit/perf.mjs <out-dir>    env: AUDIT_BASE_URL, AUDIT_*_PASSWORD, AUDIT_CHROME
// Desktop: 1440x900, no throttling. Mobile: 390x844, CPU 4x slower, 1.6 Mbit/s down, 150 ms RTT.
import { mkdirSync, writeFileSync } from "node:fs";
import { chromium } from "@playwright/test";

const base = process.env.AUDIT_BASE_URL ?? "http://localhost:8080";
if (!/^http:\/\/(localhost|127\.0\.0\.1)(:|$)/.test(base)) throw new Error("local hosts only");
const out = process.argv[2];
const demo = process.env.AUDIT_DEMO_PASSWORD;
const browser = await chromium.launch({ executablePath: process.env.AUDIT_CHROME });
const median = (a) => [...a].sort((x, y) => x - y)[Math.floor(a.length / 2)];

async function session(email, password) {
  const c = await browser.newContext({ locale: "fa-IR" });
  if (email) {
    const p = await c.newPage();
    await p.goto(`${base}/login`);
    await p.getByLabel("ایمیل").fill(email);
    await p.getByLabel("رمز عبور", { exact: true }).fill(password);
    await p.getByRole("button", { name: "ورود", exact: true }).click();
    await p.waitForURL(`${base}/`);
    const href = await p.locator('a[href^="/t/"]').first().getAttribute("href", { timeout: 5000 }).catch(() => null);
    await p.close();
    return { c, home: href };
  }
  return { c, home: null };
}

async function measure(context, path, mobile) {
  const page = await context.newPage();
  await page.setViewportSize(mobile ? { width: 390, height: 844 } : { width: 1440, height: 900 });
  const cdp = await context.newCDPSession(page);
  await cdp.send("Network.enable");
  await cdp.send("Network.setCacheDisabled", { cacheDisabled: true });
  await cdp.send("Network.setBypassServiceWorker", { bypass: true });
  if (mobile) {
    await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });
    await cdp.send("Network.emulateNetworkConditions", { offline: false, latency: 150, downloadThroughput: 200_000, uploadThroughput: 94_000 });
  }
  const open = new Set();
  let quiet = Date.now();
  cdp.on("Network.requestWillBeSent", (e) => { open.add(e.requestId); quiet = Date.now(); });
  for (const ev of ["Network.loadingFinished", "Network.loadingFailed"]) cdp.on(ev, (e) => { open.delete(e.requestId); quiet = Date.now(); });
  // An error answer whose body the page never reads does not always report "finished".
  cdp.on("Network.responseReceived", (e) => { if (e.response.status >= 400) { open.delete(e.requestId); quiet = Date.now(); } });
  let js = 0, img = 0, total = 0, requests = 0;
  const kinds = new Map();
  const api = [];
  cdp.on("Network.responseReceived", (e) => kinds.set(e.requestId, { type: e.type, url: e.response.url, t: e.response.timing }));
  cdp.on("Network.loadingFinished", (e) => {
    const k = kinds.get(e.requestId);
    requests += 1;
    total += e.encodedDataLength;
    if (k?.type === "Script") js += e.encodedDataLength;
    if (k?.type === "Image") img += e.encodedDataLength;
    if (k?.url.includes("/api/v1/") && k.t) api.push({ path: new URL(k.url).pathname.replace(/[0-9a-f-]{36}/g, "{id}"), ms: Math.round(k.t.receiveHeadersEnd - k.t.sendEnd) });
  });
  await page.addInitScript(() => {
    window.__m = { lcp: 0, cls: 0, inp: 0, long: 0 };
    new PerformanceObserver((l) => l.getEntries().forEach((e) => (window.__m.lcp = e.startTime))).observe({ type: "largest-contentful-paint", buffered: true });
    new PerformanceObserver((l) => l.getEntries().forEach((e) => { if (!e.hadRecentInput) window.__m.cls += e.value; })).observe({ type: "layout-shift", buffered: true });
    new PerformanceObserver((l) => l.getEntries().forEach((e) => { if (e.interactionId) window.__m.inp = Math.max(window.__m.inp, e.duration); })).observe({ type: "event", durationThreshold: 16, buffered: true });
    new PerformanceObserver((l) => l.getEntries().forEach((e) => (window.__m.long += Math.max(0, e.duration - 50)))).observe({ type: "longtask", buffered: true });
  });
  const started = Date.now();
  await page.goto(base + path, { waitUntil: "load" });
  while (Date.now() - started < 40_000 && (open.size > 0 || Date.now() - quiet < 500)) await page.waitForTimeout(50);
  const settled = quiet;
  await page.getByText("در حال بارگذاری…").first().waitFor({ state: "hidden", timeout: 30_000 }).catch(() => {});
  const ready = settled - started; // last network activity
  const cls = await page.evaluate(() => window.__m.cls);
  // A real interaction that changes nothing: never press a preference, it is saved to the account.
  await page.keyboard.press("Tab");
  await page.locator("h1").first().click();
  await page.waitForTimeout(600);
  const m = await page.evaluate(() => {
    const n = performance.getEntriesByType("navigation")[0];
    const fcp = performance.getEntriesByName("first-contentful-paint")[0];
    return { ...window.__m, ttfb: n.responseStart, fcp: fcp?.startTime ?? 0 };
  });
  await page.close();
  return { ...m, cls, ready, js, img, total, requests, api };
}

const targets = [
  ["anonymous", null, null, [["login", "/login"], ["welcome", "/welcome"], ["pricing", "/pricing"]]],
  ["super_admin", "admin@example.com", process.env.AUDIT_ADMIN_PASSWORD, [["dashboard", "/"], ["admin", "/admin"]]],
  ["owner", "owner@demo.example.com", demo, [["dashboard", "/"], ["workspace", "HOME"], ["billing", "HOME/billing"]]],
  ["teacher", "teacher1@demo.example.com", demo, [["workspace", "HOME"]]],
  ["student", "student1@demo.example.com", demo, [["workspace", "HOME"], ["learn", "/learn"]]],
  ["parent", "parent1@demo.example.com", demo, [["workspace", "HOME"]]],
];
const rows = [];
const apiTimes = new Map();
for (const [role, email, password, pages] of targets) {
  const { c, home } = await session(email, password);
  for (const mobile of [false, true])
    for (const [name, p] of pages) {
      const runs = [];
      for (let i = 0; i < 3; i++) runs.push(await measure(c, p.replace("HOME", home ?? ""), mobile));
      const row = { role, page: name, device: mobile ? "mobile" : "desktop" };
      for (const k of ["ttfb", "fcp", "lcp", "cls", "inp", "long", "ready", "js", "img", "total", "requests"]) row[k] = k === "cls" ? +median(runs.map((r) => r[k])).toFixed(3) : Math.round(median(runs.map((r) => r[k])));
      rows.push(row);
      if (!mobile) for (const r of runs) for (const a of r.api) apiTimes.set(a.path, [...(apiTimes.get(a.path) ?? []), a.ms]);
      console.log(JSON.stringify(row));
    }
  await c.close();
}
await browser.close();
const api = [...apiTimes].map(([path, ms]) => ({ path, calls: ms.length, median: median(ms), max: Math.max(...ms) })).sort((a, b) => b.median - a.median);
mkdirSync(`${out}/reports`, { recursive: true });
writeFileSync(`${out}/reports/performance.json`, JSON.stringify({ rows, api }, null, 1));
console.log("slowest API", JSON.stringify(api.slice(0, 12)));
