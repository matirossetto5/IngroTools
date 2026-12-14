// Service worker del menú de IngroTools. Solo guarda el menú (la raíz); cada herramienta (/entrepisos/, /hydra/, /wind/,
// /fundar/, /cz/, /solar/) tiene el suyo, con su propia copia sin conexión. Subir VERSION fuerza a descartar lo guardado.
const VERSION = 'ingrotools-menu-v4';
const PROPIOS = ['icons/', 'img/', 'manifest.webmanifest'];
const BASE = new URL('./', self.location).pathname;

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll([BASE, BASE + 'manifest.webmanifest', BASE + 'icons/icon-192.png', BASE + 'img/logo_blanco.png'])));
  self.skipWaiting();
});
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k.startsWith('ingrotools-menu') && k !== VERSION).map((k) => caches.delete(k))))
    .then(() => self.clients.claim())
    // Antes la raíz era Entrepisos: una pestaña con esa página vieja se recarga sola para mostrar el menú.
    .then(() => self.clients.matchAll({ type: 'window' }))
    .then((cs) => cs.forEach((c) => { const r = new URL(c.url).pathname; if (r === BASE || r === BASE + 'index.html') c.navigate(c.url); })));
});
self.addEventListener('fetch', (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== self.location.origin) return;
  const ruta = url.pathname.slice(BASE.length);
  const esMenu = req.mode === 'navigate' && (ruta === '' || ruta === 'index.html');
  if (!esMenu && !PROPIOS.some((p) => ruta.startsWith(p))) return; // las herramientas no pasan por acá
  e.respondWith(fetch(req).then((r) => { if (r.ok) { const copia = r.clone(); caches.open(VERSION).then((c) => c.put(esMenu ? BASE : req, copia)); } return r; })
    .catch(() => caches.match(esMenu ? BASE : req)));
});
