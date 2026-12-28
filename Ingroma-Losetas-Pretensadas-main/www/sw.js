// Service worker de INGROMA Entrepisos: deja la app instalable y usable sin conexión.
// Generado por shared/web/preparar.mjs a partir de shared/web/plantillas/sw.js: no editar acá.
// - Páginas (navegación) y código de cálculo (py/*.zip): red primero, así llega lo corregido; si falla o tarda, la copia guardada.
// - Resto de archivos propios (js, css, Pyodide, íconos): copia guardada primero, se completa en la primera visita.
// VERSION cambia sola cuando cambian Pyodide, sus paquetes o los archivos sin huella en el nombre: ahí se descarta lo guardado.
const VERSION = 'entrepisos-vd856a0ce3d';
// Todas las herramientas comparten dominio (y almacenamiento): cada una borra solo SUS copias viejas (las que empiezan con
// PREFIJO), nunca las de las otras herramientas, las del menú ni el clima guardado de Solar.
const PREFIJO = 'entrepisos-v';
const BASE = new URL('./', self.location).pathname;
const ESPERA_MS = 5000; // con mala señal y copia guardada, no se espera más que esto

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll([BASE, BASE + 'manifest.webmanifest', BASE + 'icons/icon-192.png'])));
  self.skipWaiting();
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys().then((ks) => Promise.all(ks.filter((k) => k.startsWith(PREFIJO) && k !== VERSION).map((k) => caches.delete(k)))).then(() => self.clients.claim()),
  );
});

const pedirYGuardar = async (req, clave) => {
  const r = await fetch(req);
  if (r.ok) { const copia = r.clone(); caches.open(VERSION).then((c) => c.put(clave, copia)); }
  return r;
};
const guardada = async (clave) => (await caches.open(VERSION)).match(clave);

const redPrimero = async (req, clave) => {
  const red = pedirYGuardar(req, clave);
  const copia = await guardada(clave);
  if (!copia) return red;
  const r = await Promise.race([red.catch(() => null), new Promise((ok) => setTimeout(ok, ESPERA_MS, null))]);
  return r && r.ok ? r : copia;
};

self.addEventListener('fetch', (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== self.location.origin || !url.pathname.startsWith(BASE)) return;
  if (req.mode === 'navigate') return e.respondWith(redPrimero(req, BASE));
  if (url.pathname.startsWith(BASE + 'py/')) return e.respondWith(redPrimero(req, url.pathname));
  e.respondWith(guardada(req).then((hit) => hit || pedirYGuardar(req, req)));
});
