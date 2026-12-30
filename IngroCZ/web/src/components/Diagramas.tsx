import React, { useMemo, useState } from 'react';
import type { Diagramas, Plano } from '../types';

// Esquemas (sección, elevación, pendiente) y diagramas de carga, M, V y flecha de una combinación: lo mismo que la
// pestaña «Diagramas» del escritorio (`ui_dibujos.py`), dibujado en SVG con los datos que ya resolvió el motor.
// Todo va con atributos SVG (sin clases) para que se vea igual al copiarlo a la memoria impresa.

const AZUL = '#1a5fb4', ROJO = '#c01c28', VERDE = '#26a269', AMARILLO = '#d4a20a', GRIS = '#767676', TXT = '#444';
const ANCHO = 760;
const F = 'Segoe UI, Arial, sans-serif';

const n = (v: number, d = 2) => v.toFixed(d).replace('.', ',');

// Divisiones «redondas» del eje (1, 2, 5 × 10^k).
const marcasEje = (a: number, b: number, cant = 5): number[] => {
  if (!(b > a)) return [a];
  const crudo = (b - a) / cant;
  const pot = 10 ** Math.floor(Math.log10(crudo));
  const paso = [1, 2, 5, 10].map((m) => m * pot).find((p) => p >= crudo) ?? crudo;
  const r: number[] = [];
  for (let v = Math.ceil(a / paso) * paso; v <= b + paso * 1e-6; v += paso) r.push(Math.abs(v) < paso * 1e-9 ? 0 : v);
  return r;
};

const Titulo: React.FC<{ texto: string }> = ({ texto }) => (
  <text x={ANCHO / 2} y={14} textAnchor="middle" fontSize={12} fontWeight={600} fill="#334155" fontFamily={F}>{texto}</text>
);

const Svg: React.FC<{ alto: number; children: React.ReactNode; ancho?: number }> = ({ alto, children, ancho = ANCHO }) => (
  <svg viewBox={`0 0 ${ancho} ${alto}`} width="100%" style={{ maxWidth: ancho, display: 'block', margin: '0 auto' }} fontFamily={F}
    xmlns="http://www.w3.org/2000/svg">
    <defs>
      <pattern id="achurado" patternUnits="userSpaceOnUse" width={6} height={6} patternTransform="rotate(45)">
        <rect width={6} height={6} fill="#76767622" /><line x1={0} y1={0} x2={0} y2={6} stroke="#76767666" strokeWidth={1.5} />
      </pattern>
      <marker id="punta" viewBox="0 0 10 10" refX={9} refY={5} markerWidth={6} markerHeight={6} orient="auto-start-reverse">
        <path d="M0,0 L10,5 L0,10 z" fill={VERDE} />
      </marker>
      <marker id="cota" viewBox="0 0 10 10" refX={9} refY={5} markerWidth={5} markerHeight={5} orient="auto-start-reverse">
        <path d="M0,0 L10,5 L0,10 z" fill={GRIS} />
      </marker>
    </defs>
    {children}
  </svg>
);

const Apoyo: React.FC<{ x: number; y: number; t?: number; color?: string }> = ({ x, y, t = 8, color = ROJO }) => (
  <path d={`M${x},${y} L${x - t * 0.8},${y + t * 1.3} L${x + t * 0.8},${y + t * 1.3} z`} fill={color} stroke={color === ROJO ? 'none' : GRIS} strokeWidth={0.6} />
);

// ---------------------------------------------------------------------------------------------- gráfico x–y
type Punto = { x: number; y: number; texto: string; estrella?: boolean };
type PropsCurva = {
  titulo: string; x: number[]; y: number[]; color: string; etiquetaY: string; xTotal: number;
  rangos?: [number, number][] | null; puntos?: Punto[]; lineasH?: { y: number; texto: string }[]; nota?: string;
  invertir?: boolean; // dibuja −y (M del lado traccionado, flecha hacia abajo); los textos muestran el valor real
};

const ML = 58, MR = 18, MT = 26, MB = 32, ALTO = 200;

const Curva: React.FC<PropsCurva> = ({ titulo, x, y, color, etiquetaY, xTotal, rangos, puntos = [], lineasH = [], nota, invertir }) => {
  const s = invertir ? -1 : 1;
  const ys = y.map((v) => v * s);
  const extra = lineasH.flatMap((l) => [l.y * s]);
  let yMin = Math.min(0, ...ys, ...extra), yMax = Math.max(0, ...ys, ...extra);
  if (yMax - yMin < 1e-9) { yMin -= 1; yMax += 1; }
  const pad = (yMax - yMin) * 0.3;
  yMin -= pad; yMax += pad;
  const W = ANCHO - ML - MR, H = ALTO - MT - MB;
  const px = (v: number) => ML + (v / (xTotal || 1)) * W;
  const py = (v: number) => MT + (1 - (v - yMin) / (yMax - yMin)) * H;
  const camino = x.map((xi, i) => `${i ? 'L' : 'M'}${px(xi).toFixed(1)},${py(ys[i]).toFixed(1)}`).join(' ');
  const area = x.length ? `${camino} L${px(x[x.length - 1]).toFixed(1)},${py(0).toFixed(1)} L${px(x[0]).toFixed(1)},${py(0).toFixed(1)} z` : '';
  const fuera: [number, number][] = [];
  if (rangos) {
    let c = 0;
    for (const [a, b] of [...rangos].sort((p, q) => p[0] - q[0])) { if (a > c) fuera.push([c, a]); c = Math.max(c, b); }
    if (c < xTotal) fuera.push([c, xTotal]);
  }
  const ty = marcasEje(yMin, yMax, 5), tx = marcasEje(0, xTotal, 8);
  return (
    <Svg alto={ALTO}>
      <Titulo texto={titulo} />
      {fuera.map(([a, b], i) => <rect key={i} x={px(a)} y={MT} width={px(b) - px(a)} height={H} fill="url(#achurado)" />)}
      {ty.map((v) => (
        <g key={v}>
          <line x1={ML} x2={ML + W} y1={py(v)} y2={py(v)} stroke="#e2e8f0" strokeWidth={0.8} />
          <text x={ML - 5} y={py(v) + 3.5} textAnchor="end" fontSize={10} fill={TXT}>{n(v * s, Math.abs(ty[1] - ty[0]) < 0.1 ? 3 : Math.abs(ty[1] - ty[0]) < 1 ? 2 : 1)}</text>
        </g>
      ))}
      {tx.map((v) => <text key={v} x={px(v)} y={ALTO - MB + 13} textAnchor="middle" fontSize={10} fill={TXT}>{n(v, xTotal < 5 ? 1 : 0)}</text>)}
      <text x={ML + W} y={ALTO - 4} textAnchor="end" fontSize={10} fill={TXT}>x [m]</text>
      <text x={12} y={MT + H / 2} textAnchor="middle" fontSize={10} fill={TXT} transform={`rotate(-90 12 ${MT + H / 2})`}>{etiquetaY}</text>
      <rect x={ML} y={MT} width={W} height={H} fill="none" stroke="#cbd5e1" strokeWidth={0.8} />
      <line x1={ML} x2={ML + W} y1={py(0)} y2={py(0)} stroke={GRIS} strokeWidth={0.9} />
      <path d={area} fill={color} fillOpacity={0.16} />
      <path d={camino} fill="none" stroke={color} strokeWidth={1.7} strokeLinejoin="round" />
      {lineasH.map((l, i) => (
        <g key={i}>
          <line x1={ML} x2={ML + W} y1={py(l.y * s)} y2={py(l.y * s)} stroke={ROJO} strokeWidth={0.9} strokeDasharray="5 3" />
          {i === 0 && <text x={ML + W - 4} y={py(l.y * s) + (l.y * s < 0 ? 12 : -4)} textAnchor="end" fontSize={10} fill={ROJO}>{l.texto}</text>}
        </g>
      ))}
      {nota && <text x={ML + W - 4} y={MT + 12} textAnchor="end" fontSize={10} fill={ROJO}>{nota}</text>}
      {puntos.map((p, i) => {
        const X = px(p.x), Y = py(p.y * s), arriba = p.y * s >= 0;
        const ancla = X < ML + 70 ? 'start' : X > ML + W - 70 ? 'end' : 'middle';
        const dx = ancla === 'start' ? 6 : ancla === 'end' ? -6 : 0;
        return (
          <g key={i}>
            {p.estrella
              ? <path transform={`translate(${X} ${Y})`} d="M0,-7 L2,-2.2 7,-2.2 3,1 4.5,6 0,3 -4.5,6 -3,1 -7,-2.2 -2,-2.2 z" fill={ROJO} stroke="#fff" strokeWidth={0.6} />
              : <circle cx={X} cy={Y} r={3} fill={ROJO} />}
            {p.texto.split('\n').map((t, j, a) => (
              <text key={j} x={X + dx} y={arriba ? Y - 10 - (a.length - 1 - j) * 12 : Y + 18 + j * 12} textAnchor={ancla}
                fontSize={10.5} fill={ROJO} fontWeight={p.estrella ? 700 : 400}>{t}</text>
            ))}
          </g>
        );
      })}
    </Svg>
  );
};

// ---------------------------------------------------------------------------------------------- carga
const Carga: React.FC<{ d: Diagramas; p: Plano; plano: 'fuerte' | 'débil' }> = ({ d, p, plano }) => {
  const g = d.geo, xTotal = g.luz * (g.n_apoyos - 1);
  const alto = 170, W = ANCHO - ML - MR, y0 = 92, h = 42;
  const px = (v: number) => ML + (v / xTotal) * W;
  const tramos: [number, number, number][] = p.q_por_luz
    ? p.q_por_luz.map((q, i) => [i * g.luz, (i + 1) * g.luz, q])
    : [[0, xTotal, p.q]];
  const qRef = Math.max(...tramos.map((t) => Math.abs(t[2])), 0);
  // Las reacciones van del lado opuesto a las flechas de carga (en succión, arriba de la viga).
  const succion = tramos.every((t) => t[2] <= 1e-9) && tramos.some((t) => t[2] < -1e-9);
  const yR = succion ? y0 - 12 : y0 + 26, yT = succion ? y0 - 24 : y0 + 40;
  const apoyos = Array.from({ length: g.n_apoyos }, (_, i) => i * g.luz);
  const titulo = p.q_por_luz ? `Carga distribuida — plano ${plano} — sobrecarga alternada por vano`
    : `Carga distribuida — plano ${plano} — q = ${n(p.q, 3)} kN/m`;
  return (
    <Svg alto={alto}>
      <Titulo texto={titulo} />
      {tramos.map(([a, b, q], i) => {
        if (Math.abs(q) < 1e-9) return null;
        const hh = h * (qRef ? Math.abs(q) / qRef : 1), arriba = q > 0, yq = arriba ? y0 - hh : y0 + hh;
        const nf = Math.max(Math.round((b - a) / (g.luz * 0.12)), 4);
        return (
          <g key={i}>
            <line x1={px(a)} x2={px(b)} y1={yq} y2={yq} stroke={VERDE} strokeWidth={1} />
            {Array.from({ length: nf + 1 }, (_, k) => {
              const xf = px(a + ((b - a) * k) / nf);
              return <line key={k} x1={xf} x2={xf} y1={yq} y2={y0 + (arriba ? -2 : 2)} stroke={VERDE} strokeWidth={1.1} markerEnd="url(#punta)" />;
            })}
            <text x={(px(a) + px(b)) / 2} y={arriba ? yq - 5 : yq + 13} textAnchor="middle" fontSize={p.q_por_luz ? 9.5 : 11} fill={VERDE}>q = {n(q, 3)} kN/m</text>
          </g>
        );
      })}
      <line x1={px(0)} x2={px(xTotal)} y1={y0} y2={y0} stroke={AZUL} strokeWidth={2.4} />
      {apoyos.map((x, i) => (
        <g key={i}>
          <Apoyo x={px(x)} y={y0} />
          <text x={px(x)} y={yR} textAnchor={i === 0 ? 'start' : i === apoyos.length - 1 ? 'end' : 'middle'} fontSize={10} fill={ROJO}>R={n(p.reacciones[i] ?? 0)} kN</text>
        </g>
      ))}
      {plano === 'débil' && g.x_tillas.map((x, i) => (
        <g key={`t${i}`}>
          <Apoyo x={px(x)} y={y0} t={6} color="#f5c211" />
          <text x={px(x)} y={yT} textAnchor="middle" fontSize={9} fill={GRIS}>{n(p.reacciones[g.n_apoyos + i] ?? 0)}</text>
        </g>
      ))}
    </Svg>
  );
};

// ---------------------------------------------------------------------------------------------- esquemas
const Seccion: React.FC<{ s: Diagramas['seccion']; lateral: boolean }> = ({ s, lateral }) => {
  const lineas = s.lineas.map((l) => (lateral ? l.map(([x, y]) => [-y, x] as [number, number]) : l));
  const todos = lineas.flat();
  const xMin = Math.min(...todos.map((p) => p[0])), xMax = Math.max(...todos.map((p) => p[0]));
  const yMin = Math.min(...todos.map((p) => p[1])), yMax = Math.max(...todos.map((p) => p[1]));
  const A = 300, AL = 260, mg = 62;
  const esc = Math.min((A - 2 * mg - 40) / (xMax - xMin || 1), (AL - 2 * mg + 10) / (yMax - yMin || 1));
  const cx = (A - 40) / 2 - ((xMin + xMax) / 2) * esc, cy = AL / 2 + 8 + ((yMin + yMax) / 2) * esc;
  const px = (x: number) => cx + x * esc, py = (y: number) => cy - y * esc;
  const colores = [AZUL, VERDE];
  const X0 = px(xMin), X1 = px(xMax), Y0 = py(yMax), Y1 = py(yMin);
  const cota = (x1: number, y1: number, x2: number, y2: number, t: string, tx: number, ty: number, rot = false) => (
    <g>
      <line x1={x1} y1={y1} x2={x2} y2={y2} stroke={GRIS} strokeWidth={0.9} markerStart="url(#cota)" markerEnd="url(#cota)" />
      <text x={tx} y={ty} fontSize={10.5} fill={TXT} textAnchor="middle" transform={rot ? `rotate(-90 ${tx} ${ty})` : undefined}>{t}</text>
    </g>
  );
  // La cota de B solo vale si el ancho dibujado es el de un ala: en la Z es B + B2 y en las armadas, el de los dos perfiles.
  const alaIgual = s.armado === 'simple' && s.tipo === 'C' && Math.abs(s.B2 - s.B) < 1e-6;
  const datos = [
    ...(alaIgual ? [] : s.armado !== 'simple' ? [`B = ${n(s.B, 0)} mm`] : [`B = ${n(s.B, 0)} mm (sup.)`, `B2 = ${n(s.B2, 0)} mm (inf.)`]),
    `D = ${n(s.D, 0)} mm`, `t = ${n(s.t, 1)} mm`, `R = ${n(s.R, 1)} mm`,
    ...(s.armado === 'simple' ? [] : ['canal A (azul) + B (verde)',
      s.armado === 'tubo' ? 'enfrentados por las alas' : s.separacion ? `${n(s.separacion, 0)} mm entre almas` : 'almas en contacto']),
  ];
  const armado = s.armado === 'tubo' ? 'tubo (C+C enfrentados)' : s.armado === 'espalda_espalda' ? 'espalda con espalda' : '';
  return (
    <Svg alto={AL} ancho={A}>
      <text x={A / 2} y={14} textAnchor="middle" fontSize={12} fontWeight={600} fill="#334155">
        Sección {s.tipo}{armado ? ` — ${armado}` : ''}{lateral ? ' (lateral, rotada 90°)' : ''}
      </text>
      {lineas.map((l, i) => (
        <g key={i}>
          <path d={l.map(([x, y], j) => `${j ? 'L' : 'M'}${px(x).toFixed(1)},${py(y).toFixed(1)}`).join(' ')}
            fill={colores[i]} fillOpacity={0.09} stroke={colores[i]} strokeWidth={2.2} strokeLinejoin="round" />
        </g>
      ))}
      {!lateral ? (
        <>
          {cota(X0 - 16, Y1, X0 - 16, Y0, `H = ${n(s.H, 0)} mm`, X0 - 22, (Y0 + Y1) / 2, true)}
          {alaIgual && cota(X0, Y0 - 14, X1, Y0 - 14, `B = ${n(s.B, 0)} mm`, (X0 + X1) / 2, Y0 - 19)}
        </>
      ) : (
        <>
          {cota(X0, Y1 + 14, X1, Y1 + 14, `H = ${n(s.H, 0)} mm`, (X0 + X1) / 2, Y1 + 27)}
          {alaIgual && cota(X1 + 14, Y1, X1 + 14, Y0, `B = ${n(s.B, 0)} mm`, X1 + 26, (Y0 + Y1) / 2, true)}
        </>
      )}
      {datos.map((t, i) => <text key={t} x={A - 4} y={AL - 6 - (datos.length - 1 - i) * 13} textAnchor="end" fontSize={10.5} fill={TXT}>{t}</text>)}
    </Svg>
  );
};

const Elevacion: React.FC<{ g: Diagramas['geo'] }> = ({ g }) => {
  const xTotal = g.luz * (g.n_apoyos - 1), alto = 120, y0 = 58, W = ANCHO - ML - MR;
  const px = (v: number) => ML + (v / xTotal) * W;
  const etiqueta = g.condicion === 'continua' ? 'pórtico' : 'apoyo';
  return (
    <Svg alto={alto}>
      <Titulo texto={`Elevación — ${g.condicion}, ${g.n_apoyos} apoyos, separación de tillas Lu = ${n(g.lu)} m`} />
      {g.solapes.map(([x, L], i) => <rect key={i} x={px(x - L / 2)} y={y0 - 22} width={px(x + L / 2) - px(x - L / 2)} height={44} fill="#f5c211" fillOpacity={0.35} />)}
      <line x1={px(0)} x2={px(xTotal)} y1={y0} y2={y0} stroke={AZUL} strokeWidth={2.6} />
      {g.x_tillas.map((x, i) => <line key={i} x1={px(x)} x2={px(x)} y1={y0 - 10} y2={y0 + 10} stroke={VERDE} strokeWidth={1.8} />)}
      {Array.from({ length: g.n_apoyos }, (_, i) => (
        <g key={i}>
          <Apoyo x={px(i * g.luz)} y={y0} t={9} />
          <text x={px(i * g.luz)} y={y0 + 30} textAnchor={i === 0 ? 'start' : i === g.n_apoyos - 1 ? 'end' : 'middle'} fontSize={10} fill={ROJO}>{etiqueta} {i + 1}</text>
        </g>
      ))}
      <g fontSize={10} fill={TXT}>
        <line x1={ML} x2={ML + 18} y1={alto - 8} y2={alto - 8} stroke={VERDE} strokeWidth={1.8} />
        <text x={ML + 24} y={alto - 4}>tilla</text>
        {g.solapes.length > 0 && <><rect x={ML + 64} y={alto - 14} width={18} height={10} fill="#f5c211" fillOpacity={0.35} /><text x={ML + 88} y={alto - 4}>empalme / solape</text></>}
      </g>
    </Svg>
  );
};

const Pendiente: React.FC<{ g: Diagramas['geo'] }> = ({ g }) => {
  const A = 300, AL = 260, a = (g.pendiente * Math.PI) / 180;
  const base = 190, alto = Math.min(base * Math.tan(a), 170), x0 = 50, y0 = AL - 40, r = 46;
  const arco = Array.from({ length: 25 }, (_, k) => {
    const t = (a * k) / 24;
    return `${k ? 'L' : 'M'}${(x0 + r * Math.cos(t)).toFixed(1)},${(y0 - r * Math.sin(t)).toFixed(1)}`;
  }).join(' ');
  return (
    <Svg alto={AL} ancho={A}>
      <text x={A / 2} y={14} textAnchor="middle" fontSize={12} fontWeight={600} fill="#334155">
        Corte — pendiente de cubierta
      </text>
      <line x1={x0} y1={y0} x2={x0 + base} y2={y0} stroke={GRIS} strokeDasharray="4 3" />
      <line x1={x0 + base} y1={y0} x2={x0 + base} y2={y0 - alto} stroke={GRIS} strokeDasharray="4 3" />
      <line x1={x0} y1={y0} x2={x0 + base} y2={y0 - alto} stroke={AZUL} strokeWidth={2.6} />
      <path d={arco} fill="none" stroke={ROJO} strokeWidth={1.3} />
      <text x={x0 + r} y={y0 + 16} textAnchor="middle" fontSize={11} fill={ROJO}>α = {n(g.pendiente, 1)}°</text>
    </Svg>
  );
};

export const Esquemas: React.FC<{ d: Diagramas }> = ({ d }) => (
  <div style={{ display: 'grid', gap: 12 }}>
    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: 12 }}>
      <Seccion s={d.seccion} lateral={d.geo.lateral} />
      {!d.geo.lateral && d.geo.pendiente > 0 && <Pendiente g={d.geo} />}
    </div>
    <Elevacion g={d.geo} />
  </div>
);

// ---------------------------------------------------------------------------------------------- diagramas
type Seleccion = { comb: number; plano: 'fuerte' | 'débil'; tramo: string };

export const useSeleccionDiagrama = (d: Diagramas | undefined) => {
  const [sel, setSel] = useState<Partial<Seleccion>>({});
  const tramos = d ? Object.keys(d.marcas) : [];
  const comb = d ? (sel.comb != null && sel.comb < d.combinaciones.length ? sel.comb : d.gobernante) : 0;
  const tramo = sel.tramo && tramos.includes(sel.tramo) ? sel.tramo : tramos[0] ?? '';
  return { sel: { comb, plano: sel.plano ?? 'fuerte', tramo } as Seleccion, setSel: (s: Partial<Seleccion>) => setSel((v) => ({ ...v, ...s })) };
};

export const GraficosCombinacion: React.FC<{ d: Diagramas; sel: Seleccion }> = ({ d, sel }) => {
  const c = d.combinaciones[sel.comb];
  const debil = sel.plano === 'débil';
  const p = debil ? c.debil : c.fuerte;
  const m = d.marcas[sel.tramo];
  const xTotal = d.geo.luz * (d.geo.n_apoyos - 1);
  const puntos = useMemo(() => {
    if (!p) return { M: [], V: [], d: [] };
    const cerca = (x: number) => p.x.reduce((b, xi, i) => (Math.abs(xi - x) < Math.abs(p.x[b] - x) ? i : b), 0);
    const ext = (arr: number[], f: (a: number, b: number) => boolean) => arr.reduce((b, v, i) => (f(v, arr[b]) ? i : b), 0);
    const pM: Punto[] = [], pV: Punto[] = [];
    const disenoM = !debil && m ? [m.M_pos, m.M_neg].filter((k) => k.comb === sel.comb && k.x != null) : [];
    if (!debil && m && disenoM.length) {
      const vistos = new Set<number>();
      for (const k of disenoM) {
        const i = cerca(k.x!);
        if (vistos.has(i) || Math.abs(p.M[i]) < 1e-9) continue;
        vistos.add(i);
        pM.push({ x: p.x[i], y: p.M[i], texto: `M cálculo = ${n(p.M[i], 3)} kN·m\nx = ${n(p.x[i])} m`, estrella: true });
      }
    } else {
      for (const i of new Set([ext(p.M, (a, b) => a > b), ext(p.M, (a, b) => a < b)])) {
        if (Math.abs(p.M[i]) > 1e-9) pM.push({ x: p.x[i], y: p.M[i], texto: `${n(p.M[i], 3)} kN·m\nx = ${n(p.x[i])} m` });
      }
    }
    if (!debil && m && m.V.comb === sel.comb && m.V.x != null) {
      // En un apoyo hay dos valores (antes y después del salto): el de cálculo es el mayor.
      const xV = p.x[cerca(m.V.x)];
      const i = p.x.reduce((b, xi, k) => (Math.abs(xi - xV) < 1e-6 && Math.abs(p.V[k]) > Math.abs(p.V[b]) ? k : b), cerca(m.V.x));
      pV.push({ x: p.x[i], y: p.V[i], texto: `V cálculo = ${n(p.V[i], 3)} kN\nx = ${n(p.x[i])} m`, estrella: true });
    } else {
      const i = ext(p.V.map(Math.abs), (a, b) => a > b);
      if (Math.abs(p.V[i]) > 1e-9) pV.push({ x: p.x[i], y: p.V[i], texto: `${n(p.V[i], 3)} kN\nx = ${n(p.x[i])} m` });
    }
    const i = ext(p.d.map(Math.abs), (a, b) => a > b);
    const pd: Punto[] = Math.abs(p.d[i]) > 1e-9 ? [{ x: p.x[i], y: p.d[i], texto: `δ = ${n(Math.abs(p.d[i]))} mm\nx = ${n(p.x[i])} m` }] : [];
    return { M: pM, V: pV, d: pd };
  }, [p, m, sel.comb, debil]);
  if (!p) return <p style={{ fontSize: 12, color: GRIS }}>Sin resultados en el plano débil para esta combinación.</p>;
  const lim = debil ? d.flecha_adm_mm.debil : d.flecha_adm_mm.fuerte;
  const dMax = Math.max(0, ...p.d.map(Math.abs));
  const aEscala = dMax >= 0.25 * lim;
  const plano = debil ? 'débil' : 'fuerte';
  return (
    <div style={{ display: 'grid', gap: 10 }}>
      <Carga d={d} p={p} plano={sel.plano} />
      <Curva titulo={`Momento M(x) — plano ${plano} (del lado de la fibra traccionada)`} x={p.x} y={p.M} color={AZUL}
        etiquetaY="M [kN·m]" xTotal={xTotal} rangos={m?.rangos} puntos={puntos.M} invertir />
      <Curva titulo={`Corte V(x) — plano ${plano}`} x={p.x} y={p.V} color={AMARILLO} etiquetaY="V [kN]" xTotal={xTotal}
        rangos={m?.rangos} puntos={puntos.V} />
      <Curva titulo={`Deformada δ(x) — plano ${plano} — ${c.ultima ? 'combinación última (la flecha se verifica en servicio)' : 'servicio'}`}
        x={p.x} y={p.d} color={VERDE} etiquetaY="δ [mm]" xTotal={xTotal} puntos={puntos.d} invertir
        lineasH={aEscala ? [{ y: lim, texto: `δadm = ${n(lim, 1)} mm` }, { y: -lim, texto: '' }] : []}
        nota={aEscala ? undefined : `δadm = ${n(lim, 1)} mm (fuera de escala)`} />
    </div>
  );
};

export const SelectorDiagrama: React.FC<{ d: Diagramas; sel: Seleccion; onChange: (s: Partial<Seleccion>) => void; titulos: Record<string, string> }> =
  ({ d, sel, onChange, titulos }) => {
    const clase = 'rounded-lg border border-slate-300 px-2 py-1 text-sm bg-white';
    const tramos = Object.keys(d.marcas);
    return (
      <div className="flex flex-wrap items-end gap-3 text-xs text-slate-600">
        <label className="flex flex-col gap-0.5 min-w-0 max-w-full">Combinación
          <select className={`${clase} max-w-full`} value={sel.comb} onChange={(e) => onChange({ comb: Number(e.target.value) })}>
            {d.combinaciones.map((c, i) => (
              <option key={i} value={i}>[{c.ultima ? 'ELU' : 'Servicio'}] {c.nombre}{i === d.gobernante ? '  ← gobierna M' : ''}</option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-0.5">Plano
          <select className={clase} value={sel.plano} onChange={(e) => onChange({ plano: e.target.value as Seleccion['plano'] })}>
            <option value="fuerte">fuerte</option><option value="débil">débil</option>
          </select>
        </label>
        {tramos.length > 1 && (
          <label className="flex flex-col gap-0.5">Tramo verificado (lo demás, achurado)
            <select className={clase} value={sel.tramo} onChange={(e) => onChange({ tramo: e.target.value })}>
              {tramos.map((t) => <option key={t} value={t}>{titulos[t] ?? t}</option>)}
            </select>
          </label>
        )}
      </div>
    );
  };
