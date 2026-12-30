// Cámara y proyección del modelo 3D: traducción directa de `Camara`, `Proyector` y `encuadre` de
// Ingrowind/reportes/escena_3d.py, para que el navegador muestre lo mismo que el escritorio (ui/widgets/visor_3d.py).

export type P3 = [number, number, number];
export type RGB = [number, number, number];

export type Cara = { poligono: P3[]; color: RGB; normal: P3; titulo: string; detalle: string; cuerpo: number | null; capa: number; borde: boolean;
  alfa?: number }; // menos de 1: translúcida (hormigón con la armadura a la vista)
export type Flecha = { desde: P3; hasta: P3; color: RGB; normal: P3 | null; grosor: number; rotulo: string; grupo: number | null };
export type Cota = { a: P3; b: P3; texto: string; desplazamiento: P3 };
export type Linea = { a: P3; b: P3; color: RGB; grosor: number };
export type Leyenda = { titulo: string; marcas: string[]; paleta: [number, RGB][] };
export type Escena = {
  caras: Cara[]; flechas: Flecha[]; cotas: Cota[]; lineas: Linea[]; viento: Flecha | null; leyenda: Leyenda | null;
  titulo: string; subtitulo: string; aviso: string; huella: P3[]; vista: [number, number] | null;
};

export type Camara = { giro: number; inclinacion: number; zoom: number; dx: number; dy: number };

export const CAMARA_INICIAL: Camara = { giro: -58, inclinacion: 24, zoom: 1, dx: 0, dy: 0 };

// (texto, giro, inclinación), como los botones del visor de escritorio.
export const VISTAS: [string, number, number][] = [['3D', -58, 24], ['Planta', -90, 90], ['Frente', -90, 0], ['Lateral', 0, 0]];

const rad = (g: number) => (g * Math.PI) / 180;
export const punto = (a: P3, b: P3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const resta = (a: P3, b: P3): P3 => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const suma = (a: P3, b: P3): P3 => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
const cruz = (a: P3, b: P3): P3 => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];

export const limitar = (c: Camara): Camara => ({
  ...c,
  inclinacion: Math.max(0, Math.min(90, c.inclinacion)),
  giro: ((((c.giro + 180) % 360) + 360) % 360) - 180,
  zoom: Math.max(0.2, Math.min(8, c.zoom)),
});

/** (derecha, arriba, hacia la cámara), unitarios en coordenadas del mundo. */
export const base = (c: Camara): [P3, P3, P3] => {
  const g = rad(c.giro), i = rad(c.inclinacion);
  const hacia: P3 = [Math.cos(i) * Math.cos(g), Math.cos(i) * Math.sin(g), Math.sin(i)];
  const derecha: P3 = [-Math.sin(g), Math.cos(g), 0];
  return [derecha, cruz(hacia, derecha), hacia];
};

export const ve = (c: Camara, normal: P3) => punto(normal, base(c)[2]) > 1e-6;

export type Proyector = {
  (p: P3): [number, number];
  profundidad: (p: P3) => number;
  derecha: P3; arriba: P3; hacia: P3;
};

const proyector = (c: Camara, centro: P3, escala: number, ox: number, oy: number): Proyector => {
  const [derecha, arriba, hacia] = base(c);
  const e = escala * c.zoom;
  const f = ((p: P3) => {
    const d = resta(p, centro);
    return [ox + e * punto(d, derecha), oy - e * punto(d, arriba)];
  }) as Proyector;
  f.profundidad = (p) => punto(resta(p, centro), hacia);
  f.derecha = derecha; f.arriba = arriba; f.hacia = hacia;
  return f;
};

export const puntos = (e: Escena): P3[] => [
  ...e.caras.flatMap((c) => c.poligono),
  ...e.flechas.flatMap((f) => [f.desde, f.hasta]),
  ...e.lineas.flatMap((l) => [l.a, l.b]),
  ...e.cotas.flatMap((c) => [suma(c.a, c.desplazamiento), suma(c.b, c.desplazamiento)]),
  ...(e.viento ? [e.viento.desde, e.viento.hasta] : []),
];

/** Proyector que llena `ancho` x `alto` con lo dibujado (zoom 1 = justo, con `margen` relativo a cada lado). */
export const encuadre = (e: Escena, c: Camara, ancho: number, alto: number, margen = 0.06): Proyector => {
  const pts = puntos(e);
  const lista = pts.length ? pts : [[0, 0, 0] as P3];
  const min = [0, 1, 2].map((k) => Math.min(...lista.map((p) => p[k])));
  const max = [0, 1, 2].map((k) => Math.max(...lista.map((p) => p[k])));
  const centro: P3 = [(min[0] + max[0]) / 2, (min[1] + max[1]) / 2, (min[2] + max[2]) / 2];
  const simple = proyector({ ...CAMARA_INICIAL, giro: c.giro, inclinacion: c.inclinacion }, centro, 1, 0, 0);
  const pantalla = lista.map(simple);
  const xs = pantalla.map((q) => q[0]), ys = pantalla.map((q) => q[1]);
  const w = Math.max(Math.max(...xs) - Math.min(...xs), 1e-6), h = Math.max(Math.max(...ys) - Math.min(...ys), 1e-6);
  const escala = (1 - 2 * margen) * Math.min(ancho / w, alto / h);
  // Se centra el rectángulo proyectado (no el centro de la caja 3D, que en vista oblicua queda corrido).
  const ox = ancho / 2 + c.dx - escala * c.zoom * (Math.max(...xs) + Math.min(...xs)) / 2;
  const oy = alto / 2 + c.dy - escala * c.zoom * (Math.max(...ys) + Math.min(...ys)) / 2;
  return proyector(c, centro, escala, ox, oy);
};

/** Paso "redondo" (1, 2, 5 × 10ⁿ) para la grilla del piso. */
export const pasoGrilla = (extension: number) => {
  const crudo = extension / 12;
  const pot = 10 ** Math.floor(Math.log10(Math.max(crudo, 1e-9)));
  for (const m of [1, 2, 5, 10]) if (crudo <= m * pot) return m * pot;
  return 10 * pot;
};

/** Punto dentro de un polígono (regla par-impar). */
export const dentro = (x: number, y: number, pol: [number, number][]) => {
  let si = false;
  for (let i = 0, j = pol.length - 1; i < pol.length; j = i++) {
    const [xi, yi] = pol[i], [xj, yj] = pol[j];
    if ((yi > y) !== (yj > y) && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) si = !si;
  }
  return si;
};
