// MY CONNECT PWA Service Worker
// SECURITY POLICY: Cache ONLY static application shell assets.
// NEVER cache /api/*, WebSocket traffic, auth tokens, CRM records, or call recordings.

const CACHE_NAME = "myconnect-shell-v2";
const SHELL_ASSETS = ["/offline.html", "/manifest.webmanifest", "/icons/icon-192.svg", "/icons/icon-512.svg"];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(SHELL_ASSETS)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  const url = new URL(req.url);

  if (req.method !== "GET") return;

  // Network-only for all API, auth, recordings, localhost dev assets, and non-same-origin requests
  const isLocalDev = url.hostname === "localhost" || url.hostname === "127.0.0.1";
  if (
    isLocalDev ||
    url.origin !== self.location.origin ||
    url.pathname.startsWith("/api/") ||
    url.pathname.startsWith("/login")
  ) {
    return;
  }

  // Network-first for static Next.js build assets and PWA icons
  if (url.pathname.startsWith("/_next/static/") || url.pathname.startsWith("/icons/")) {
    event.respondWith(
      fetch(req)
        .then((resp) => {
          if (resp.ok) {
            const copy = resp.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
          }
          return resp;
        })
        .catch(() => caches.match(req))
    );
    return;
  }

  // Navigation requests fall back to offline shell when network is unavailable
  if (req.mode === "navigate") {
    event.respondWith(
      fetch(req).catch(() => caches.match("/offline.html"))
    );
  }
});
