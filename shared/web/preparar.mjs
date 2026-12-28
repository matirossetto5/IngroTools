// Prepara public/ de la herramienta web desde la que se corre (`npm run preparar`), según su `ingro.json`:
//  - pyodide/      el intérprete de Python para el navegador (de node_modules) y las ruedas de vendor/. No se versiona.
//  - py-worker.js  el worker que corre el cálculo
//  - sw.js         el service worker (uso sin conexión)
import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, statSync, writeFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const plantillas = join(dirname(fileURLToPath(import.meta.url)), 'plantillas');
const raiz = process.cwd();
const publica = join(raiz, 'public');
const config = JSON.parse(readFileSync(join(raiz, 'ingro.json'), 'utf8'));
const huella = createHash('sha256');

const generar = (nombre, cambios) => {
  let t = readFileSync(join(plantillas, nombre), 'utf8');
  for (const [k, v] of Object.entries({ __NOMBRE__: config.nombre, ...cambios })) t = t.replaceAll(k, v);
  writeFileSync(join(publica, nombre), t);
  return t;
};

if (config.python) {
  const origen = join(raiz, 'node_modules', 'pyodide');
  const destino = join(publica, 'pyodide');
  if (!existsSync(origen)) throw new Error('Falta node_modules/pyodide: correr `npm install`.');
  mkdirSync(destino, { recursive: true });
  for (const f of ['pyodide.js', 'pyodide.asm.js', 'pyodide.asm.wasm', 'python_stdlib.zip', 'pyodide-lock.json']) copyFileSync(join(origen, f), join(destino, f));
  huella.update(JSON.parse(readFileSync(join(origen, 'package.json'), 'utf8')).version);
  const vendor = join(raiz, 'vendor');
  const ruedas = existsSync(vendor) ? readdirSync(vendor).filter((f) => f.endsWith('.whl')).sort() : [];
  for (const f of ruedas) { copyFileSync(join(vendor, f), join(destino, f)); huella.update(f); }
  huella.update(generar('py-worker.js', { __CONFIG__: JSON.stringify({ paquetes: [], ruedas: [], diferidos: {}, ...config.python }) }));
}

// Archivos sin huella en el nombre: si cambian, las copias guardadas en los dispositivos ya no sirven.
const SIN_CONTAR = new Set(['pyodide', 'py', 'sw.js', 'py-worker.js']);
const recorrer = (dir) => readdirSync(dir).sort().forEach((f) => {
  const ruta = join(dir, f);
  if (dir === publica && SIN_CONTAR.has(f)) return;
  if (statSync(ruta).isDirectory()) recorrer(ruta);
  else huella.update(ruta.slice(publica.length).replaceAll('\\', '/')).update(readFileSync(ruta));
});
recorrer(publica);
generar('sw.js', { __ID__: config.id, __VERSION__: `${config.id}-v${huella.update(readFileSync(join(plantillas, 'sw.js'))).digest('hex').slice(0, 10)}` });
console.log(`public/ lista: ${config.nombre}`);
