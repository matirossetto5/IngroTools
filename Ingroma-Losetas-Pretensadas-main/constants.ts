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
// Ficha técnica SHAP 30/60/120 «Losas huecas pretensadas» (FICHA TÉCNICA LHP rev. 0.7), tabla de luces libres máximas.
// SHAP 60 (ancho 0,60 m) y SHAP 120 (ancho 1,20 m) comparten la tabla por metro de ancho; cambia qué espesores y series
// se fabrican en cada línea: SHAP 60 en 10/12 cm series 1-4, 16/20/24 cm series 1-3 y 26/30 cm series 1-2;
// SHAP 120 en 12 cm series 1-4 y 16/20/24 cm series 1-3.
const SHAP_60_120 = ["SHAP 60", "SHAP 120"];
const RAW_SHAP: Partial<CatalogEntry>[] = [
  // LH10
  { type: "LH10", thickness: 10, series: 1, lines: ["SHAP 60"], weight: 160, madm: 394, mortar: 4.4 },
  { type: "LH10", thickness: 10, series: 2, lines: ["SHAP 60"], weight: 160, madm: 590, mortar: 4.4 },
  { type: "LH10", thickness: 10, series: 3, lines: ["SHAP 60"], weight: 160, madm: 869, mortar: 4.4 },
  { type: "LH10", thickness: 10, series: 4, lines: ["SHAP 60"], weight: 160, madm: 1174, mortar: 4.4 },
  // LH12
  { type: "LH12", thickness: 12, series: 1, lines: SHAP_60_120, weight: 180, madm: 971, mortar: 6.1 },
  { type: "LH12", thickness: 12, series: 2, lines: SHAP_60_120, weight: 180, madm: 1424, mortar: 6.1 },
  { type: "LH12", thickness: 12, series: 3, lines: SHAP_60_120, weight: 180, madm: 1750, mortar: 6.1 },
  { type: "LH12", thickness: 12, series: 4, lines: SHAP_60_120, weight: 180, madm: 2176, mortar: 6.1 },
  // LH16
  { type: "LH16", thickness: 16, series: 1, lines: SHAP_60_120, weight: 215, madm: 2484, mortar: 8.8 },
  { type: "LH16", thickness: 16, series: 2, lines: SHAP_60_120, weight: 215, madm: 3136, mortar: 8.8 },
  { type: "LH16", thickness: 16, series: 3, lines: SHAP_60_120, weight: 215, madm: 4418, mortar: 8.8 },
  // LH20
  { type: "LH20", thickness: 20, series: 1, lines: SHAP_60_120, weight: 255, madm: 5049, mortar: 11.0 },
  { type: "LH20", thickness: 20, series: 2, lines: SHAP_60_120, weight: 255, madm: 5845, mortar: 11.0 },
  { type: "LH20", thickness: 20, series: 3, lines: SHAP_60_120, weight: 255, madm: 6564, mortar: 11.0 },
  // LH24
  { type: "LH24", thickness: 24, series: 1, lines: SHAP_60_120, weight: 305, madm: 7358, mortar: 12.3 },
  { type: "LH24", thickness: 24, series: 2, lines: SHAP_60_120, weight: 305, madm: 8346, mortar: 12.3 },
  { type: "LH24", thickness: 24, series: 3, lines: SHAP_60_120, weight: 305, madm: 9369, mortar: 12.3 },
  // LH26
  { type: "LH26", thickness: 26, series: 1, lines: ["SHAP 60"], weight: 350, madm: 10438, mortar: 14.5 },
  { type: "LH26", thickness: 26, series: 2, lines: ["SHAP 60"], weight: 350, madm: 12329, mortar: 14.5 },
  // LH30
  { type: "LH30", thickness: 30, series: 1, lines: ["SHAP 60"], weight: 430, madm: 14800, mortar: 18.0 },
  { type: "LH30", thickness: 30, series: 2, lines: ["SHAP 60"], weight: 430, madm: 16910, mortar: 18.0 },
  // SHAP 30 (ancho 0,60 m, espesor 9,5 cm según el texto de la ficha; la tabla lo lista como LH10 de 10 cm): series A, B
  // y C, guardadas como series 1, 2 y 3. Madm con capa de compresión de 4 a 6 cm: A 0,903, B 1,691 y C 1,757 tm/m
  // (2,098 tm/m para luz libre de 4,60 m o menor). Longitudes estándar: A 1,00-3,50, B 3,60-4,40 y C 4,60-5,50 m.
  { type: "SHAP30", thickness: 9.5, series: 1, seriesLabel: "A", lines: ["SHAP 30"], weight: 155, madm: 680, mortar: 4.4,
    madmTopping: [{ madm: 903 }], pieceLength: { min: 1.0, max: 3.5 } },
  { type: "SHAP30", thickness: 9.5, series: 2, seriesLabel: "B", lines: ["SHAP 30"], weight: 155, madm: 1175, mortar: 4.4,
    madmTopping: [{ madm: 1691 }], pieceLength: { min: 3.6, max: 4.4 } },
  { type: "SHAP30", thickness: 9.5, series: 3, seriesLabel: "C", lines: ["SHAP 30"], weight: 155, madm: 1483, mortar: 4.4,
    madmTopping: [{ maxSpan: 4.6, madm: 2098 }, { madm: 1757 }], pieceLength: { min: 4.6, max: 5.5 } },
];

export const SHAP_CATALOG: CatalogEntry[] = RAW_SHAP.map(enhanceEntry);

// El corte vertical y la flecha dependen de propiedades de sección que NO vienen de la ficha del fabricante
// (área e inercia por peso propio, bw = 22 cm, Pe y excentricidad estimadas; ver NOTAS_TECNICAS.md). En losetas finas
// (10 a 12 cm) quedan del lado inseguro: se muestran, pero no alcanzan para decidir.
export const ESTIMATED_CHECKS_TITLE = "Corte vertical y flecha: valores estimados";
export const ESTIMATED_CHECKS_NOTE =
  "Se calculan con propiedades de sección estimadas (área, inercia, ancho de almas, fuerza de pretensado y excentricidad), " +
  "no con datos de la ficha del fabricante. En losetas finas (10 a 12 cm) pueden quedar del lado inseguro: " +
  "no usar estas dos verificaciones para decidir; confirmar corte y flecha con SHAP/VIBROCOM.";

export const SHAP_LINES = ["SHAP 30", "SHAP 60", "SHAP 120"];

// Las losetas de una línea, en el orden de la ficha
export const catalogForLine = (line: string): CatalogEntry[] => SHAP_CATALOG.filter((s) => s.lines.includes(line));

// Designación de la ficha: «SHAP 60 LH-24-3» (tipo, espesor, serie); SHAP 30 se designa por la serie: «SHAP 30 B»
export const designation = (line: string, s: CatalogEntry): string =>
  s.type === "SHAP30" ? `SHAP 30 ${s.seriesLabel}` : `${line} LH-${s.thickness}-${s.series}`;

// Recomendaciones de la ficha SHAP para la capa de compresión
export const SHAP_TOPPING = { minThickness: 0.04, maxThickness: 0.06, minConcrete: 20 };

export const DEFAULT_INPUTS: InputState = {
  selection: {
    line: "SHAP 60",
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