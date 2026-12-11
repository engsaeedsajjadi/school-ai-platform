/*
 * Service worker (ADR-0016). Keeps the learning page usable without a network:
 * - /learn and the static files it needs are cached, and any page opened offline falls back
 *   to /learn (the offline library);
 * - files a learner kept for offline use are served from Cache Storage under
 *   /offline-files/<version id>, with byte ranges so video and audio can seek;
 * - the API is never cached here: data lives encrypted in IndexedDB (lib/offline/store.ts).
 */

const VERSION = "v1";
const SHELL = `school-shell-${VERSION}`;
const FILES = "school-offline-files";
const OFFLINE_PAGE = "/learn";

async function cacheShell() {
  const cache = await caches.open(SHELL);
  const res = await fetch(OFFLINE_PAGE, { credentials: "same-origin", cache: "no-store" });
  if (!res.ok) return;
  const html = await res.clone().text();
  await cache.put(OFFLINE_PAGE, res);
  // The page's own scripts, styles and fonts, so it can start offline.
  const assets = new Set();
  for (const m of html.matchAll(/(?:src|href)="(\/_next\/static\/[^"]+)"/g)) assets.add(m[1]);
  await Promise.all(
    [...assets].map((url) =>
      fetch(url).then((r) => (r.ok ? cache.put(url, r) : undefined)).catch(() => undefined),
    ),
  );
}

self.addEventListener("install", (event) => {
  event.waitUntil(cacheShell().catch(() => undefined).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      for (const name of await caches.keys()) {
        if (name.startsWith("school-shell-") && name !== SHELL) await caches.delete(name);
      }
      await self.clients.claim();
    })(),
  );
});

self.addEventListener("message", (event) => {
  if (event.data && event.data.type === "refresh-shell") event.waitUntil(cacheShell().catch(() => undefined));
});

async function serveFile(request) {
  const cache = await caches.open(FILES);
  const url = new URL(request.url);
  const hit = await cache.match(url.pathname);
  if (!hit) return new Response("Not kept for offline use", { status: 404 });
  const expires = hit.headers.get("X-Offline-Expires");
  if (expires && Date.parse(expires) <= Date.now()) {
    await cache.delete(url.pathname);
    return new Response("Offline copy expired", { status: 410 });
  }
  const type = hit.headers.get("Content-Type") || "application/octet-stream";
  const blob = await hit.blob();
  const range = request.headers.get("Range");
  const base = {
    "Content-Type": type,
    "Accept-Ranges": "bytes",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-store",
  };
  const m = range && /^bytes=(\d*)-(\d*)$/.exec(range.trim());
  if (!m || (m[1] === "" && m[2] === "")) {
    return new Response(blob, { status: 200, headers: { ...base, "Content-Length": String(blob.size) } });
  }
  let start;
  let end;
  if (m[1] === "") {
    start = Math.max(blob.size - Number(m[2]), 0);
    end = blob.size - 1;
  } else {
    start = Number(m[1]);
    end = m[2] === "" ? blob.size - 1 : Math.min(Number(m[2]), blob.size - 1);
  }
  if (start >= blob.size || end < start) {
    return new Response(null, { status: 416, headers: { "Content-Range": `bytes */${blob.size}` } });
  }
  const part = blob.slice(start, end + 1);
  return new Response(part, {
    status: 206,
    headers: { ...base, "Content-Length": String(part.size), "Content-Range": `bytes ${start}-${end}/${blob.size}` },
  });
}

async function staticFirst(request) {
  const cache = await caches.open(SHELL);
  const hit = await cache.match(request);
  if (hit) return hit;
  const res = await fetch(request);
  if (res.ok) await cache.put(request, res.clone());
  return res;
}

async function page(request) {
  const url = new URL(request.url);
  try {
    const res = await fetch(request);
    if (res.ok && url.pathname === OFFLINE_PAGE) {
      const cache = await caches.open(SHELL);
      await cache.put(OFFLINE_PAGE, res.clone());
    }
    return res;
  } catch {
    const cache = await caches.open(SHELL);
    const shell = await cache.match(OFFLINE_PAGE);
    // Any other page opened offline goes to the offline library.
    if (shell && url.pathname !== OFFLINE_PAGE) return Response.redirect(OFFLINE_PAGE, 302);
    return (
      shell ||
      new Response("<!doctype html><meta charset=utf-8><title>آفلاین</title><p>اتصال برقرار نیست.</p>", {
        status: 503,
        headers: { "Content-Type": "text/html; charset=utf-8" },
      })
    );
  }
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/offline-files/")) {
    event.respondWith(serveFile(request));
    return;
  }
  if (url.pathname.startsWith("/api/")) return; // never cached here
  if (url.pathname.startsWith("/_next/static/")) {
    event.respondWith(staticFirst(request));
    return;
  }
  if (request.mode === "navigate") {
    event.respondWith(page(request));
  }
});

// Background Sync (where supported): wake an open page to send its queue.
self.addEventListener("sync", (event) => {
  if (event.tag !== "school-sync") return;
  event.waitUntil(
    self.clients.matchAll({ type: "window" }).then((clients) => {
      for (const c of clients) c.postMessage({ type: "sync" });
    }),
  );
});
