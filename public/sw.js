// Guarda só a "casca" do app (para abrir rápido e sem internet). A API nunca é guardada.
const CACHE = "jarvis-6.6";
const CASCA = ["/", "/app.css", "/app.js", "/avisos.js", "/teclado.js", "/orbe.js", "/luzes.css", "/luzes.js", "/manifest.webmanifest", "/icone-192.png"];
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

// Lembretes: o iPhone exige que todo push mostre uma notificação
const janelas = () => self.clients.matchAll({ type: "window", includeUncontrolled: true });
self.addEventListener("push", (ev) => {
  let d = {};
  try { d = ev.data.json(); } catch { /* sem dados: aviso genérico */ }
  ev.waitUntil(Promise.all([
    self.registration.showNotification(d.titulo || "Jarvis", { body: d.texto || "Lembrete", icon: "/icone-192.png", tag: d.tag }),
    janelas().then((js) => js.forEach((j) => j.postMessage("lembrete"))),
  ]));
});
self.addEventListener("notificationclick", (ev) => {
  ev.notification.close();
  ev.waitUntil(janelas().then((js) => (js.length ? js[0].focus() : self.clients.openWindow("/"))));
});
