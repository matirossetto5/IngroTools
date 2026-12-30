// Animación cualitativa del viento sobre la estructura: traducción de ui/widgets/flujo_viento.py (escritorio).
//
// Son líneas de corriente esquemáticas (no un cálculo CFD): partículas que entran por barlovento con la dirección
// de `escena.viento`, suben para pasar por encima de lo que encuentran y vuelven a su altura después. El obstáculo
// se arma de las propias caras de la escena: las que miran hacia arriba dan el techo de cada celda de una grilla en
// planta y las que miran hacia abajo, el piso (así el viento pasa por debajo de un cartel o una marquesina).

import type { Escena, P3 } from './camara3d';

const CELDAS = 56; // lado de la grilla de obstáculos
const PARTICULAS = 150;
const LARGO_ESTELA = 11; // puntos guardados por partícula
const PASO_ESTELA = 0.035; // s entre puntos de la estela
const MARGEN = 0.12; // separación mínima sobre el obstáculo, relativa a la altura de la escena

type Particula = { x: number; y: number; z: number; base: number; u: number; v: number; fase: number; estela: P3[]; t: number };

// Generador con semilla (mulberry32): la misma escena da siempre el mismo arranque, como en el escritorio.
const azar = (semilla: number) => () => {
  semilla = (semilla + 0x6d2b79f5) | 0;
  let t = Math.imul(semilla ^ (semilla >>> 15), 1 | semilla);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};

const dentroPoligono = (x: number, y: number, pol: P3[]) => {
  let adentro = false;
  for (let i = 0, j = pol.length - 1; i < pol.length; j = i++) {
    const [xi, yi] = pol[i], [xj, yj] = pol[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) adentro = !adentro;
  }
  return adentro;
};

export class FlujoViento {
  valido = false;
  private dir: [number, number] = [1, 0];
  private lateral: [number, number] = [0, 1];
  private rng = azar(1);
  private x0 = 0; private y0 = 0; private lado = 1; private zmax = 1;
  private techo = new Float64Array(CELDAS * CELDAS);
  private piso = new Float64Array(CELDAS * CELDAS).fill(Infinity);
  private u0 = 0; private u1 = 1; private s0 = 0; private s1 = 1;
  private rapidez = 1; private largoVista = 1;
  private particulas: Particula[] = [];

  constructor(escena: Escena) {
    const v = escena.viento;
    if (!v || !escena.caras.length) return;
    const d: [number, number] = [v.hasta[0] - v.desde[0], v.hasta[1] - v.desde[1]];
    const norma = Math.hypot(...d);
    if (norma < 1e-9) return;
    this.dir = [d[0] / norma, d[1] / norma];
    this.lateral = [-this.dir[1], this.dir[0]];

    const pts = escena.caras.flatMap((c) => c.poligono);
    const min = [0, 1, 2].map((k) => Math.min(...pts.map((p) => p[k])));
    const max = [0, 1, 2].map((k) => Math.max(...pts.map((p) => p[k])));
    this.zmax = Math.max(max[2], 1e-6);
    const ancho = Math.max(max[0] - min[0], max[1] - min[1], 1e-6);
    const pad = 0.08 * ancho;
    this.x0 = min[0] - pad;
    this.y0 = min[1] - pad;
    this.lado = (ancho + 2 * pad) / CELDAS;
    this.rasterizar(escena);

    // Extensión del dominio a lo largo del viento (u) y a lo ancho (s), según la caja de la escena.
    const L = CELDAS * this.lado;
    const esquinas = [[this.x0, this.y0], [this.x0 + L, this.y0], [this.x0, this.y0 + L], [this.x0 + L, this.y0 + L]];
    const us = esquinas.map(([x, y]) => x * this.dir[0] + y * this.dir[1]);
    const ss = esquinas.map(([x, y]) => x * this.lateral[0] + y * this.lateral[1]);
    [this.u0, this.u1, this.s0, this.s1] = [Math.min(...us), Math.max(...us), Math.min(...ss), Math.max(...ss)];
    this.rapidez = 0.3 * (this.u1 - this.u0); // recorre el dominio en ~3 s
    this.largoVista = 0.14 * (this.u1 - this.u0);
    this.particulas = Array.from({ length: PARTICULAS }, () => this.nueva(true));
    this.valido = true;
  }

  // ---------------------------------------------------------------- obstáculos
  private rasterizar(escena: Escena) {
    for (const cara of escena.caras) {
      const [nx, ny, nz] = cara.normal;
      if (Math.abs(nz) < 0.2 || cara.poligono.length < 3) continue;
      const [px, py, pz] = cara.poligono[0];
      for (let i = 0; i < CELDAS; i++) {
        const cx = this.x0 + (i + 0.5) * this.lado;
        for (let j = 0; j < CELDAS; j++) {
          const cy = this.y0 + (j + 0.5) * this.lado;
          if (!dentroPoligono(cx, cy, cara.poligono)) continue;
          const z = pz - (nx * (cx - px) + ny * (cy - py)) / nz; // plano de la cara
          const k = i * CELDAS + j;
          if (nz > 0) this.techo[k] = Math.max(this.techo[k], z);
          else this.piso[k] = Math.min(this.piso[k], z);
        }
      }
    }
    // Una cara que mira hacia arriba sin una que mire hacia abajo es un cuerpo apoyado en el piso.
    for (let k = 0; k < this.piso.length; k++) if (!Number.isFinite(this.piso[k]) && this.techo[k] > 0) this.piso[k] = 0;
  }

  private celda(x: number, y: number): number | null {
    const i = Math.floor((x - this.x0) / this.lado), j = Math.floor((y - this.y0) / this.lado);
    return i >= 0 && i < CELDAS && j >= 0 && j < CELDAS ? i * CELDAS + j : null;
  }

  /** Altura mínima que debe tener una partícula de esa altura base en (x, y); `z` si pasa libre. */
  private alturaLibre(x: number, y: number, z: number) {
    const k = this.celda(x, y);
    if (k === null) return z;
    const techo = this.techo[k], piso = this.piso[k];
    if (techo <= 0 || z < piso - MARGEN * this.zmax) return z; // no hay nada, o pasa por debajo
    return Math.max(z, techo + MARGEN * this.zmax);
  }

  private techoEn(x: number, y: number) {
    const k = this.celda(x, y);
    return k === null ? 0 : this.techo[k];
  }

  // ---------------------------------------------------------------- partículas
  private nueva(inicial = false): Particula {
    const r = this.rng;
    const u = inicial ? this.u0 + r() * (this.u1 - this.u0) : this.u0;
    const s = this.s0 + r() * (this.s1 - this.s0);
    const base = (0.04 + r() * 1.31) * this.zmax;
    const x = u * this.dir[0] + s * this.lateral[0];
    const y = u * this.dir[1] + s * this.lateral[1];
    return { x, y, z: base, base, u, v: 0.8 + r() * 0.45, fase: r() * 2 * Math.PI, estela: [[x, y, base]], t: r() * PASO_ESTELA };
  }

  /** La partícula ya pasó por encima de algo (hay techo detrás y ella va más alta) y ahora no hay nada debajo. */
  private enEstela(q: Particula) {
    const atras = this.techoEn(q.x - this.dir[0] * 0.6 * this.largoVista, q.y - this.dir[1] * 0.6 * this.largoVista);
    return atras > 0 && q.z >= atras && this.techoEn(q.x, q.y) <= 0;
  }

  private factorVelocidad(q: Particula) {
    const adelante = this.techoEn(q.x + this.dir[0] * 0.8 * this.largoVista, q.y + this.dir[1] * 0.8 * this.largoVista);
    if (this.enEstela(q)) return 0.6;
    const aqui = this.techoEn(q.x, q.y);
    if (aqui > 0 && q.z >= aqui) return 1.3; // por encima del cuerpo el flujo se acelera
    if (adelante > 0 && q.z < adelante) return 0.7; // frente a la cara de barlovento
    return 1;
  }

  /** Opacidad 0..1 de cada partícula: aparece y se desvanece suavemente en los bordes del dominio. */
  intensidades(): number[] {
    const borde = 0.1 * (this.u1 - this.u0);
    return this.particulas.map((q) => Math.max(0, Math.min(1, (q.u - this.u0) / borde, (this.u1 - q.u) / borde)));
  }

  avanzar(dt: number) {
    if (!this.valido) return;
    dt = Math.min(dt, 0.1);
    this.particulas.forEach((q, i) => {
      // Velocidad local: frena al llegar al obstáculo, acelera al pasar por encima y se frena en la estela.
      const paso = q.v * this.rapidez * dt * this.factorVelocidad(q);
      q.x += this.dir[0] * paso;
      q.y += this.dir[1] * paso;
      q.u += paso;
      // Mira un poco hacia adelante: sube antes del obstáculo y baja después, no en escalón.
      let objetivo = q.base;
      for (const k of [0, 0.5, 1]) {
        objetivo = Math.max(objetivo, this.alturaLibre(q.x + this.dir[0] * this.largoVista * k, q.y + this.dir[1] * this.largoVista * k, q.base));
      }
      q.fase += dt * 9;
      if (this.enEstela(q)) objetivo += 0.07 * this.zmax * (0.5 + 0.5 * Math.sin(q.fase)); // remolino suave detrás
      q.z += (objetivo - q.z) * Math.min(1, 7 * dt);
      // Piso duro: el suavizado no deja que la partícula entre en el cuerpo en el borde de entrada.
      const libre = this.alturaLibre(q.x, q.y, q.base);
      if (libre > q.base) q.z = Math.max(q.z, libre - 0.5 * MARGEN * this.zmax);
      q.t += dt;
      if (q.t >= PASO_ESTELA) {
        q.t = 0;
        q.estela.push([q.x, q.y, q.z]);
        if (q.estela.length > LARGO_ESTELA) q.estela.shift();
      }
      if (q.u > this.u1) this.particulas[i] = this.nueva();
    });
  }

  /** Recorrido reciente de cada partícula (la cabeza es el último punto), con la posición actual al final. */
  estelas(): P3[][] {
    return this.particulas.map((q) => [...q.estela, [q.x, q.y, q.z]]);
  }
}
