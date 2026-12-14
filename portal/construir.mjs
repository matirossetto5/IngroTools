// Arma el sitio único de IngroTools en portal/dist: el menú en la raíz y cada herramienta en su carpeta
// (/entrepisos, /hydra, /wind, /fundar, /cz, /solar), todas con el mismo login (mismo dominio). Cada una se compila con su propio
// `npm run build:web` (modo firebase: con login) y se copia entera: no se toca su código.
//   node construir.mjs            compila todo y arma dist/
//   node construir.mjs --sin-build  solo copia lo ya compilado (dist-web de cada app)
import { cpSync, existsSync, mkdirSync, rmSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { spawnSync } from 'node:child_process';

const aqui = dirname(fileURLToPath(import.meta.url));
const repo = join(aqui, '..');
const APPS = [
  ['entrepisos', 'Ingroma-Losetas-Pretensadas-main'],
  ['hydra', 'Ingrohydra/web'],
  ['wind', 'Ingrowind/web'],
  ['fundar', 'Ingroma-Fundar-main/web'],
  ['cz', 'IngroCZ/web'],
  ['solar', 'Ingroma Solar/web'],
];
const sinBuild = process.argv.includes('--sin-build');
const salida = join(aqui, 'dist');
rmSync(salida, { recursive: true, force: true });
mkdirSync(salida, { recursive: true });
cpSync(join(aqui, 'public'), salida, { recursive: true });

for (const [ruta, carpeta] of APPS) {
  const dir = join(repo, carpeta);
  const correr = (...args) => {
    const r = spawnSync('npm', args, { cwd: dir, stdio: 'inherit' });
    if (r.status !== 0) throw new Error(`Falló «npm ${args.join(' ')}» en ${carpeta}`);
  };
  if (!sinBuild) {
    if (!existsSync(join(dir, 'node_modules'))) correr('ci');
    correr('run', 'build:web');
  }
  const origen = join(dir, 'dist-web');
  if (!existsSync(origen)) throw new Error(`Falta ${carpeta}/dist-web: compilar sin --sin-build.`);
  cpSync(origen, join(salida, ruta), { recursive: true });
  console.log(`✔ /${ruta}/  <- ${carpeta}`);
}
console.log(`Sitio unificado en portal/dist (publicar con: firebase deploy --only hosting, desde portal/)`);
