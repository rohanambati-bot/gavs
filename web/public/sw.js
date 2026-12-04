/*
  Har Gram Hisab service worker: the owner app keeps working when the network drops.
  - Pages and API reads: network first, and the last copy when offline (the owner still sees his open jobs).
  - Built assets (/_next/static): cache first; their names change with every build.
  - Writes are never cached or replayed here: the app queues "issue job" and "log return" itself, with an
    Idempotency-Key, and sends them in order when the network is back, through the same server checks.
  Live updates (/api/stream), calls and uploads always go to the network.
*/
const VERSION = "hgh-v1";
const PAGES = `${VERSION}-pages`;
const API = `${VERSION}-api`;
const STATIC = `${VERSION}-static`;
const SKIP = ["/api/stream", "/api/telephony/", "/api/calls/", "/api/uploads/", "/api/demo/"];

self.addEventListener("install", () => self.skipWaiting());

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    for (const key of await caches.keys()) if (!key.startsWith(VERSION)) await caches.delete(key);
    await self.clients.claim();
  })());
});

self.addEventListener("message", (event) => {
  // Logging out wipes the cached copies of the shop's data from this phone.
  if (event.data === "logout") event.waitUntil(caches.delete(API).then(() => caches.delete(PAGES)));
});

async function networkFirst(request, cacheName) {
  const cache = await caches.open(cacheName);
  try {
    const response = await fetch(request);
    if (response.ok && response.type === "basic") cache.put(request, response.clone());
    return response;
  } catch (err) {
    const hit = await cache.match(request, { ignoreVary: true });
    if (hit) return hit;
    if (request.mode === "navigate") {
      const home = await cache.match("/", { ignoreVary: true });
      if (home) return home;
    }
    throw err;
  }
}

async function cacheFirst(request) {
  const cache = await caches.open(STATIC);
  const hit = await cache.match(request);
  if (hit) return hit;
  const response = await fetch(request);
  if (response.ok) cache.put(request, response.clone());
  return response;
}

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;
  if (SKIP.some((p) => url.pathname.startsWith(p))) return;
  if (request.headers.get("accept")?.includes("text/event-stream")) return;
  if (url.pathname.startsWith("/_next/static/") || url.pathname.startsWith("/intro/") || url.pathname === "/icon.svg") {
    event.respondWith(cacheFirst(request));
  } else if (url.pathname.startsWith("/api/")) {
    event.respondWith(networkFirst(request, API));
  } else if (request.mode === "navigate") {
    event.respondWith(networkFirst(request, PAGES));
  }
});
