const cacheName = "asyncclinic-react-BUNDLE_HASH";
const assets = [
  "/static/app.js?v=BUNDLE_HASH",
  "/static/app.css?v=BUNDLE_HASH",
  "/static/icon.svg",
  "/static/dm-sans.woff2",
  "/static/icon-192.png",
  "/static/icon-512.png",
  "/static/manifest.webmanifest",
  "/static/portal.webmanifest",
  "/desk",
  "/portal",
  "/care",
];
self.addEventListener("install", (e) =>
  e.waitUntil(
    caches
      .open(cacheName)
      .then((c) => c.addAll(assets))
      .then(() => self.skipWaiting()),
  ),
);
self.addEventListener("activate", (e) =>
  e.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter((k) => k.startsWith("asyncclinic-") && k !== cacheName)
            .map((k) => caches.delete(k)),
        ),
      )
      .then(() => self.clients.claim()),
  ),
);
self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url);
  if (
    e.request.method !== "GET" ||
    u.origin !== location.origin ||
    !assets.includes(u.pathname + u.search)
  )
    return;
  e.respondWith(
    (async () => {
      const cached = await caches.match(e.request);
      if (e.request.mode === "navigate")
        return fetch(e.request).catch(() => cached);
      return cached || fetch(e.request);
    })(),
  );
});
self.addEventListener("push", (e) => {
  const msg = e.data?.json()?.data;
  if (!/^(?:\/c\/org-[a-f0-9]{12}\/)?(?:portal|care|desk)$/.test(msg?.area))
    return;
  e.waitUntil(
    self.registration.showNotification("AsyncEHR", {
      body:
        msg.kind === "reminder"
          ? "You have a reminder. Sign in for details."
          : "An update is available. Sign in for details.",
      icon: "/static/icon-192.png",
      data: msg.area,
    }),
  );
});
self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  e.waitUntil(
    self.clients.openWindow(
      e.notification.data.startsWith("/c/")
        ? e.notification.data
        : e.notification.data === "portal"
          ? "/portal"
          : e.notification.data === "desk"
            ? "/desk"
            : "/care",
    ),
  );
});
