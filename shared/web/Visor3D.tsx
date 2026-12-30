import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  CAMARA_INICIAL, VISTAS, dentro, encuadre, limitar, pasoGrilla, ve,
  type Camara, type Cota, type Escena, type Flecha, type P3, type Proyector, type RGB,
} from './camara3d';
import { FlujoViento } from './flujoViento';

// Visor del modelo 3D de Ingrowind y Fundar: pinta en un canvas la escena que arma Python. En Ingrowind es la misma que
// la del escritorio (ui/widgets/visor_3d.py), con el mismo
// orden del pintor, sombreado, flechas, cotas, leyenda y ejes. Arrastrar gira; con dos dedos, Shift o botón derecho
// desplaza; la rueda o el pellizco acercan; doble clic restablece. Tocar o pasar sobre una cara muestra su presión.

const LUZ: P3 = [-0.35, 0.55, 0.76];
const TEXTO = '#1f2937';
const TEXTO_SUAVE = '#6b7280';
const FUENTE = 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif';

const rgba = (c: RGB, a = 1) => `rgba(${c[0]},${c[1]},${c[2]},${a})`;
const sombrear = (c: RGB, k: number): RGB => c.map((x) => Math.max(0, Math.min(255, Math.round(x * k)))) as RGB;

type Rect = { x: number; y: number; w: number; h: number };
const cruzan = (a: Rect, b: Rect) => a.x - 2 < b.x + b.w && b.x < a.x + a.w + 2 && a.y - 1 < b.y + b.h && b.y < a.y + a.h + 1;

type Pintado = { poligonos: [number, [number, number][]][]; proyectar?: (p: P3) => [number, number]; hacia?: P3 };

function pintar(ctx: CanvasRenderingContext2D, esc: Escena, cam: Camara, ancho: number, alto: number, sobre: number | null, chico: boolean): Pintado {
  const fondo = ctx.createLinearGradient(0, 0, 0, alto);
  fondo.addColorStop(0, '#f7f9fc');
  fondo.addColorStop(1, '#e8edf3');
  ctx.fillStyle = fondo;
  ctx.fillRect(0, 0, ancho, alto);
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  if (!esc.caras.length) {
    ctx.fillStyle = TEXTO_SUAVE;
    ctx.font = `14px ${FUENTE}`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    envolver(ctx, esc.aviso || 'Sin datos para dibujar.', ancho / 2, alto / 2, ancho - 40, 18);
    return { poligonos: [] };
  }
  const arribaTitulo = chico ? 44 : 50;
  const reservaAbajo = esc.leyenda ? 70 : 20;
  // En pantallas angostas, más margen: los rótulos de las cotas sobresalen de lo dibujado.
  const proy = encuadre(esc, cam, ancho, alto - reservaAbajo - arribaTitulo, chico ? 0.13 : 0.06);
  const proyectar = (p: P3): [number, number] => { const [x, y] = proy(p); return [x, y + arribaTitulo]; };
  const { derecha, arriba, hacia } = proy;
  const luz: P3 = [0, 1, 2].map((k) => LUZ[0] * derecha[k] + LUZ[1] * arriba[k] + LUZ[2] * hacia[k]) as P3;

  pintarPiso(ctx, esc, cam, proyectar);

  const visibles: number[] = [];
  esc.caras.forEach((c, i) => { if (ve(cam, c.normal)) visibles.push(i); });
  const rotulos: Rect[] = [];
  const pendientes: (() => void)[] = [];
  const flecha = (f: Flecha, alfa = 1, rotular = true, punta = 10) =>
    dibujarFlecha(ctx, proyectar, f, alfa, rotular, punta, rotulos, pendientes);

  // Flechas de las caras ocultas: tenues, detrás (así se lee también la cara de atrás).
  for (const f of esc.flechas) if (f.normal && !ve(cam, f.normal)) flecha(f, 70 / 255, false);

  const prof = (i: number) => { const p = esc.caras[i].poligono; return p.reduce((s, q) => s + proy.profundidad(q), 0) / p.length; };
  const profCuerpo = new Map<number, number[]>();
  esc.caras.forEach((c, i) => { if (c.cuerpo !== null) profCuerpo.set(c.cuerpo, [...(profCuerpo.get(c.cuerpo) ?? []), prof(i)]); });
  const clave = (i: number): [number, number, number] => {
    const c = esc.caras[i], propia = prof(i);
    const l = c.cuerpo !== null ? profCuerpo.get(c.cuerpo)! : null;
    return [c.capa, l ? l.reduce((a, b) => a + b, 0) / l.length : propia, propia];
  };
  const claves = new Map(visibles.map((i) => [i, clave(i)]));
  const orden = [...visibles].sort((a, b) => {
    const ka = claves.get(a)!, kb = claves.get(b)!;
    return ka[0] - kb[0] || ka[1] - kb[1] || ka[2] - kb[2];
  });

  const poligonos: [number, [number, number][]][] = [];
  for (const i of orden) {
    const c = esc.caras[i];
    const pol = c.poligono.map(proyectar);
    const n = c.normal;
    const k = 0.78 + 0.26 * Math.max(0, n[0] * luz[0] + n[1] * luz[1] + n[2] * luz[2]);
    const color = rgba(sombrear(c.color, k), c.alfa);
    trazar(ctx, pol);
    ctx.fillStyle = color;
    ctx.fill();
    if (c.borde) { ctx.strokeStyle = 'rgba(51,71,91,0.78)'; ctx.lineWidth = 1.1; } else { ctx.strokeStyle = color; ctx.lineWidth = 0.8; }
    ctx.stroke();
    poligonos.unshift([i, pol]);
  }
  if (sobre !== null) {
    const pol = poligonos.find(([i]) => i === sobre)?.[1];
    if (pol) {
      trazar(ctx, pol);
      ctx.fillStyle = 'rgba(255,255,255,0.2)';
      ctx.fill();
      ctx.strokeStyle = '#0f172a';
      ctx.lineWidth = 2.4;
      ctx.stroke();
    }
  }

  for (const l of esc.lineas) {
    ctx.strokeStyle = rgba(l.color);
    ctx.lineWidth = l.grosor;
    linea(ctx, proyectar(l.a), proyectar(l.b));
  }
  for (const c of esc.cotas) dibujarCota(ctx, proyectar, c, rotulos);
  const rotulados = new Set<number | string>();
  esc.flechas.forEach((f, k) => {
    if (f.normal && !ve(cam, f.normal)) return;
    const grupo = f.grupo ?? `f${k}`;
    const rotular = !!f.rotulo && !rotulados.has(grupo);
    if (rotular) rotulados.add(grupo);
    flecha(f, 1, rotular);
  });
  if (esc.viento) flecha(esc.viento, 1, true, 20);
  pendientes.forEach((p) => p());

  // Título.
  ctx.textAlign = 'left';
  ctx.textBaseline = 'alphabetic';
  ctx.fillStyle = TEXTO;
  ctx.font = `600 ${chico ? 13 : 15}px ${FUENTE}`;
  ctx.fillText(esc.titulo, 12, chico ? 20 : 24, ancho - 24);
  ctx.fillStyle = TEXTO_SUAVE;
  ctx.font = `${chico ? 11 : 12}px ${FUENTE}`;
  ctx.fillText(esc.subtitulo, 12, chico ? 36 : 42, ancho - 24);

  if (esc.leyenda) dibujarLeyenda(ctx, esc, ancho, alto, chico);
  dibujarEjes(ctx, proy, alto);
  return { poligonos, proyectar, hacia };
}

function envolver(ctx: CanvasRenderingContext2D, texto: string, x: number, y: number, max: number, alto: number) {
  const lineas: string[] = [];
  for (const parrafo of texto.split('\n')) {
    let actual = '';
    for (const palabra of parrafo.split(' ')) {
      const prueba = actual ? `${actual} ${palabra}` : palabra;
      if (ctx.measureText(prueba).width > max && actual) { lineas.push(actual); actual = palabra; } else actual = prueba;
    }
    lineas.push(actual);
  }
  lineas.forEach((l, i) => ctx.fillText(l, x, y + (i - (lineas.length - 1) / 2) * alto));
}

function trazar(ctx: CanvasRenderingContext2D, pol: [number, number][]) {
  ctx.beginPath();
  pol.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
  ctx.closePath();
}

function linea(ctx: CanvasRenderingContext2D, a: [number, number], b: [number, number]) {
  ctx.beginPath();
  ctx.moveTo(a[0], a[1]);
  ctx.lineTo(b[0], b[1]);
  ctx.stroke();
}

function pintarPiso(ctx: CanvasRenderingContext2D, esc: Escena, cam: Camara, proyectar: (p: P3) => [number, number]) {
  if (!esc.huella.length) return;
  const xs = esc.huella.map((q) => q[0]), ys = esc.huella.map((q) => q[1]);
  const extra = 0.25 * Math.max(Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys));
  const x0 = Math.min(...xs) - extra, x1 = Math.max(...xs) + extra, y0 = Math.min(...ys) - extra, y1 = Math.max(...ys) + extra;
  if (cam.inclinacion > 3) {
    trazar(ctx, ([[x0, y0, 0], [x1, y0, 0], [x1, y1, 0], [x0, y1, 0]] as P3[]).map(proyectar));
    ctx.fillStyle = 'rgba(255,255,255,0.47)';
    ctx.fill();
    ctx.strokeStyle = 'rgba(148,163,184,0.24)';
    ctx.lineWidth = 1;
    const paso = pasoGrilla(Math.max(x1 - x0, y1 - y0));
    for (let x = Math.ceil(x0 / paso) * paso; x <= x1; x += paso) linea(ctx, proyectar([x, y0, 0]), proyectar([x, y1, 0]));
    for (let y = Math.ceil(y0 / paso) * paso; y <= y1; y += paso) linea(ctx, proyectar([x0, y, 0]), proyectar([x1, y, 0]));
  }
  // Sombra: la huella agrandada, en capas cada vez más tenues.
  const cx = xs.reduce((a, b) => a + b, 0) / xs.length, cy = ys.reduce((a, b) => a + b, 0) / ys.length;
  for (const [k, a] of [[1.06, 18], [1.03, 22], [1, 28]]) {
    trazar(ctx, esc.huella.map((q) => proyectar([cx + (q[0] - cx) * k, cy + (q[1] - cy) * k, 0])));
    ctx.fillStyle = `rgba(15,23,42,${a / 255})`;
    ctx.fill();
  }
}

function dibujarFlecha(ctx: CanvasRenderingContext2D, proyectar: (p: P3) => [number, number], f: Flecha, alfa: number, rotular: boolean,
  punta: number, rotulos: Rect[], pendientes: (() => void)[]) {
  const a = proyectar(f.desde), b = proyectar(f.hasta);
  const dx = b[0] - a[0], dy = b[1] - a[1];
  const largo = Math.hypot(dx, dy);
  const color = rgba(f.color, alfa);
  if (largo < 2) { // vista de punta: un punto
    ctx.beginPath();
    ctx.arc(b[0], b[1], 3.5, 0, 2 * Math.PI);
    ctx.fillStyle = color;
    ctx.fill();
  } else {
    const ux = dx / largo, uy = dy / largo;
    const p = Math.min(punta, largo * 0.5), w = p * 0.5;
    const base: [number, number] = [b[0] - ux * p, b[1] - uy * p];
    if (alfa === 1) { // halo claro: la flecha se lee también sobre caras del mismo color
      ctx.strokeStyle = 'rgba(255,255,255,0.67)';
      ctx.lineWidth = f.grosor + 2.4;
      linea(ctx, a, base);
    }
    ctx.strokeStyle = color;
    ctx.lineWidth = f.grosor;
    linea(ctx, a, base);
    ctx.beginPath();
    ctx.moveTo(b[0], b[1]);
    ctx.lineTo(base[0] - uy * w, base[1] + ux * w);
    ctx.lineTo(base[0] + uy * w, base[1] - ux * w);
    ctx.closePath();
    ctx.fillStyle = color;
    ctx.fill();
  }
  if (rotular && f.rotulo) {
    // Rótulo en el extremo exterior: cola en presión (la flecha llega), punta en succión (la flecha sale).
    const enCola = f.normal === null || f.rotulo.startsWith('+');
    let [x, y] = enCola ? a : b;
    if (largo >= 2) { const s = enCola ? -1 : 1; x += (s * dx / largo) * 16; y += (s * dy / largo) * 12 + 10; }
    const c = f.normal !== null ? rgba(f.color) : TEXTO;
    pendientes.push(() => dibujarRotulo(ctx, x, y, f.rotulo, c, rotulos, true, f.normal === null));
  }
}

function dibujarRotulo(ctx: CanvasRenderingContext2D, x: number, y: number, texto: string, color: string, ocupados: Rect[],
  negrita = false, grande = false, fondo = true) {
  ctx.font = `${negrita ? '600 ' : ''}${grande ? 14 : 12}px ${FUENTE}`;
  const w = ctx.measureText(texto).width + 12, h = (grande ? 14 : 12) * 1.3 + 4;
  const limite = ctx.canvas.width / ctx.getTransform().a; // que el rótulo no se salga por los costados
  let r: Rect = { x: Math.max(2, Math.min(x - w / 2, limite - w - 2)), y: y - h - 4, w, h };
  for (let k = 1; k < 9; k++) { // corre el rótulo hacia arriba y abajo hasta que no pise a otro
    if (!ocupados.some((o) => cruzan(r, o))) break;
    r = { ...r, y: y - h - 4 + (-1) ** k * Math.floor((k + 1) / 2) * (h + 2) };
  }
  ocupados.push(r);
  if (fondo) {
    ctx.beginPath();
    ctx.roundRect(r.x, r.y, r.w, r.h, r.h / 2);
    ctx.fillStyle = 'rgba(255,255,255,0.92)';
    ctx.fill();
    ctx.strokeStyle = color.startsWith('rgba') ? color.replace(/,[\d.]+\)$/, ',0.35)') : 'rgba(31,41,55,0.35)';
    ctx.lineWidth = 1;
    ctx.stroke();
  }
  ctx.fillStyle = color;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.fillText(texto, r.x + r.w / 2, r.y + r.h / 2 + 0.5);
}

function dibujarCota(ctx: CanvasRenderingContext2D, proyectar: (p: P3) => [number, number], c: Cota, rotulos: Rect[]) {
  const o = c.desplazamiento;
  const a = proyectar([c.a[0] + o[0], c.a[1] + o[1], c.a[2] + o[2]]);
  const b = proyectar([c.b[0] + o[0], c.b[1] + o[1], c.b[2] + o[2]]);
  ctx.setLineDash([4, 3]);
  ctx.strokeStyle = 'rgba(71,85,105,0.43)';
  ctx.lineWidth = 1;
  linea(ctx, proyectar(c.a), a);
  linea(ctx, proyectar(c.b), b);
  ctx.setLineDash([]);
  ctx.strokeStyle = 'rgb(71,85,105)';
  ctx.lineWidth = 1.3;
  linea(ctx, a, b);
  const dx = b[0] - a[0], dy = b[1] - a[1], largo = Math.hypot(dx, dy);
  if (largo > 1) {
    const ux = dx / largo, uy = dy / largo;
    for (const [q, s] of [[a, 1], [b, -1]] as [[number, number], number][]) {
      linea(ctx, [q[0] - 5 * (ux - uy) * s, q[1] - 5 * (uy + ux) * s], [q[0] + 5 * (ux - uy) * s, q[1] + 5 * (uy + ux) * s]);
    }
  }
  dibujarRotulo(ctx, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 10, c.texto, 'rgb(71,85,105)', rotulos);
}

function dibujarLeyenda(ctx: CanvasRenderingContext2D, esc: Escena, ancho: number, alto: number, chico: boolean) {
  const ley = esc.leyenda!;
  const w = Math.min(460, ancho * (chico ? 0.5 : 0.6)), x0 = (ancho - w) / 2, y0 = alto - 46, h = 10;
  const grad = ctx.createLinearGradient(x0, 0, x0 + w, 0);
  for (const [t, c] of ley.paleta) grad.addColorStop(t, rgba(c));
  ctx.beginPath();
  ctx.roundRect(x0, y0, w, h, 5);
  ctx.fillStyle = grad;
  ctx.fill();
  ctx.strokeStyle = 'rgb(148,163,184)';
  ctx.lineWidth = 0.8;
  ctx.stroke();
  ctx.font = `11px ${FUENTE}`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'top';
  ley.marcas.forEach((m, k) => {
    const x = x0 + (w * k) / 4;
    ctx.strokeStyle = 'rgb(100,116,139)';
    linea(ctx, [x, y0 + h], [x, y0 + h + 3]);
    ctx.fillStyle = TEXTO_SUAVE;
    ctx.fillText(m, x, y0 + h + 4);
  });
  ctx.font = `600 11px ${FUENTE}`;
  ctx.textBaseline = 'middle';
  ctx.textAlign = 'right';
  ctx.fillStyle = 'rgb(40,90,155)';
  ctx.fillText(chico ? '← succ.' : '← succión', x0 - 8, y0 + h / 2);
  ctx.textAlign = 'left';
  ctx.fillStyle = 'rgb(163,58,41)';
  ctx.fillText(chico ? 'pres. →' : 'presión →', x0 + w + 8, y0 + h / 2);
  ctx.textAlign = 'center';
  ctx.textBaseline = 'alphabetic';
  ctx.font = `11px ${FUENTE}`;
  ctx.fillStyle = TEXTO_SUAVE;
  ctx.fillText(ley.titulo, ancho / 2, y0 - 6);
}

function dibujarEjes(ctx: CanvasRenderingContext2D, proy: Proyector, alto: number) {
  const o: [number, number] = [32, alto - 36];
  ctx.font = `11px ${FUENTE}`;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  for (const [eje, texto, color] of [[[1, 0, 0], 'x', '#b45309'], [[0, 1, 0], 'y', '#047857'], [[0, 0, 1], 'z', '#1d4ed8']] as [P3, string, string][]) {
    const dx = 22 * (eje[0] * proy.derecha[0] + eje[1] * proy.derecha[1] + eje[2] * proy.derecha[2]);
    const dy = -22 * (eje[0] * proy.arriba[0] + eje[1] * proy.arriba[1] + eje[2] * proy.arriba[2]);
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.lineWidth = 2;
    linea(ctx, o, [o[0] + dx, o[1] + dy]);
    const m = Math.hypot(dx, dy);
    if (m > 6) ctx.fillText(texto, o[0] + dx + (dx / m) * 8, o[1] + dy + (dy / m) * 8);
  }
}

// Estelas del viento sobre el modelo ya pintado (como `_pintar_flujo` del escritorio): las partículas tapadas por
// una cara de la estructura se atenúan y las visibles llevan la cabeza brillante.
function pintarFlujo(ctx: CanvasRenderingContext2D, esc: Escena, pintado: Pintado, flujo: FlujoViento) {
  const { proyectar, hacia } = pintado;
  if (!proyectar || !hacia) return;
  ctx.lineCap = 'round';
  const vidas = flujo.intensidades();
  flujo.estelas().forEach((estela, n) => {
    const vida = vidas[n];
    if (estela.length < 2 || vida <= 0.01) return;
    const cabeza = estela[estela.length - 1];
    const [sx, sy] = proyectar(cabeza);
    const tapada = pintado.poligonos.some(([i, pol]) => {
      if (!dentro(sx, sy, pol)) return false;
      const { normal: nn, poligono } = esc.caras[i];
      const q = poligono[0];
      const den = nn[0] * hacia[0] + nn[1] * hacia[1] + nn[2] * hacia[2];
      return den > 1e-6 && (nn[0] * (q[0] - cabeza[0]) + nn[1] * (q[1] - cabeza[1]) + nn[2] * (q[2] - cabeza[2])) / den > 0;
    });
    const pts = estela.map(proyectar);
    for (let k = 1; k < pts.length; k++) {
      const alfa = (k / pts.length) ** 1.6 * (tapada ? 60 : 215) * vida / 255;
      ctx.strokeStyle = `rgba(24,96,168,${alfa})`;
      ctx.lineWidth = 0.6 + (1.5 * k) / pts.length;
      linea(ctx, pts[k - 1], pts[k]);
    }
    if (!tapada) {
      const [hx, hy] = pts[pts.length - 1];
      ctx.fillStyle = `rgba(120,190,255,${0.9 * vida})`;
      ctx.beginPath();
      ctx.arc(hx, hy, 1.8, 0, 2 * Math.PI);
      ctx.fill();
    }
  });
}

const vistaInicial = (e: Escena): Camara => (e.vista ? { ...CAMARA_INICIAL, giro: e.vista[0], inclinacion: e.vista[1] } : CAMARA_INICIAL);

/** La escena con su vista inicial, como PNG (`data:`), para la memoria en PDF y Word. */
export const escenaAPng = (escena: Escena, ancho = 1150, alto = 720, escala = 2): string => {
  const lienzo = document.createElement('canvas');
  lienzo.width = ancho * escala;
  lienzo.height = alto * escala;
  const ctx = lienzo.getContext('2d')!;
  ctx.setTransform(escala, 0, 0, escala, 0, 0);
  pintar(ctx, escena, vistaInicial(escena), ancho, alto, null, false);
  return lienzo.toDataURL('image/png');
};

export const Visor3D: React.FC<{ escena: Escena | null; cargando?: boolean }> = ({ escena, cargando }) => {
  const caja = useRef<HTMLDivElement>(null);
  const lienzo = useRef<HTMLCanvasElement>(null);
  const capaViento = useRef<HTMLCanvasElement>(null);
  const [animando, setAnimando] = useState(false);
  const [tam, setTam] = useState({ w: 0, h: 0 });
  const [cam, setCam] = useState<Camara>(CAMARA_INICIAL);
  const [sobre, setSobre] = useState<number | null>(null);
  const [info, setInfo] = useState<{ x: number; y: number; titulo: string; detalle: string } | null>(null);
  const pintado = useRef<Pintado>({ poligonos: [] });
  const vistaPrevia = useRef<string>('');
  const punteros = useRef(new Map<number, { x: number; y: number }>());
  const gesto = useRef<{ pan: boolean; movido: boolean; dist?: number } | null>(null);

  // Al cambiar el tipo de vista (otra orientación inicial) se encuadra de nuevo; si no, se respeta la cámara.
  useEffect(() => {
    if (!escena) return;
    const clave = JSON.stringify(escena.vista);
    if (escena.caras.length && clave !== vistaPrevia.current) {
      setCam(vistaInicial(escena));
      vistaPrevia.current = clave;
    }
    setSobre(null);
    setInfo(null);
  }, [escena]);

  useEffect(() => {
    const el = caja.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setTam({ w: Math.round(e.contentRect.width), h: Math.round(e.contentRect.height) }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    const c = lienzo.current;
    if (!c || !escena || !tam.w || !tam.h) return;
    const ratio = window.devicePixelRatio || 1;
    c.width = Math.round(tam.w * ratio);
    c.height = Math.round(tam.h * ratio);
    const ctx = c.getContext('2d');
    if (!ctx) return;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    pintado.current = pintar(ctx, escena, cam, tam.w, tam.h, sobre, tam.w < 520);
  }, [escena, cam, sobre, tam]);

  // Animación del viento: se rearma con cada escena; la capa de arriba se pinta en cada cuadro sin repintar el modelo.
  const flujo = React.useMemo(() => (escena ? new FlujoViento(escena) : null), [escena]);
  const hayViento = !!flujo?.valido;
  useEffect(() => {
    const c = capaViento.current;
    if (!c || !animando || !flujo?.valido || !escena || !tam.w || !tam.h) return;
    const ratio = window.devicePixelRatio || 1;
    c.width = Math.round(tam.w * ratio);
    c.height = Math.round(tam.h * ratio);
    const ctx = c.getContext('2d');
    if (!ctx) return;
    let previo = performance.now();
    let id = 0;
    const cuadro = (ahora: number) => {
      flujo.avanzar((ahora - previo) / 1000);
      previo = ahora;
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      ctx.clearRect(0, 0, tam.w, tam.h);
      pintarFlujo(ctx, escena, pintado.current, flujo);
      id = requestAnimationFrame(cuadro);
    };
    id = requestAnimationFrame(cuadro);
    return () => { cancelAnimationFrame(id); ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, c.width, c.height); };
  }, [animando, flujo, escena, tam]);

  const restablecer = useCallback(() => { if (escena) setCam(vistaInicial(escena)); }, [escena]);

  const caraEn = (x: number, y: number) => pintado.current.poligonos.find(([, pol]) => dentro(x, y, pol))?.[0] ?? null;
  const mostrarInfo = (x: number, y: number) => {
    const i = caraEn(x, y);
    setSobre(i);
    const c = i !== null ? escena?.caras[i] : null;
    setInfo(c && (c.titulo || c.detalle) ? { x, y, titulo: c.titulo, detalle: c.detalle } : null);
  };
  const local = (e: React.PointerEvent | React.WheelEvent) => {
    const r = lienzo.current!.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  };

  const alBajar = (e: React.PointerEvent) => {
    lienzo.current?.setPointerCapture(e.pointerId);
    punteros.current.set(e.pointerId, local(e));
    const pan = e.button === 1 || e.button === 2 || e.shiftKey || punteros.current.size > 1;
    gesto.current = { pan, movido: false };
    if (punteros.current.size === 2) {
      const [p, q] = [...punteros.current.values()];
      gesto.current.dist = Math.hypot(p.x - q.x, p.y - q.y);
    }
    setInfo(null);
  };
  const alMover = (e: React.PointerEvent) => {
    const pos = local(e);
    const previo = punteros.current.get(e.pointerId);
    if (!previo || !gesto.current) {
      if (e.pointerType === 'mouse') mostrarInfo(pos.x, pos.y);
      return;
    }
    punteros.current.set(e.pointerId, pos);
    const g = gesto.current;
    const dx = pos.x - previo.x, dy = pos.y - previo.y;
    if (Math.abs(dx) + Math.abs(dy) > 0) g.movido = true;
    if (punteros.current.size === 2) {
      const [p, q] = [...punteros.current.values()];
      const dist = Math.hypot(p.x - q.x, p.y - q.y);
      const factor = g.dist ? dist / g.dist : 1;
      g.dist = dist;
      setCam((c) => limitar({ ...c, zoom: c.zoom * factor, dx: c.dx + dx / 2, dy: c.dy + dy / 2 }));
    } else if (g.pan) {
      setCam((c) => ({ ...c, dx: c.dx + dx, dy: c.dy + dy }));
    } else {
      setCam((c) => limitar({ ...c, giro: c.giro - dx * 0.45, inclinacion: c.inclinacion + dy * 0.35 }));
    }
  };
  const alSoltar = (e: React.PointerEvent) => {
    const g = gesto.current;
    punteros.current.delete(e.pointerId);
    if (punteros.current.size === 0) {
      if (g && !g.movido) { const p = local(e); mostrarInfo(p.x, p.y); }
      gesto.current = null;
    }
  };
  // La rueda se escucha a mano (pasiva = false) para que acerque el modelo sin desplazar la página.
  useEffect(() => {
    const c = lienzo.current;
    if (!c) return;
    const rueda = (e: WheelEvent) => {
      e.preventDefault();
      const f = e.deltaY < 0 ? 1.12 : 1 / 1.12;
      setCam((x) => limitar({ ...x, zoom: x.zoom * f }));
    };
    c.addEventListener('wheel', rueda, { passive: false });
    return () => c.removeEventListener('wheel', rueda);
  }, []);

  return (
    <div className="space-y-1.5">
      <div className="flex flex-wrap justify-end gap-1">
        {hayViento && (
          <button type="button" aria-pressed={animando} title="Líneas de corriente esquemáticas (no es un cálculo CFD)"
            onClick={() => setAnimando((a) => !a)}
            className={`mr-auto rounded-md border px-2 py-0.5 text-xs ${animando ? 'border-[#1a3b5d] bg-[#1a3b5d] text-white' : 'border-slate-300 bg-white/90 text-slate-700 hover:bg-white'}`}>
            {animando ? '■ Viento' : '▶ Viento'}
          </button>
        )}
        {VISTAS.map(([t, g, i]) => (
          <button key={t} type="button" title={`Vista ${t.toLowerCase()}`}
            onClick={() => (t === '3D' ? restablecer() : setCam({ ...CAMARA_INICIAL, giro: g, inclinacion: i }))}
            className="rounded-md border border-slate-300 bg-white/90 px-2 py-0.5 text-xs text-slate-700 hover:bg-white">{t}</button>
        ))}
        <button type="button" title="Restablecer la vista (también: doble clic)" onClick={restablecer}
          className="rounded-md border border-slate-300 bg-white/90 px-2 py-0.5 text-xs text-slate-700 hover:bg-white">⟲</button>
      </div>
      <div ref={caja} className="relative w-full h-[clamp(300px,92vw,560px)] max-h-[70vh] rounded-lg overflow-hidden border border-slate-200 select-none">
        <canvas ref={lienzo} className="absolute inset-0 w-full h-full touch-none cursor-grab active:cursor-grabbing" aria-label={escena?.titulo || 'Modelo 3D'}
          role="img" onPointerDown={alBajar} onPointerMove={alMover} onPointerUp={alSoltar} onPointerCancel={alSoltar}
          onPointerLeave={(e) => { if (e.pointerType === 'mouse' && !gesto.current) { setSobre(null); setInfo(null); } }}
          onDoubleClick={restablecer} onContextMenu={(e) => e.preventDefault()} />
        {animando && hayViento && <canvas ref={capaViento} className="absolute inset-0 w-full h-full pointer-events-none" aria-hidden="true" />}
        {info && (
          <div className="absolute z-10 pointer-events-none rounded-lg bg-slate-900/90 text-white text-xs px-2.5 py-1.5 shadow max-w-[16rem] whitespace-pre-line"
            style={{ left: Math.min(info.x + 12, Math.max(0, tam.w - 260)), top: Math.max(4, info.y - 12) }}>
            <b>{info.titulo}</b>{info.detalle ? `\n${info.detalle}` : ''}
          </div>
        )}
        {cargando && <div className="absolute bottom-2 right-2 text-[11px] text-slate-500 bg-white/80 rounded px-1.5">actualizando…</div>}
      </div>
    </div>
  );
};
