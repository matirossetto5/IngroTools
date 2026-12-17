// Copia el intérprete de Python para el navegador (Pyodide) a public/pyodide. No se versiona: sale de node_modules.
// Además copia las ruedas de vendor/ (numpy, pandas, scipy y pvlib, que el motor necesita): la red de desarrollo no siempre llega al
// CDN de Pyodide y así la app tampoco depende de él en producción.
import { copyFileSync, mkdirSync, existsSync, readdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const raiz = join(dirname(fileURLToPath(import.meta.url)), '..');
const origen = join(raiz, 'node_modules', 'pyodide');
const destino = join(raiz, 'public', 'pyodide');
if (!existsSync(origen)) throw new Error('Falta node_modules/pyodide: correr `npm install`.');
mkdirSync(destino, { recursive: true });
for (const f of ['pyodide.js', 'pyodide.asm.js', 'pyodide.asm.wasm', 'python_stdlib.zip', 'pyodide-lock.json']) {
  copyFileSync(join(origen, f), join(destino, f));
}
const vendor = join(raiz, 'vendor');
if (existsSync(vendor)) for (const f of readdirSync(vendor).filter((x) => x.endsWith('.whl'))) copyFileSync(join(vendor, f), join(destino, f));
console.log('Pyodide copiado a public/pyodide');
