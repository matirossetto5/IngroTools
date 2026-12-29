import type { CantileverDesign, CantileverInputs } from "./utils/cantilever";

export interface CatalogEntry {
  type: string;
  thickness: number; // cm
  series: number;
  seriesLabel?: string; // etiqueta del fabricante si no es numérica (SHAP 30: A, B, C)
  lines: string[]; // líneas en las que se fabrica ('SHAP 30', 'SHAP 60', 'SHAP 120')
  weight: number; // kg/m²
  madm: number; // kgm/m, momento admisible de servicio de la ficha
  mortar?: number; // litros por metro de junta (consumo de mortero, ficha SHAP)
  // Solo SHAP 30: Madm con capa de compresión de la ficha, por tramos de luz libre (el primero cuya luz no se supera;
  // sin maxSpan vale para cualquier luz)
  madmTopping?: Array<{ maxSpan?: number; madm: number }>;
  pieceLength?: { min: number; max: number }; // m, longitudes estándar de la serie (SHAP 30)
  // Estimadas (la ficha no las da), por metro de ancho; ver constants.ts
  area: number; // cm²
  inertia: number; // cm⁴
  tendonForce: number; // kg, fuerza de los cordones en rotura (T)
  prestressForce: number; // kg, pretensado efectivo (Pe)
  eccentricity: number; // cm
  webWidth: number; // cm, suma de los anchos de almas (bw)
}

interface Geometry {
  span: number; // m, luz libre
  hasTopping: boolean; // capa de compresión
  toppingThickness: number; // m
  isRoughSurface: boolean; // rugosidad intencional ≥ 6 mm en la cara superior de la losa
  shored: boolean; // una línea de puntales al centro mientras se hormigona la capa
}

interface Materials {
  concreteGrade: number; // MPa, hormigón de la capa
}

interface Loads {
  deadLoad: number; // kg/m², muerta adicional (pisos, cielorraso)
  liveLoad: number; // kg/m², sobrecarga de uso
}

export interface InputState {
  selection: { line: string; type: string; series: number };
  geometry: Geometry;
  materials: Materials;
  loads: Loads;
  cantilever?: CantileverInputs; // voladizo en un extremo (opcional)
}

export interface VerificationCheck {
  label: string;
  value: number;
  limit: number;
  unit: string;
  passed: boolean;
  info?: string; // aclaración (por ejemplo, «Requiere macizado»)
  estimated?: boolean; // depende de propiedades de sección estimadas: no usar sola para decidir
}

// Corte vertical en una sección (CIRSOC 201, 22.5.6.3). Tensiones en kg/cm², esfuerzos en kg, momentos en kgm.
export interface ShearSection {
  x: number; // m, desde el apoyo teórico
  transfer: number; // fracción del pretensado ya transferida al hormigón (0 a 1)
  Vu: number;
  fpc: number; // compresión por pretensado en el baricentro de la sección que resiste
  Vcw: number;
  fpe: number; fd: number; // tensiones en la fibra inferior: pretensado y cargas permanentes
  Vd: number;
  Mcre: number;
  Vci: number; // infinito en el apoyo, donde el momento es nulo
  phiVn: number; // 0,75·mín(Vci, Vcw)
}

export interface CalculationResult {
  slab: CatalogEntry;
  designSpan: number; // m, luz de cálculo = luz libre + 0,10
  loads: {
    self: number; topping: number; dead: number; live: number; // kg/m²
    permanent: number; // peso propio + capa + muerta adicional
    ultimate: number;
    combination: string; // la que gobierna: «1,4·D» o «1,2·D + 1,6·L»
  };
  forces: { momentService: number; momentUltimate: number; shearUltimate: number }; // kgm, kgm y kg por metro
  section: {
    n: number; // relación de módulos capa/loseta
    I: number; yBot: number; Sb: number; // sección que resiste (con capa si la hay): cm⁴, cm, cm³
    SbSlab: number; // cm³, loseta sola
  };
  capacity: { Mn: number; phiMn: number; phi: number; a: number; d: number }; // kgm y cm
  service: { value: number; limit: number; fromSheet: boolean }; // kgm; fromSheet: el límite sale de la ficha
  shear: { critical: ShearSection; worst: ShearSection }; // a h/2 de la cara del apoyo y la de mayor relación de uso
  topping?: {
    mesh: string; meshArea: number; // malla de retracción y cuantía mínima (cm²/m)
    shoringRequired: boolean; // sin puntales la loseta sola no resiste el hormigonado
    shored: boolean; // el caso se calcula apuntalado
    shoreLoad: number; // kg por metro de línea de puntales (capa y operarios)
  };
  deflections: { // cm, positivas hacia abajo
    camber: number; // contraflecha del pretensado
    instantDead: number;
    instantLive: number;
    longTerm: number; // diferida: 2·(permanentes − contraflecha)
    active: number; // la mayor en valor absoluto entre la diferida sola y la diferida más la sobrecarga
    limitActive: number; // L/480
    limitLive: number; // L/360
  };
  checks: VerificationCheck[];
  warnings: string[]; // recomendaciones (no son verificaciones de resistencia)
  cantilever?: { inputs: CantileverInputs; limit?: number; design?: CantileverDesign };
  shearData: Array<{ x: number; Vu: number; phiVn: number }>; // media luz
  chartData: Array<{ x: number; moment: number; shear: number }>; // luz completa
}
