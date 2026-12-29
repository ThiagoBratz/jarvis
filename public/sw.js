// Guarda só a "casca" do app (para abrir rápido e sem internet). A API nunca é guardada.
const CACHE = "jarvis-6.3";
const CASCA = ["/", "/app.css", "/app.js", "/teclado.js", "/orbe.js", "/manifest.webmanifest", "/icone-192.png"];
self.addEventListener("install", (ev) => { ev.waitUntil(caches.open(CACHE).then((c) => c.addAll(CASCA)).then(() => self.skipWaiting())); });
self.addEventListener("activate", (ev) => {
  ev.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", (ev) => {
  const url = new URL(ev.request.url);
  if (ev.request.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api/")) return;
  // Internet primeiro (versão nova do app aparece logo); sem internet, a cópia guardada
  ev.respondWith(fetch(ev.request).then((r) => {
    if (r.ok) { const copia = r.clone(); caches.open(CACHE).then((c) => c.put(ev.request, copia)); }
    return r;
  }).catch(() => caches.match(ev.request)));
});
