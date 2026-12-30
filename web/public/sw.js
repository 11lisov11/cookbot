const CACHE_NAME = "cookbot-pwa-v2";
const APP_SHELL = [
  "/",
  "/pitch/",
  "/cookbot-kitchen-hero.png",
  "/manifest.webmanifest",
  "/icon.svg"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(APP_SHELL)).then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") {
    return;
  }
  const url = new URL(event.request.url);
  const dynamicPaths = [
    "/health",
    "/state",
    "/camera",
    "/estop",
    "/home",
    "/calibration",
    "/joints",
    "/gripper",
    "/ai",
    "/recipes",
    "/workspace",
    "/logs",
    "/ws"
  ];
  if (dynamicPaths.some((path) => url.pathname.startsWith(path))) {
    return;
  }
  event.respondWith(
    fetch(event.request)
      .then((response) => {
        const copy = response.clone();
        caches.open(CACHE_NAME).then((cache) => cache.put(event.request, copy));
        return response;
      })
      .catch(() => caches.match(event.request).then((cached) => cached || caches.match("/")))
  );
});
