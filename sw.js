/*
 * Litera service worker: keeps the interface (and on the phone app, the
 * engine) available offline. Never caches OCR requests; model files are
 * cached by static/local/local.js itself.
 */
const CACHE = "litera-ff5b5920b8";
const SHELL = ["./", "static/app.css", "static/app.js", "manifest.webmanifest", "static/icons/icon-64.png", "static/icons/icon-192.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

// Over HTTPS (the phone app) pages are made cross-origin isolated, which lets
// the on-device engine use several processor cores (SharedArrayBuffer).
// Everything the page loads is its own, so nothing else is affected.
const ISOLATE = location.protocol === "https:";
function isolated(res) {
  if (!ISOLATE || !res || res.status === 0 || res.type === "opaqueredirect") return res;
  const headers = new Headers(res.headers);
  headers.set("Cross-Origin-Embedder-Policy", "require-corp");
  headers.set("Cross-Origin-Opener-Policy", "same-origin");
  return new Response(res.body, { status: res.status, statusText: res.statusText, headers });
}

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin
      || url.pathname.includes("/api/") || url.pathname.includes("/models/")) return;
  e.respondWith(
    fetch(e.request)
      .then((res) => {
        if (res.ok) {
          const copy = res.clone();
          caches.open(CACHE).then((c) => c.put(e.request, copy));
        }
        return isolated(res);
      })
      .catch(() => caches.match(e.request).then(isolated))
  );
});
