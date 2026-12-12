// UNIMED AI service worker.
// Keeps the first-aid guides available with no internet connection.
// Private data (screenings, profiles, anything else under /api/) is never cached.
//
// Bump VERSION whenever first-aid pages, styles or scripts change, so phones fetch the new copies.
const VERSION = "unimed-2026-12-12a";
const CACHE = `${VERSION}-static`;

const PRECACHE = [
  "/first-aid/",
  "/first-aid/guide/",
  "/sos/",
  "/medical-id/",
  "/care/",
  "/offline/",
  "/manifest.webmanifest",
  "/assets/css/main.css",
  "/assets/fonts/atkinson-400-normal.woff2",
  "/assets/fonts/atkinson-400-italic.woff2",
  "/assets/fonts/atkinson-600-normal.woff2",
  "/assets/fonts/atkinson-800-normal.woff2",
  "/assets/img/favicon.svg",
  "/assets/js/api.js",
  "/assets/js/ui.js",
  "/assets/js/icons.js",
  "/assets/js/shell.js",
  "/assets/js/contacts.js",
  "/assets/js/first-aid-ui.js",
  "/assets/js/device-card.js",
  "/assets/js/runtime-config.js",
  "/assets/js/native.js",
  "/assets/js/care-ui.js",
  "/assets/js/pages/public.js",
  "/assets/js/pages/first-aid.js",
  "/assets/js/pages/first-aid-guide.js",
  "/assets/js/pages/sos.js",
  "/assets/js/pages/medical-id.js",
  "/assets/js/pages/care.js",
  "/api/health/config/",
  "/api/health/first-aid/",
  "/api/care/facilities/",
];

// Public API responses that are safe to keep on the device.
const CACHEABLE_API = [/^\/api\/health\/first-aid\//, /^\/api\/health\/config\/$/, /^\/api\/care\/facilities\/$/];

// Pages that must open with no connection: first aid, SOS, the medical ID card and the list of places to get care.
const OFFLINE_PAGES = ["/first-aid/", "/sos/", "/medical-id/", "/care/"];

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    await cache.addAll(PRECACHE);
    // Save every guide in full, from a single request, so any of them opens offline.
    try {
      const response = await fetch("/api/health/first-aid/?full=1");
      const guides = await response.json();
      await Promise.all(guides.map((g) => cache.put(
        `/api/health/first-aid/${g.code}/`,
        new Response(JSON.stringify(g), { headers: { "Content-Type": "application/json" } }),
      )));
    } catch {
      // The guides will be saved as they're opened instead.
    }
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)));
    await self.clients.claim();
  })());
});

async function networkFirst(request, cacheKey) {
  const cache = await caches.open(CACHE);
  try {
    const response = await fetch(request);
    if (response.ok) cache.put(cacheKey || request, response.clone());
    return response;
  } catch (err) {
    // ignoreVary: Django marks responses "Vary: Cookie", which would otherwise stop saved copies matching.
    const cached = await cache.match(cacheKey || request, { ignoreVary: true, ignoreSearch: !!cacheKey });
    if (cached) return cached;
    throw err;
  }
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // Pages: always try the network; offline, fall back to a saved first-aid page or the offline page.
  if (request.mode === "navigate") {
    const isFirstAid = OFFLINE_PAGES.some((p) => url.pathname.startsWith(p));
    event.respondWith((async () => {
      try {
        return isFirstAid ? await networkFirst(request, url.pathname) : await fetch(request);
      } catch {
        const cache = await caches.open(CACHE);
        return (await cache.match(url.pathname, { ignoreVary: true })) || (await cache.match("/offline/", { ignoreVary: true }));
      }
    })());
    return;
  }

  if (url.pathname.startsWith("/api/")) {
    if (CACHEABLE_API.some((re) => re.test(url.pathname))) event.respondWith(networkFirst(request));
    return; // everything else under /api/ goes straight to the network, never cached
  }

  if (url.pathname.startsWith("/assets/fonts/")) {
    event.respondWith(caches.match(request, { ignoreVary: true }).then((hit) => hit || networkFirst(request)));
    return;
  }

  if (url.pathname.startsWith("/assets/") || url.pathname === "/manifest.webmanifest") {
    event.respondWith(networkFirst(request));
  }
});
