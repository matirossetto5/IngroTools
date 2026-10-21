// Voladizos: armadura superior (momento negativo en el empotramiento) y corte, para losas huecas con capa y para
// steel deck. CIRSOC 201: φ = 0,9 en flexión y 0,75 en corte; barras ADN 420. Unidades: kg, cm, m.

const MPA_TO_KGCM2 = 1 / 0.0980665;
export const REBAR_FY_MPA = 420; // ADN 420
export const CANTILEVER_COVER = 3.0; // cm, del borde superior al eje de las barras (recubrimiento 2,5 cm + medio diámetro)

export interface CantileverInputs {
  length: number; // m, desde la cara del apoyo
  edgeLoad: number; // kg/m, carga permanente en el borde (parapeto, baranda)
}

export const BARS = [
  { d: 6, area: 0.283 },
  { d: 8, area: 0.503 },
  { d: 10, area: 0.785 },
  { d: 12, area: 1.131 },
];
const SPACINGS = [25, 20, 17.5, 15, 12.5, 10]; // cm

export interface CantileverDesign {
  wDead: number; wLive: number; // kg/m², cargas repartidas del voladizo (sin mayorar)
  Mu: number; // kgm/m
  Vu: number; // kg/m
  d: number; b: number; fc: number; // cm, cm (ancho comprimido), MPa
  AsReq: number; // cm²/m por flexión
  AsMin: number; // cm²/m, 0,0018·100·h
  AsDesign: number; // cm²/m
  bars?: { d: number; s: number; area: number }; // barras propuestas
  a: number; // cm, bloque de compresión con la armadura propuesta
  phiMn: number; // kgm/m con la armadura propuesta
  sectionOk: boolean; // la sección alcanza (si no, hay que aumentar el espesor)
  phiVc: number; // kg/m
}

// Barras de menor área por metro que cubren As, con separación de 10 a 25 cm
export const chooseBars = (As: number) => {
  let best: { d: number; s: number; area: number } | undefined;
  for (const bar of BARS) {
    for (const s of SPACINGS) {
      const area = (bar.area * 100) / s;
      if (area >= As - 1e-9 && (!best || area < best.area - 1e-9)) best = { d: bar.d, s, area };
    }
  }
  return best;
};

export const designCantilever = (p: {
  length: number; edgeLoad: number;
  wDead: number; wLive: number; // kg/m²
  hTotal: number; // cm, altura total en el empotramiento
  bComp: number; // cm, ancho de hormigón comprimido en la cara inferior por metro
  fcComp: number; // MPa, del hormigón comprimido
  shearArea: number; // cm² por metro que resiste el corte (sin armadura de corte)
  fcShear: number; // MPa
}): CantileverDesign => {
  const { length: Lv, edgeLoad: P } = p;
  const wu = 1.2 * p.wDead + 1.6 * p.wLive;
  const Mu = (wu * Lv * Lv) / 2 + 1.2 * P * Lv; // kgm/m
  const Vu = wu * Lv + 1.2 * P; // kg/m
  const d = p.hTotal - CANTILEVER_COVER;
  const fy = REBAR_FY_MPA * MPA_TO_KGCM2;
  const fc = p.fcComp * MPA_TO_KGCM2;
  const phi = 0.9;
  // Mu = φ·As·fy·(d − a/2), a = As·fy/(0,85·f'c·b)  →  As = 0,85·f'c·b·d/fy·(1 − √(1 − 2·Mu/(φ·0,85·f'c·b·d²)))
  const k = (2 * Mu * 100) / (phi * 0.85 * fc * p.bComp * d * d);
  const sectionOk = k <= 1;
  const AsReq = sectionOk ? ((0.85 * fc * p.bComp * d) / fy) * (1 - Math.sqrt(1 - k)) : NaN;
  const AsMin = 0.0018 * 100 * p.hTotal;
  const AsDesign = sectionOk ? Math.max(AsReq, AsMin) : NaN;
  const bars = sectionOk ? chooseBars(AsDesign) : undefined;
  const AsProv = bars?.area ?? 0;
  const a = (AsProv * fy) / (0.85 * fc * p.bComp);
  const phiMn = (phi * AsProv * fy * (d - a / 2)) / 100;
  const phiVc = 0.75 * 0.17 * Math.sqrt(p.fcShear) * MPA_TO_KGCM2 * p.shearArea;
  return { wDead: p.wDead, wLive: p.wLive, Mu, Vu, d, b: p.bComp, fc: p.fcComp, AsReq, AsMin, AsDesign, bars, a, phiMn, sectionOk, phiVc };
};

export const barsLabel = (bars?: { d: number; s: number }) =>
  bars ? `Ø${bars.d} c/${String(bars.s).replace(".", ",")} cm` : "—";

// Límite de la ficha SHAP para voladizos (con capa de 4 a 6 cm). undefined: la ficha no lo da, consultar a SHAP.
export const shapCantileverLimit = (type: string, thickness: number, series: number): number | undefined => {
  if (type === "SHAP30") return 1.2;
  if (series === 4) return 0.4;
  if (thickness >= 26) return 1.0;
  if (series === 3 && thickness >= 16) return 1.0;
  if (series <= 2) return 1.4;
  return undefined; // LH10 y LH12 serie 3
};
