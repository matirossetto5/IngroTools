import { InputState, CatalogEntry } from "./types";

export const CONCRETE_DENSITY = 2400; // kg/m3 (Hormigón armado)
export const GRAVITY = 9.807;

// Helper to estimate properties based on type/series
// NOTE: In a real app, these should come from the manufacturer's datasheet.
// Estimates updated for Shear:
// - bw (web width): Approx 20-25% of total width for hollow core. 
//   Example: 1m wide slab -> bw ~ 20-22cm.
const enhanceEntry = (e: Partial<CatalogEntry>): CatalogEntry => {
    const h = e.thickness!;
    const series = e.series!;
    
    const b = 100; // 100cm width strip

    // Área real: sale del peso propio de la ficha del fabricante (kg/m² de losa, hormigón de 2400 kg/m³).
    // Factor de vacíos equivalente = área / (b·h): da 0,51 a 0,71 según el tipo (antes se suponía 0,65 fijo).
    // La inercia se escala con el mismo factor (aproximación: la forma real de los alvéolos no está en las fichas).
    const area = (e.weight! / CONCRETE_DENSITY) * 10000; // cm2 por 100 cm de ancho
    const voidFactor = area / (b * h);
    
    const inertia = (b * Math.pow(h, 3) / 12) * voidFactor;
    
    // Web Width Estimation (bw)
    // Assuming typical geometry: 5-6 webs of ~3-4cm each per meter
    const webWidth = 22; // 22 cm per meter width (Estimated)

    // Eccentricity (approximate)
    const eccentricity = (h / 2) - 3.0; 

    // Prestress Force (Pe) in kg
    // Previous estimation was ~150kN. Now in kg ~ 15000 kg.
    // 15000 kg + series step
    const prestressForce = 15000 + (series * 6000) + (h * 500);

    return {
        ...e,
        area,
        inertia,
        eccentricity,
        prestressForce,
        webWidth
    } as CatalogEntry;
};

// --- SHAP DATA ---
const RAW_SHAP: Partial<CatalogEntry>[] = [
  // LH10
  { type: "LH10", thickness: 10, series: 1, weight: 160, madm: 394 },
  { type: "LH10", thickness: 10, series: 2, weight: 160, madm: 590 },
  { type: "LH10", thickness: 10, series: 3, weight: 160, madm: 869 },
  { type: "LH10", thickness: 10, series: 4, weight: 160, madm: 1174 },
  // LH12
  { type: "LH12", thickness: 12, series: 1, weight: 180, madm: 971 },
  { type: "LH12", thickness: 12, series: 2, weight: 180, madm: 1424 },
  { type: "LH12", thickness: 12, series: 3, weight: 180, madm: 1750 },
  { type: "LH12", thickness: 12, series: 4, weight: 180, madm: 2176 },
  // LH16
  { type: "LH16", thickness: 16, series: 1, weight: 215, madm: 2484 },
  { type: "LH16", thickness: 16, series: 2, weight: 215, madm: 3136 },
  { type: "LH16", thickness: 16, series: 3, weight: 215, madm: 4418 },
  // LH20
  { type: "LH20", thickness: 20, series: 1, weight: 255, madm: 5049 },
  { type: "LH20", thickness: 20, series: 2, weight: 255, madm: 5845 },
  { type: "LH20", thickness: 20, series: 3, weight: 255, madm: 6564 },
  // LH24
  { type: "LH24", thickness: 24, series: 1, weight: 305, madm: 7358 },
  { type: "LH24", thickness: 24, series: 2, weight: 305, madm: 8346 },
  { type: "LH24", thickness: 24, series: 3, weight: 305, madm: 9369 },
  // LH26
  { type: "LH26", thickness: 26, series: 1, weight: 350, madm: 10438 },
  { type: "LH26", thickness: 26, series: 2, weight: 350, madm: 12329 },
  // LH30
  { type: "LH30", thickness: 30, series: 1, weight: 430, madm: 14800 },
  { type: "LH30", thickness: 30, series: 2, weight: 430, madm: 16910 },
  // SHAP 30 (ancho 0,60 m, espesor 9,5 cm): series A, B y C de la ficha técnica; se guardan como series 1, 2 y 3
  { type: "SHAP30", thickness: 9.5, series: 1, seriesLabel: "A", weight: 155, madm: 680 },
  { type: "SHAP30", thickness: 9.5, series: 2, seriesLabel: "B", weight: 155, madm: 1175 },
  { type: "SHAP30", thickness: 9.5, series: 3, seriesLabel: "C", weight: 155, madm: 1483 },
];

export const SHAP_CATALOG: CatalogEntry[] = RAW_SHAP.map(enhanceEntry);

// --- VIBROCOM DATA ---
const RAW_VIBROCOM: Partial<CatalogEntry>[] = [
  // LP 10
  { type: "LP 10", thickness: 10, series: 1, weight: 170, madm: 430 },
  { type: "LP 10", thickness: 10, series: 2, weight: 170, madm: 589 },
  { type: "LP 10", thickness: 10, series: 3, weight: 170, madm: 827 },
  { type: "LP 10", thickness: 10, series: 4, weight: 170, madm: 1079 },
  // LP 12
  { type: "LP 12", thickness: 12, series: 1, weight: 200, madm: 982 },
  { type: "LP 12", thickness: 12, series: 2, weight: 200, madm: 1390 },
  { type: "LP 12", thickness: 12, series: 3, weight: 200, madm: 1663 },
  { type: "LP 12", thickness: 12, series: 4, weight: 200, madm: 2091 },
  // LP 16
  { type: "LP 16", thickness: 16, series: 1, weight: 250, madm: 2540 },
  { type: "LP 16", thickness: 16, series: 2, weight: 250, madm: 2868 },
  { type: "LP 16", thickness: 16, series: 3, weight: 250, madm: 4276 },
  { type: "LP 16", thickness: 16, series: 4, weight: 250, madm: 4683 },
  // LP 20
  { type: "LP 20", thickness: 20, series: 1, weight: 310, madm: 4077 },
  { type: "LP 20", thickness: 20, series: 2, weight: 310, madm: 4567 },
  { type: "LP 20", thickness: 20, series: 3, weight: 310, madm: 5585 },
  { type: "LP 20", thickness: 20, series: 4, weight: 310, madm: 6269 },
  // LP 24
  { type: "LP 24", thickness: 24, series: 1, weight: 330, madm: 5062 },
  { type: "LP 24", thickness: 24, series: 2, weight: 330, madm: 6034 },
  { type: "LP 24", thickness: 24, series: 3, weight: 330, madm: 7849 },
  { type: "LP 24", thickness: 24, series: 4, weight: 330, madm: 8908 },
  // LP 26
  { type: "LP 26", thickness: 26, series: 1, weight: 350, madm: 11771 },
  { type: "LP 26", thickness: 26, series: 2, weight: 350, madm: 12240 },
  // LP 30
  { type: "LP 30", thickness: 30, series: 1, weight: 370, madm: 15390 },
  { type: "LP 30", thickness: 30, series: 2, weight: 370, madm: 16736 },
];

export const VIBROCOM_CATALOG: CatalogEntry[] = RAW_VIBROCOM.map(enhanceEntry);

export const CATALOGS: Record<string, CatalogEntry[]> = {
    'SHAP': SHAP_CATALOG,
    'VIBROCOM': VIBROCOM_CATALOG
};

export const DEFAULT_INPUTS: InputState = {
  selection: {
    brand: "SHAP",
    type: "LH12",
    series: 2
  },
  geometry: {
    span: 4.5,
    hasTopping: true,
    toppingThickness: 0.05, // 5cm
    isRoughSurface: false, // Default to smooth for standard hollow core
  },
  materials: {
    concreteGrade: 25, // H25
  },
  loads: {
    deadLoad: 150, // kg/m2
    liveLoad: 200, // kg/m2
  },
};