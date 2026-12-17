// Service worker de INGROMA Ingrowind: deja la app instalable y usable sin conexión, incluido el motor de Python
// (Pyodide, unos 12 MB) y el código de cálculo. matplotlib (esquemas 2D) se guarda la primera vez que se pide.
// - Páginas (navegación): red primero; si falla, la copia guardada.
// - py/ingrowind.zip: red primero (así llega el cálculo corregido); si falla, la copia guardada.
// - Resto de archivos propios (js, css, pyodide, íconos): copia guardada primero, se completa en la primera visita.
// Subir VERSION fuerza a los dispositivos a descartar lo guardado.
const VERSION = 'ingrowind-v2';
// Todas las herramientas comparten dominio (y almacenamiento): al actualizarse, cada una borra solo SUS copias viejas
// (las que empiezan con «ingrowind-v»), nunca las de las otras herramientas, las del menú ni el clima guardado de Solar.
const PREFIJO = 'ingrowind-v';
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

const redPrimero = (req, clave) =>
  fetch(req)
    .then((r) => { if (r.ok) { const copia = r.clone(); caches.open(VERSION).then((c) => c.put(clave || req, copia)); } return r; })
    .catch(() => caches.match(clave || req));

self.addEventListener('fetch', (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== self.location.origin || !url.pathname.startsWith(BASE)) return;

  if (req.mode === 'navigate') return e.respondWith(redPrimero(req, BASE));
  if (url.pathname.endsWith('/py/ingrowind.zip')) return e.respondWith(redPrimero(req));

  e.respondWith(
    caches.match(req).then((hit) => hit || fetch(req).then((r) => {
      if (r.ok) { const copia = r.clone(); caches.open(VERSION).then((c) => c.put(req, copia)); }
      return r;
    })),
  );
});
