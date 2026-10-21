import React from 'react';
import { PenTool } from 'lucide-react';
import { CatalogEntry, InputState } from '../types';
import { designation } from '../constants';
import { SteelDeckInputs, SteelDeckResult } from '../utils/steelDeck';
import { DECK } from '../steelDeck/alcor75';
import { fmt } from '../utils/format';

// Esquemas del caso dibujados con sus datos: corte transversal y esquema longitudinal de cada sistema.
// Los cortes están a escala; en los esquemas longitudinales el espesor se dibuja ampliado para que se lea.

const C = {
  concrete: '#cbd5e1', concreteEdge: '#475569', topping: '#e2e8f0', mortar: '#64748b', void: '#ffffff',
  steel: '#1e40af', mesh: '#b91c1c', support: '#94a3b8', dim: '#334155', note: '#0f172a', shore: '#a16207',
};
const FONT = { fontFamily: 'system-ui, sans-serif' };

// Cota horizontal con flechas y texto encima (o debajo)
const DimH = ({ x1, x2, y, text, below = false, ext }: { x1: number; x2: number; y: number; text: string; below?: boolean; ext?: number }) => (
  <g stroke={C.dim} strokeWidth={0.8} fill={C.dim} style={FONT}>
    {ext !== undefined && <><line x1={x1} y1={ext} x2={x1} y2={y + (below ? 3 : -3)} strokeDasharray="2 2" /><line x1={x2} y1={ext} x2={x2} y2={y + (below ? 3 : -3)} strokeDasharray="2 2" /></>}
    <line x1={x1} y1={y} x2={x2} y2={y} />
    <path d={`M${x1},${y} l5,-2.5 v5 z M${x2},${y} l-5,-2.5 v5 z`} stroke="none" />
    <text x={(x1 + x2) / 2} y={below ? y + 12 : y - 4} fontSize={11} textAnchor="middle" stroke="none">{text}</text>
  </g>
);

// Cota vertical con el texto a la derecha (o a la izquierda)
const DimV = ({ x, y1, y2, text, left = false }: { x: number; y1: number; y2: number; text: string; left?: boolean }) => (
  <g stroke={C.dim} strokeWidth={0.8} fill={C.dim} style={FONT}>
    <line x1={x} y1={y1} x2={x} y2={y2} />
    <path d={`M${x},${y1} l-2.5,5 h5 z M${x},${y2} l-2.5,-5 h5 z`} stroke="none" />
    <text x={left ? x - 5 : x + 5} y={(y1 + y2) / 2 + 4} fontSize={11} textAnchor={left ? 'end' : 'start'} stroke="none">{text}</text>
  </g>
);

// Rótulo con línea de referencia
const Leader = ({ x, y, tx, ty, text, anchor = 'start' }: { x: number; y: number; tx: number; ty: number; text: string; anchor?: 'start' | 'end' }) => (
  <g style={FONT}>
    <line x1={x} y1={y} x2={tx} y2={ty} stroke={C.dim} strokeWidth={0.7} />
    <circle cx={x} cy={y} r={1.6} fill={C.dim} />
    <text x={anchor === 'start' ? tx + 3 : tx - 3} y={ty + 4} fontSize={11} textAnchor={anchor} fill={C.note}>{text}</text>
  </g>
);

// Alvéolo de forma de estadio de área A y alto c. Vertical (ancho a ≤ c, semicírculos arriba y abajo):
// k·a² − c·a + A = 0 con k = 1 − π/4. Si A supera el círculo de diámetro c (losas finas), horizontal: A = c·(a − c) + π·c²/4.
export const stadiumArea = (a: number, c: number) => {
  const m = Math.min(a, c);
  return m * (Math.max(a, c) - m) + (Math.PI * m * m) / 4;
};
export const voidWidth = (A: number, c: number): number => {
  if (A > (Math.PI * c * c) / 4) return (A - (Math.PI * c * c) / 4) / c + c; // más que un círculo de diámetro c
  const k = 1 - Math.PI / 4;
  return (c - Math.sqrt(c * c - 4 * k * A)) / (2 * k);
};

// Geometría del corte de una losa SHAP: alvéolos cuyo vacío total da el área de hormigón que sale del peso de la ficha
export const shapSectionGeometry = (slab: CatalogEntry, width: number) => {
  const h = slab.thickness; // cm
  const b = width * 100; // cm
  const n = Math.max(3, Math.round(b / 12)); // un alvéolo cada ~12 cm (la ficha dibuja 5 en la SHAP 60)
  const pitch = b / n;
  const voidArea = Math.max(0, (b * h - (slab.area * b) / 100) / n); // cm² por alvéolo
  const c = Math.max(h - 2 * 2.0, h * 0.55); // alto del alvéolo: alas de ~2 cm
  const a = Math.min(voidWidth(voidArea, Math.min(c, h * 0.75)), pitch - 2.5);
  return { h, b, n, pitch, a, c: Math.min(c, h * 0.75) };
};

const Card = ({ title, children, note }: { title: string; children: React.ReactNode; note?: string }) => (
  <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-200">
    <div className="flex items-center gap-2 mb-3 border-b pb-2">
      <PenTool size={18} className="text-slate-600" />
      <h3 className="font-semibold text-slate-800">{title}</h3>
    </div>
    {children}
    {note && <p className="text-[11px] text-slate-500 mt-2">{note}</p>}
  </div>
);

// ---------- Losas SHAP ----------

// Corte transversal: una losa entera y el arranque de las vecinas, con las juntas llenas, la capa y la malla
export const ShapSection: React.FC<{ inputs: InputState; slab: CatalogEntry; mesh?: string }> = ({ inputs, slab, mesh }) => {
  const width = inputs.selection.line === 'SHAP 120' ? 1.2 : 0.6;
  const g = shapSectionGeometry(slab, width);
  const t = inputs.geometry.hasTopping ? inputs.geometry.toppingThickness * 100 : 0;
  const stub = 14; // cm de las losas vecinas
  const totalW = g.b + 2 * stub;
  const s = Math.min(640 / totalW, 9); // px por cm
  const x0 = 70, yTop = 50 + (t > 0 ? 0 : 0);
  const yS = yTop + t * s; // cara superior de la losa
  const H = g.h * s;
  const W = 70 + totalW * s + 170;
  const Hsvg = yS + H + 60;
  // Perfil del borde (junta, como el detalle de la ficha): en V hasta el contacto abajo, con buña inferior
  const edge = (x: number, dir: 1 | -1) => {
    const p = (dx: number, dy: number) => `${x + dir * dx * s},${yS + dy * s}`;
    return [p(1.2, 0), p(0.9, 0.2 * g.h), p(0.3, 0.75 * g.h), p(0, 0.82 * g.h), p(0, g.h - 0.5), p(0.5, g.h)];
  };
  const slabPoly = (xl: number, xr: number, left: boolean, right: boolean) => {
    const L = left ? edge(xl, 1) : [`${xl},${yS}`, `${xl},${yS + H}`];
    const R = right ? edge(xr, -1) : [`${xr},${yS}`, `${xr},${yS + H}`];
    return [...L, ...[...R].reverse()].join(' ');
  };
  const xa = x0, xb = x0 + stub * s, xc = xb + g.b * s, xd = xc + stub * s;
  const voids = Array.from({ length: g.n }, (_, i) => xb + (i + 0.5) * g.pitch * s);
  const r = (g.a * s) / 2;
  const vTop = yS + ((g.h - g.c) / 2) * s;
  const joint = (x: number) => (
    <polygon points={[...edge(x, -1), ...[...edge(x, 1)].reverse()].join(' ')} fill={C.mortar} />
  );
  return (
    <svg viewBox={`0 0 ${W} ${Hsvg}`} className="w-full h-auto" role="img" aria-label="Corte transversal de la losa">
      {t > 0 && <rect x={xa} y={yTop} width={xd - xa} height={t * s} fill={C.topping} stroke={C.concreteEdge} strokeWidth={0.8} />}
      {t > 0 && <line x1={xa + 4} x2={xd - 4} y1={yTop + t * s * 0.45} y2={yTop + t * s * 0.45} stroke={C.mesh} strokeWidth={1.4} strokeDasharray="1 5" strokeLinecap="round" />}
      {joint(xb)}{joint(xc)}
      <polygon points={slabPoly(xa, xb, false, true)} fill={C.concrete} stroke={C.concreteEdge} strokeWidth={0.8} />
      <polygon points={slabPoly(xb, xc, true, true)} fill={C.concrete} stroke={C.concreteEdge} strokeWidth={1} />
      <polygon points={slabPoly(xc, xd, true, false)} fill={C.concrete} stroke={C.concreteEdge} strokeWidth={0.8} />
      {voids.map((cx, i) => (
        <rect key={i} x={cx - r} y={vTop} width={2 * r} height={g.c * s} rx={Math.min(r, (g.c * s) / 2)} fill={C.void} stroke={C.concreteEdge} strokeWidth={0.6} />
      ))}
      {/* Cordones de pretensado entre alvéolos */}
      {Array.from({ length: g.n + 1 }, (_, i) => xb + i * g.pitch * s).slice(1, -1).map((x, i) => (
        <circle key={i} cx={x} cy={yS + H - 3.2 * s} r={Math.max(1.6, 0.45 * s)} fill={C.steel} />
      ))}
      <DimH x1={xb} x2={xc} y={yS + H + 22} text={`${fmt(width, 2)} m`} below ext={yS + H + 3} />
      <DimV x={xa - 14} y1={yS} y2={yS + H} text={`${fmt(g.h, g.h % 1 ? 1 : 0)} cm`} left />
      {t > 0 && <DimV x={xd + 12} y1={yTop} y2={yS} text={`${fmt(t, t % 1 ? 1 : 0)} cm`} />}
      <Leader x={(xb + xc) / 2 + g.pitch * s * 0.5} y={yS + H * 0.5} tx={xd + 40} ty={yS + H * 0.75} text={designation(inputs.selection.line, slab)} />
      <Leader x={xc} y={yS + H * 0.4} tx={xd + 40} ty={yS + H + 20} text="Junta: mortero 1:3" />
      {t > 0 && <Leader x={xc + 30} y={yTop + t * s * 0.45} tx={xd + 40} ty={yTop - 18} text={mesh ? `Malla ${mesh.split(' ')[0]}` : 'Malla'} />}
      {t > 0 && <Leader x={xb + 30} y={yTop + t * s * 0.4} tx={xb + 30} ty={yTop - 24} text={`Capa H${inputs.materials.concreteGrade}`} />}
    </svg>
  );
};

// Esquema de un tramo en elevación: apoyos, luz, carga, voladizo y puntales
const SpanElevation: React.FC<{
  span: number; spanLabel: string; bearing: string; thicknessPx: number; toppingPx: number; load: string;
  cantilever?: number; shores?: number; spans?: number; deck?: boolean; supportsLabel: string;
}> = ({ span, spanLabel, bearing, thicknessPx, toppingPx, load, cantilever = 0, shores = 0, spans = 1, deck = false, supportsLabel }) => {
  const total = span * spans + cantilever;
  const W = 720, x0 = 40, usable = W - 2 * x0;
  const s = usable / total; // px por m
  const yTop = 70, sw = 14; // ancho del apoyo dibujado
  const ySlab = yTop + toppingPx;
  const yBot = ySlab + thicknessPx;
  const yGround = yBot + 70;
  const supports = Array.from({ length: spans + 1 }, (_, i) => x0 + i * span * s);
  const xEnd = x0 + (span * spans + cantilever) * s;
  const shoreXs = supports.slice(0, -1).flatMap(xs => Array.from({ length: shores }, (_, k) => xs + ((k + 1) * span * s) / (shores + 1)));
  const arrows = Array.from({ length: Math.floor((xEnd - x0) / 28) + 1 }, (_, i) => x0 + i * 28);
  return (
    <svg viewBox={`0 0 ${W} ${yGround + 46}`} className="w-full h-auto" role="img" aria-label="Esquema longitudinal">
      <g stroke="#dc2626" strokeWidth={0.9} fill="#dc2626">
        <line x1={x0} x2={xEnd} y1={yTop - 30} y2={yTop - 30} />
        {arrows.map((x, i) => <g key={i}><line x1={x} x2={x} y1={yTop - 30} y2={yTop - 6} /><path d={`M${x},${yTop - 3} l-3,-6 h6 z`} stroke="none" /></g>)}
        <text x={x0 + 4} y={yTop - 36} fontSize={11} stroke="none" style={FONT}>{load}</text>
      </g>
      {toppingPx > 0 && <rect x={x0 - sw / 2} y={yTop} width={xEnd - x0 + sw / 2} height={toppingPx} fill={C.topping} stroke={C.concreteEdge} strokeWidth={0.8} />}
      <rect x={x0 - sw / 2} y={ySlab} width={xEnd - x0 + sw / 2} height={thicknessPx} fill={deck ? C.topping : C.concrete} stroke={C.concreteEdge} strokeWidth={0.8} />
      {deck && <path d={`M${x0 - sw / 2},${yBot} H${xEnd}`} stroke={C.steel} strokeWidth={2.2} />}
      {supports.map((x, i) => (
        <g key={i}>
          <rect x={x - sw / 2} y={yBot} width={sw} height={yGround - yBot} fill={C.support} stroke={C.concreteEdge} strokeWidth={0.6} />
        </g>
      ))}
      {shoreXs.map((x, i) => (
        <g key={i} stroke={C.shore} strokeWidth={1.6}>
          <line x1={x} x2={x} y1={yBot} y2={yGround} strokeDasharray="6 3" />
          <line x1={x - 7} x2={x + 7} y1={yBot + 1} y2={yBot + 1} />
          <line x1={x - 7} x2={x + 7} y1={yGround} y2={yGround} />
        </g>
      ))}
      {cantilever > 0 && (
        <g stroke={C.shore} strokeWidth={1.6}>
          <line x1={xEnd - 6} x2={xEnd - 6} y1={yBot} y2={yGround} strokeDasharray="6 3" />
          <line x1={xEnd - 13} x2={xEnd + 1} y1={yGround} y2={yGround} />
        </g>
      )}
      <line x1={x0 - 30} x2={xEnd + 20} y1={yGround} y2={yGround} stroke={C.dim} strokeWidth={0.8} />
      {supports.slice(0, -1).map((x, i) => (
        <DimH key={i} x1={x} x2={x + span * s} y={yGround + 18} text={spanLabel} below />
      ))}
      {cantilever > 0 && <DimH x1={supports[spans]} x2={xEnd} y={yGround + 18} text={`voladizo ${fmt(cantilever, 2)} m`} below />}
      <text x={supports[0] + sw / 2 + 4} y={yBot + 16} fontSize={10} fill={C.note} style={FONT}>{bearing}</text>
      <text x={W - x0} y={yGround + 42} fontSize={10} fill="#64748b" textAnchor="end" style={FONT}>{supportsLabel}</text>
    </svg>
  );
};

export const ShapSchemes: React.FC<{ inputs: InputState; slab: CatalogEntry; mesh?: string; shored: boolean }> = ({ inputs, slab, mesh, shored }) => {
  const g = inputs.geometry;
  const t = g.hasTopping ? g.toppingThickness * 100 : 0;
  const scale = 26 / Math.max(slab.thickness + t, 1);
  const cv = inputs.cantilever && inputs.cantilever.length > 0 ? inputs.cantilever.length : 0;
  return (
    <>
      <ShapSection inputs={inputs} slab={slab} mesh={mesh} />
      <SpanElevation
        span={g.span} spanLabel={`luz libre ${fmt(g.span, 2)} m`} bearing="apoyo ≥ 7 cm"
        thicknessPx={slab.thickness * scale} toppingPx={t * scale}
        load={`D = ${fmt(inputs.loads.deadLoad)} kg/m² + L = ${fmt(inputs.loads.liveLoad)} kg/m²`}
        cantilever={cv} shores={shored && g.hasTopping ? 1 : 0}
        supportsLabel="Apoyos: encadenado o viga de hormigón o acero, coplanares"
      />
    </>
  );
};

export const SHAP_SCHEMES_NOTE = 'Corte a escala: el tamaño de los alvéolos sale del peso propio de la ficha (su forma es ilustrativa). En el esquema longitudinal el espesor está ampliado; en marrón, puntales (provisorios).';

export const ShapSchemesCard: React.FC<React.ComponentProps<typeof ShapSchemes>> = (props) => (
  <Card title="Esquemas del entrepiso" note={SHAP_SCHEMES_NOTE}><ShapSchemes {...props} /></Card>
);

// ---------- Steel deck ----------

// Corte transversal de un metro: placa trapezoidal, hormigón sobre la cresta, malla y conectores
export const DeckSection: React.FC<{ inputs: SteelDeckInputs; r: SteelDeckResult }> = ({ inputs, r }) => {
  const hr = DECK.ribHeight; // mm
  const hc = inputs.topping;
  const width = DECK.usefulWidth; // una placa: 850 mm
  const { pitch, edgeToCrest, crests } = DECK.profile;
  // Nervio de hormigón con el ancho medio del manual (Wr/Cs); las almas inclinadas abren 33 mm de cada lado, como el
  // dibujo del detalle 1 (valle ≈ 110 mm, cresta ≈ 110 mm)
  const mean = r.deflection.ribRatio * pitch;
  const slope = 33;
  const crestTop = pitch - (mean + slope);
  const s = 640 / width;
  const x0 = 60, yTop = 60;
  const yCrest = yTop + hc * s, yBot = yCrest + hr * s;
  const crestXs = Array.from({ length: crests }, (_, i) => edgeToCrest + i * pitch);
  const X = (mm: number) => x0 + mm * s;
  // Perfil de la chapa: valles (sobre los apoyos) abajo, crestas arriba; empieza y termina en medio valle (las pestañas)
  let d = `M${X(0)},${yBot}`;
  for (const c of crestXs) {
    d += ` L${X(c - crestTop / 2 - slope)},${yBot} L${X(c - crestTop / 2)},${yCrest} L${X(c + crestTop / 2)},${yCrest} L${X(c + crestTop / 2 + slope)},${yBot}`;
  }
  d += ` L${X(width)},${yBot}`;
  const concrete = `${d} L${X(width)},${yTop} L${X(0)},${yTop} Z`;
  const W = x0 + width * s + 250;
  const valleys = crestXs.slice(0, -1).map(c => c + pitch / 2);
  return (
    <svg viewBox={`0 0 ${W} ${yBot + 44}`} className="w-full h-auto" role="img" aria-label="Corte transversal del steel deck">
      <path d={concrete} fill={C.topping} stroke="none" />
      <rect x={X(0)} y={yTop} width={width * s} height={hc * s} fill="none" stroke={C.concreteEdge} strokeWidth={0.6} />
      <line x1={X(5)} x2={X(width - 5)} y1={yTop + DECK.mesh.cover * 10 * s} y2={yTop + DECK.mesh.cover * 10 * s} stroke={C.mesh} strokeWidth={1.4} strokeDasharray="1 5" strokeLinecap="round" />
      <path d={d} fill="none" stroke={C.steel} strokeWidth={2} />
      {inputs.connectors && valleys.map((c, i) => (
        <g key={i} fill={C.dim}>
          <rect x={X(c) - 2.2} y={yBot - (hr + 38.1 + 20) * s} width={4.4} height={(hr + 38.1 + 20) * s} />
          <rect x={X(c) - 6} y={yBot - (hr + 38.1 + 20) * s} width={12} height={3.5} />
        </g>
      ))}
      <DimH x1={X(crestXs[0])} x2={X(crestXs[1])} y={yTop - 14} text={`${pitch} mm`} />
      <DimH x1={X(0)} x2={X(width)} y={yBot + 16} text={`ancho útil ${width} mm`} below />
      <DimV x={X(width) + 14} y1={yTop} y2={yCrest} text={`${hc} mm`} />
      <DimV x={X(width) + 14} y1={yCrest} y2={yBot} text={`${hr} mm`} />
      <DimV x={x0 - 14} y1={yTop} y2={yBot} text={`${r.totalThickness} mm`} left />
      <Leader x={X(crestXs[crests - 1] - crestTop / 2 - slope / 2)} y={yBot - hr * s * 0.5} tx={X(width) + 70} ty={yBot + 4} text={`Alcor 75 cal. ${inputs.gauge} (${fmt(r.section.t, 2)} mm)`} />
      <Leader x={X(width) - 40} y={yTop + DECK.mesh.cover * 10 * s} tx={X(width) + 70} ty={yTop - 6} text={`Malla ${DECK.mesh.name.split(' ')[0]}`} />
      <Leader x={X(width) - 150} y={yTop + hc * s * 0.6} tx={X(width) + 70} ty={yTop - 26} text={`Hormigón H${inputs.concreteGrade}`} />
      {inputs.connectors && <Leader x={X(valleys[0])} y={yCrest - 4} tx={X(width) + 70} ty={yCrest + 22} text={`Conector Ø ${DECK.connector.diameter} por valle`} />}
    </svg>
  );
};

export const DeckSchemes: React.FC<{ inputs: SteelDeckInputs; r: SteelDeckResult }> = ({ inputs, r }) => {
  const scale = 26 / (r.totalThickness / 10);
  const cv = inputs.cantilever && inputs.cantilever.length > 0 ? inputs.cantilever.length : 0;
  return (
    <>
      <DeckSection inputs={inputs} r={r} />
      <SpanElevation
        span={inputs.span} spanLabel={`${fmt(inputs.span, 2)} m entre ejes`} bearing={`pisada ≥ ${DECK.minEndBearing} cm`}
        thicknessPx={(DECK.ribHeight / 10) * scale} toppingPx={(inputs.topping / 10) * scale} deck
        load={`D = ${fmt(inputs.deadLoad)} kg/m² + L = ${fmt(inputs.liveLoad)} kg/m²`}
        cantilever={cv} spans={inputs.spans} shores={r.unshored.required ? r.unshored.shoreLines : 0}
        supportsLabel={`Placa continua sobre ${inputs.spans === 1 ? '1 tramo' : `${inputs.spans}${inputs.spans === 3 ? ' o más' : ''} tramos`} al hormigonar`}
      />
    </>
  );
};

export const DECK_SCHEMES_NOTE = 'Corte a escala de una placa (850 mm): nervio de 75 mm y crestas cada 286 mm del detalle 1 de los Detalles constructivos Alcor 75; ancho medio del nervio del volumen de hormigón del manual. En el esquema longitudinal el espesor está ampliado; en marrón, puntales al hormigonar.';

export const DeckSchemesCard: React.FC<React.ComponentProps<typeof DeckSchemes>> = (props) => (
  <Card title="Esquemas del entrepiso" note={DECK_SCHEMES_NOTE}><DeckSchemes {...props} /></Card>
);
