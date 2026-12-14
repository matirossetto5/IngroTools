// Service worker de INGROMA Entrepisos: deja la app instalable y usable sin conexión.
// - Páginas (navegación): red primero, y si falla, la copia guardada.
// - Resto de archivos propios (js, css, imágenes con hash): copia guardada primero, se completa en la primera visita.
// Subir VERSION fuerza a los celulares a descartar lo guardado.
const VERSION = 'entrepisos-v1b';
// Todas las herramientas comparten dominio (y almacenamiento): al actualizarse, cada una borra solo SUS copias viejas
// (las que empiezan con «entrepisos-v»), nunca las de las otras herramientas, las del menú ni el clima guardado de Solar.
const PREFIJO = 'entrepisos-v';
const BASE = new URL('./', self.location).pathname;

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll([BASE, BASE + 'manifest.webmanifest', BASE + 'icons/icon-192.png'])));
  self.skipWaiting();
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys().then((ks) => Promise.all(ks.filter((k) => k.startsWith(PREFIJO) && k !== VERSION).map((k) => caches.delete(k)))).then(() => self.clients.claim()),
  );
});

self.addEventListener('fetch', (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== self.location.origin || !url.pathname.startsWith(BASE)) return;

  if (req.mode === 'navigate') {
    e.respondWith(
      fetch(req)
        .then((r) => { const copia = r.clone(); caches.open(VERSION).then((c) => c.put(BASE, copia)); return r; })
        .catch(() => caches.match(BASE)),
    );
    return;
  }

  e.respondWith(
    caches.match(req).then((hit) => hit || fetch(req).then((r) => {
      if (r.ok) { const copia = r.clone(); caches.open(VERSION).then((c) => c.put(req, copia)); }
      return r;
    })),
  );
});
