// Voladizos: armadura superior (momento negativo en el empotramiento) y corte, para losas huecas con capa y para
// steel deck. CIRSOC 201-25: φ = 0,9 en flexión y 0,75 en corte; barras ADN 420. Unidades: kg, cm, m.

import type { VerificationCheck } from "../types";
import { MPA_TO_KGCM2 } from "../constants";
import { combinacionUltima } from "./combinaciones";
import { fmtMax } from "./format";

export const REBAR_FY_MPA = 420; // ADN 420
export const CANTILEVER_COVER = 3.0; // cm, del borde superior al eje de las barras (recubrimiento 2,5 cm + medio diámetro)

export interface CantileverInputs {
  length: number; // m, desde la cara del apoyo
  edgeLoad: number; // kg/m, carga permanente en el borde (parapeto, baranda)
}

const BARS = [
  { d: 6, area: 0.283 },
  { d: 8, area: 0.503 },
  { d: 10, area: 0.785 },
  { d: 12, area: 1.131 },
];
const SPACINGS = [25, 20, 17.5, 15, 12.5, 10]; // cm

export interface CantileverDesign {
  wDead: number; wLive: number; // kg/m², cargas repartidas del voladizo (sin mayorar)
  MD: number; ML: number; Mu: number; // kgm/m, de las permanentes, de la sobrecarga y último
  VD: number; VL: number; Vu: number; // kg/m
  d: number; b: number; fc: number; // cm, cm (ancho comprimido), MPa
  AsReq: number; // cm²/m por flexión
  AsMin: number; // cm²/m, 0,0018·100·h
  AsDesign: number; // cm²/m
  bars?: { d: number; s: number; area: number }; // barras propuestas
  a: number; // cm, bloque de compresión con la armadura propuesta
  phiMn: number; // kgm/m con la armadura propuesta
  sectionOk: boolean; // la sección alcanza (si no, hay que aumentar el espesor)
  bw: number; rhoW: number; lambdaS: number; // cm, cuantía de la armadura propuesta y factor de tamaño
  phiVc: number; // kg/m
  hMin: number; // cm, Lv/10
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
  bComp: number; fcComp: number; // cm por metro y MPa, hormigón comprimido en la cara inferior
  webWidth: number; fcShear: number; // cm por metro y MPa, hormigón que resiste el corte
}): CantileverDesign => {
  const { length: Lv, edgeLoad: P } = p;
  const MD = (p.wDead * Lv * Lv) / 2 + P * Lv, ML = (p.wLive * Lv * Lv) / 2;
  const VD = p.wDead * Lv + P, VL = p.wLive * Lv;
  const Mu = combinacionUltima(MD, ML), Vu = combinacionUltima(VD, VL);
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
  const As = bars?.area ?? 0;
  const a = (As * fy) / (0.85 * fc * p.bComp);
  const phiMn = (phi * As * fy * (d - a / 2)) / 100;
  // Sin estribos (Tabla 22.5.5.1, ecuación c): Vc = 0,66·λs·ρw^⅓·√f'c·bw·d ≤ 0,42·√f'c·bw·d, λs = √(2/(1 + 0,004·d[mm])) ≤ 1
  const rhoW = As / (p.webWidth * d);
  const lambdaS = Math.min(1, Math.sqrt(2 / (1 + 0.04 * d)));
  const vc = Math.min(0.66 * lambdaS * Math.cbrt(rhoW), 0.42) * Math.sqrt(p.fcShear) * MPA_TO_KGCM2;
  return {
    wDead: p.wDead, wLive: p.wLive, MD, ML, Mu, VD, VL, Vu, d, b: p.bComp, fc: p.fcComp, AsReq, AsMin, AsDesign, bars, a, phiMn,
    sectionOk, bw: p.webWidth, rhoW, lambdaS, phiVc: 0.75 * vc * p.webWidth * d, hMin: (Lv * 100) / 10,
  };
};

// Las verificaciones del voladizo, iguales en los dos sistemas
export const cantileverChecks = (design: CantileverDesign, hTotal: number): VerificationCheck[] => [
  {
    label: "Voladizo: flexión negativa (Mu vs φMn)",
    value: design.Mu, limit: design.phiMn, unit: "kgm/m",
    passed: design.sectionOk && design.Mu <= design.phiMn,
    info: !design.sectionOk ? "La sección no alcanza: aumentar el espesor"
      : !design.bars ? "Hace falta más armadura que Ø12 c/10 cm: aumentar el espesor" : undefined,
  },
  {
    label: "Voladizo: corte en el empotramiento (Vu vs φVc)",
    value: design.Vu, limit: design.phiVc, unit: "kg/m",
    passed: design.Vu <= design.phiVc,
  },
  {
    label: "Voladizo: espesor mínimo sin calcular la flecha (Lv/10)",
    value: design.hMin, limit: hTotal, unit: "cm",
    passed: design.hMin <= hTotal + 1e-9,
    info: design.hMin > hTotal + 1e-9 ? "Aumentar el espesor o calcular la flecha aparte" : undefined,
  },
];

export const barsLabel = (bars?: { d: number; s: number }) =>
  bars ? `Ø${bars.d} c/${fmtMax(bars.s)} cm` : "—";

// Límite de la ficha SHAP para voladizos (con capa de 4 a 6 cm). undefined: la ficha no lo da, consultar a SHAP.
export const shapCantileverLimit = (type: string, thickness: number, series: number): number | undefined => {
  if (type === "SHAP30") return 1.2;
  if (series === 4) return 0.4;
  if (thickness >= 26) return 1.0;
  if (series === 3 && thickness >= 16) return 1.0;
  if (series <= 2) return 1.4;
  return undefined; // LH10 y LH12 serie 3
};
