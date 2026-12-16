// Modelo 3D de cada sistema (losas SHAP y steel deck Alcor 75) como lista de caras planas, más el proyector que
// usa el visor (components/Vista3D.tsx). Sin librerías: caras en metros, x a lo largo de la luz, y a lo ancho, z arriba.
// La vista ordena las caras de atrás hacia adelante (algoritmo del pintor); por eso las caras largas se parten en
// tramos a lo largo de la luz, así el orden sale bien aunque la losa sea mucho más larga que ancha.

import { CatalogEntry, InputState } from '../types';
import { DECK } from '../steelDeck/alcor75';
import { designation } from '../constants';
import { SteelDeckInputs, SteelDeckResult } from './steelDeck';

export type P3 = [number, number, number];
export interface Cara {
  pts: P3[];
  color: string;
  opacidad?: number;
  borde?: string;
  capa?: number; // desempate del orden: a igual profundidad, la capa mayor se dibuja encima (huecos sobre la tapa)
  sombreado?: boolean; // false: color plano (huecos, rótulos)
  centro?: P3; // centro del sólido opaco al que pertenece: la cara se descarta si mira hacia atrás
  ancla?: P3; // punto que da la profundidad (los huecos usan el centro de la tapa donde están, para empatar con ella)
}
export interface Rotulo { p: P3; texto: string }
export interface Escena { caras: Cara[]; rotulos: Rotulo[] }

export const COLORES = {
  hormigon: '#cbd5e1', capa: '#e2e8f0', borde: '#475569', hueco: '#334155', acero: '#1e40af',
  apoyo: '#94a3b8', puntal: '#a16207', junta: '#64748b',
};

const TRAMOS = 14; // partes en que se divide una cara larga a lo largo de la luz

// Prisma recto de sección poligonal `sec` (pares y, z, en sentido cualquiera) extruido de x0 a x1.
export function extruir(sec: [number, number][], x0: number, x1: number, color: string, extra: Partial<Cara> = {}, partir = true): Cara[] {
  const caras: Cara[] = [];
  const n = partir ? Math.max(1, Math.ceil(((x1 - x0) / 6) * TRAMOS)) : 1;
  const xs = Array.from({ length: n + 1 }, (_, i) => x0 + ((x1 - x0) * i) / n);
  for (let k = 0; k < sec.length; k++) {
    const [ya, za] = sec[k];
    const [yb, zb] = sec[(k + 1) % sec.length];
    for (let i = 0; i < n; i++) {
      caras.push({ pts: [[xs[i], ya, za], [xs[i + 1], ya, za], [xs[i + 1], yb, zb], [xs[i], yb, zb]], color, ...extra });
    }
  }
  caras.push({ pts: sec.map(([y, z]) => [x0, y, z] as P3), color, ...extra });
  caras.push({ pts: sec.map(([y, z]) => [x1, y, z] as P3), color, ...extra });
  return caras;
}

const caja = (x0: number, x1: number, y0: number, y1: number, z0: number, z1: number, color: string, extra: Partial<Cara> = {}, partir = true) =>
  extruir([[y0, z0], [y1, z0], [y1, z1], [y0, z1]], x0, x1, color,
    extra.opacidad !== undefined && extra.opacidad < 1 ? extra : { centro: [(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2], ...extra }, partir);

// Caja larga en y (vigas, travesaños) partida en trozos: así el orden de dibujo sale bien contra la losa de arriba.
const cajaEnY = (x0: number, x1: number, y0: number, y1: number, z0: number, z1: number, color: string) => {
  const n = Math.max(1, Math.ceil((y1 - y0) / 0.3));
  return Array.from({ length: n }, (_, i) => caja(x0, x1, y0 + ((y1 - y0) * i) / n, y0 + ((y1 - y0) * (i + 1)) / n, z0, z1, color, {}, false)).flat();
};

// Contorno de un alvéolo (estadio) de ancho a y alto c centrado en (yc, zc), como polígono.
export function estadio(yc: number, zc: number, a: number, c: number, lados = 10): [number, number][] {
  const r = Math.min(a, c) / 2;
  const dy = a / 2 - r, dz = c / 2 - r;
  const pts: [number, number][] = [];
  const arco = (cy: number, cz: number, desde: number) => {
    for (let i = 0; i <= lados; i++) {
      const t = desde + (Math.PI / 2) * (i / lados);
      pts.push([cy + r * Math.cos(t), cz + r * Math.sin(t)]);
    }
  };
  arco(yc + dy, zc + dz, 0);
  arco(yc - dy, zc + dz, Math.PI / 2);
  arco(yc - dy, zc - dz, Math.PI);
  arco(yc + dy, zc - dz, (3 * Math.PI) / 2);
  return pts;
}

// Apoyos (vigas), puntales y rótulos comunes a los dos sistemas.
function apoyosYPuntales(caras: Cara[], apoyosX: number[], ancho: number, zInf: number, alto: number, puntalesX: number[]) {
  const bw = 0.2;
  for (const x of apoyosX) caras.push(...cajaEnY(x - bw / 2, x + bw / 2, -0.1, ancho + 0.1, zInf - alto, zInf, COLORES.apoyo));
  for (const x of puntalesX) {
    for (const y of [0.25, ancho - 0.25]) {
      caras.push(...caja(x - 0.04, x + 0.04, y - 0.04, y + 0.04, zInf - alto, zInf, COLORES.puntal, {}, false));
    }
    caras.push(...cajaEnY(x - 0.05, x + 0.05, 0.1, ancho - 0.1, zInf - 0.06, zInf, COLORES.puntal));
  }
}

const fmt = (v: number, d = 2) => v.toFixed(d).replace('.', ',');

// ---------------------------------------------------------------------------------------------------- SHAP
export function escenaShap(inputs: InputState, slab: CatalogEntry, apuntalada: boolean): Escena {
  const g = inputs.geometry;
  const ancho = inputs.selection.line === 'SHAP 120' ? 1.2 : 0.6;
  const nLosas = Math.min(6, Math.max(3, Math.round(3 / ancho)));
  const h = slab.thickness / 100;
  const t = g.hasTopping ? g.toppingThickness : 0;
  const voladizo = inputs.cantilever && inputs.cantilever.length > 0 ? inputs.cantilever.length : 0;
  const apoyo = 0.07;
  const x0 = -apoyo, x1 = g.span + voladizo + (voladizo > 0 ? 0 : apoyo);
  // Alvéolos con la misma geometría que el corte a escala (ver shapSectionGeometry en components/Schemes.tsx)
  const b = ancho * 100;
  const n = Math.max(3, Math.round(b / 12));
  const paso = b / n;
  const hueco = Math.max(0, (b * slab.thickness - (slab.area * b) / 100) / n);
  const c = Math.min(Math.max(slab.thickness - 4, slab.thickness * 0.55), slab.thickness * 0.75);
  const kk = 1 - Math.PI / 4;
  let a = hueco > (Math.PI * c * c) / 4 ? (hueco - (Math.PI * c * c) / 4) / c + c : (c - Math.sqrt(Math.max(0, c * c - 4 * kk * hueco))) / (2 * kk);
  a = Math.min(a, paso - 2.5);
  const caras: Cara[] = [];
  const junta = 0.01;
  for (let i = 0; i < nLosas; i++) {
    const y0 = i * ancho + junta / 2, y1 = (i + 1) * ancho - junta / 2;
    caras.push(...caja(x0, x1, y0, y1, 0, h, COLORES.hormigon, { borde: COLORES.borde }));
    if (a > 0) {
      for (let k = 0; k < n; k++) {
        const contorno = estadio(y0 + ((k + 0.5) * paso) / 100, h / 2, a / 100, c / 100);
        for (const x of [x0, x1]) caras.push({ pts: contorno.map(([y, z]) => [x, y, z] as P3), color: COLORES.hueco, capa: 1, sombreado: false, ancla: [x, (y0 + y1) / 2, h / 2] });
      }
    }
  }
  const W = nLosas * ancho;
  if (t > 0) caras.push(...caja(x0, x1, 0, W, h, h + t, COLORES.capa, { opacidad: 0.55, borde: COLORES.borde }));
  const puntales = apuntalada && g.hasTopping ? [g.span / 2] : [];
  if (voladizo > 0) puntales.push(g.span + voladizo - 0.05);
  apoyosYPuntales(caras, [0, g.span], W, 0, Math.max(0.45, g.span * 0.08), puntales);
  const rotulos: Rotulo[] = [
    { p: [g.span / 2, -0.15, h + t], texto: `luz libre ${fmt(g.span)} m` },
    { p: [g.span / 2, W + 0.15, h + t], texto: `${nLosas} losas ${designation(inputs.selection.line, slab)}` },
  ];
  if (voladizo > 0) rotulos.push({ p: [g.span + voladizo / 2, -0.15, h + t], texto: `voladizo ${fmt(voladizo)} m` });
  return { caras, rotulos };
}

// ---------------------------------------------------------------------------------------------- Steel deck
export function escenaDeck(inputs: SteelDeckInputs, r: SteelDeckResult): Escena {
  const placas = 2;
  const ancho = DECK.usefulWidth / 1000;
  const hr = DECK.ribHeight / 1000;
  const hc = inputs.topping / 1000;
  const { pitch, edgeToCrest, crests } = DECK.profile;
  const media = r.deflection.ribRatio * pitch;
  const talud = 33;
  const cresta = pitch - (media + talud);
  // Perfil de una placa (y, z) en m: valles abajo (z = 0), crestas arriba (z = hr), como el corte de Schemes.tsx
  const perfil = (y0: number): [number, number][] => {
    const p: [number, number][] = [[y0, 0]];
    for (let i = 0; i < crests; i++) {
      const cx = edgeToCrest + i * pitch;
      p.push([y0 + (cx - cresta / 2 - talud) / 1000, 0], [y0 + (cx - cresta / 2) / 1000, hr],
        [y0 + (cx + cresta / 2) / 1000, hr], [y0 + (cx + cresta / 2 + talud) / 1000, 0]);
    }
    p.push([y0 + ancho, 0]);
    return p;
  };
  const voladizo = inputs.cantilever && inputs.cantilever.length > 0 ? inputs.cantilever.length : 0;
  const L = inputs.span * inputs.spans;
  const x0 = -0.05, x1 = L + voladizo + (voladizo > 0 ? 0 : 0.05);
  const W = placas * ancho;
  const caras: Cara[] = [];
  const chapa = Array.from({ length: placas }, (_, i) => perfil(i * ancho)).flat();
  // Hormigón: la sección llena el perfil de la chapa y sube hc sobre la cresta
  const seccion: [number, number][] = [...chapa, [W, hr + hc], [0, hr + hc]];
  caras.push(...extruir(seccion, x0, x1, COLORES.capa, { opacidad: 0.5, borde: COLORES.borde }));
  // Chapa: tiras finas bajo el hormigón (se ven desde abajo y en los extremos)
  for (let k = 0; k < chapa.length - 1; k++) {
    const [ya, za] = chapa[k], [yb, zb] = chapa[k + 1];
    if (ya === yb && za === zb) continue;
    const n = Math.max(1, Math.ceil(((x1 - x0) / 6) * TRAMOS));
    for (let i = 0; i < n; i++) {
      const xa = x0 + ((x1 - x0) * i) / n, xb = x0 + ((x1 - x0) * (i + 1)) / n;
      caras.push({ pts: [[xa, ya, za - 0.002], [xb, ya, za - 0.002], [xb, yb, zb - 0.002], [xa, yb, zb - 0.002]], color: COLORES.acero });
    }
  }
  const apoyos = Array.from({ length: inputs.spans + 1 }, (_, i) => i * inputs.span);
  const puntales = r.unshored.required
    ? apoyos.slice(0, -1).flatMap((xs) => Array.from({ length: r.unshored.shoreLines }, (_, k) => xs + ((k + 1) * inputs.span) / (r.unshored.shoreLines + 1)))
    : [];
  if (voladizo > 0) puntales.push(L + voladizo - 0.05);
  apoyosYPuntales(caras, apoyos, W, 0, Math.max(0.45, inputs.span * 0.08), puntales);
  const rotulos: Rotulo[] = [
    { p: [inputs.span / 2, -0.15, hr + hc], texto: `${fmt(inputs.span)} m entre ejes` },
    { p: [inputs.span / 2, W + 0.15, hr + hc], texto: `Alcor 75 cal. ${inputs.gauge} + ${inputs.topping} mm de hormigón` },
  ];
  if (voladizo > 0) rotulos.push({ p: [L + voladizo / 2, -0.15, hr + hc], texto: `voladizo ${fmt(voladizo)} m` });
  return { caras, rotulos };
}

// ------------------------------------------------------------------------------------------------ proyección
export interface Camara { giro: number; inclinacion: number } // grados: giro alrededor de z; inclinación desde arriba
export const CAMARA_INICIAL: Camara = { giro: -35, inclinacion: 28 };
const LUZ: P3 = (() => { const v: P3 = [-0.35, -0.55, 0.76]; const m = Math.hypot(...v); return v.map((x) => x / m) as P3; })();

export interface CaraProyectada { puntos: [number, number][]; color: string; opacidad: number; borde?: string }
export interface Proyeccion { caras: CaraProyectada[]; rotulos: { x: number; y: number; texto: string }[]; caja: [number, number, number, number] }

const tono = (hex: string, f: number) => {
  const n = parseInt(hex.slice(1), 16);
  const c = (s: number) => Math.round(Math.min(255, ((n >> s) & 255) * f)).toString(16).padStart(2, '0');
  return `#${c(16)}${c(8)}${c(0)}`;
};

// Normal unitaria por el método de Newell (sirve para polígonos no convexos).
function normal(pts: P3[]): P3 {
  let nx = 0, ny = 0, nz = 0;
  for (let i = 0; i < pts.length; i++) {
    const [x1, y1, z1] = pts[i], [x2, y2, z2] = pts[(i + 1) % pts.length];
    nx += (y1 - y2) * (z1 + z2); ny += (z1 - z2) * (x1 + x2); nz += (x1 - x2) * (y1 + y2);
  }
  const m = Math.hypot(nx, ny, nz) || 1;
  return [nx / m, ny / m, nz / m];
}

export function proyectar(escena: Escena, cam: Camara): Proyeccion {
  const a = (cam.giro * Math.PI) / 180, b = (cam.inclinacion * Math.PI) / 180;
  const ca = Math.cos(a), sa = Math.sin(a), cb = Math.cos(b), sb = Math.sin(b);
  // pantalla: X a la derecha, Y hacia abajo; profundidad: mayor = más lejos
  const P = ([x, y, z]: P3): [number, number, number] => {
    const x1 = x * ca + y * sa, y1 = -x * sa + y * ca;
    return [x1, -(y1 * sb + z * cb), y1 * cb - z * sb];
  };
  // dirección de la vista (hacia la escena) en coordenadas del modelo, para descartar caras traseras
  const vista: P3 = [-sa * cb, ca * cb, -sb];
  const visibles = escena.caras.filter((cara) => {
    if (!cara.centro || (cara.opacidad ?? 1) < 1) return true;
    const n = normal(cara.pts);
    const m = cara.pts.reduce((acc, p) => [acc[0] + p[0], acc[1] + p[1], acc[2] + p[2]] as P3, [0, 0, 0] as P3).map((v) => v / cara.pts.length);
    const hacia = (m[0] - cara.centro[0]) * n[0] + (m[1] - cara.centro[1]) * n[1] + (m[2] - cara.centro[2]) * n[2];
    const sentido = hacia >= 0 ? 1 : -1; // normal hacia afuera del sólido
    return sentido * (n[0] * vista[0] + n[1] * vista[1] + n[2] * vista[2]) < 1e-9;
  });
  const lista = visibles.map((cara) => {
    const pp = cara.pts.map(P);
    const prof = cara.ancla ? P(cara.ancla)[2] : pp.reduce((s, p) => s + p[2], 0) / pp.length;
    let f = 1;
    if (cara.sombreado !== false && cara.pts.length >= 3) {
      const [nx, ny, nz] = normal(cara.pts);
      f = 0.62 + 0.38 * Math.abs(nx * LUZ[0] + ny * LUZ[1] + nz * LUZ[2]);
    }
    // lo que está por debajo del plano de apoyo (vigas, puntales) no tapa nunca a la losa vista desde arriba (ni al revés)
    const abajo = Math.max(...cara.pts.map((q) => q[2])) <= 1e-9;
    return { prof, capa: cara.capa ?? 0, grupo: abajo === cam.inclinacion >= 0 ? 0 : 1, cara: { puntos: pp.map(([u, v]) => [u, v] as [number, number]), color: cara.sombreado === false ? cara.color : tono(cara.color, f), opacidad: cara.opacidad ?? 1, borde: cara.borde } };
  });
  lista.sort((p, q) => p.grupo - q.grupo || (Math.abs(p.prof - q.prof) > 1e-6 ? q.prof - p.prof : p.capa - q.capa));
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const { cara } of lista) for (const [u, v] of cara.puntos) { x0 = Math.min(x0, u); x1 = Math.max(x1, u); y0 = Math.min(y0, v); y1 = Math.max(y1, v); }
  const rotulos = escena.rotulos.map(({ p, texto }) => { const [x, y] = P(p); return { x, y, texto }; });
  for (const r of rotulos) { x0 = Math.min(x0, r.x); x1 = Math.max(x1, r.x); y0 = Math.min(y0, r.y); y1 = Math.max(y1, r.y); }
  return { caras: lista.map((l) => l.cara), rotulos, caja: [x0, y0, x1, y1] };
}
