import { InputState, CatalogEntry } from "./types";

export const CONCRETE_DENSITY = 2400; // kg/m³ (hormigón armado)
export const MPA_TO_KGCM2 = 1 / 0.0980665; // 1 MPa = 10,197 kg/cm²
export const SLAB_FC = 30; // MPa, hormigón de la loseta (la ficha no lo da)
export const TENDON_COVER = 3; // cm, del borde inferior al eje de los cordones
export const MN_OVER_MADM = 1.6; // resistencia nominal de la loseta respecto del momento admisible de la ficha

// Propiedades de sección que la ficha no da, por metro de ancho (ver NOTAS_TECNICAS.md):
// - Área: del peso propio de la ficha.
// - Inercia: rectángulo macizo menos los vacíos, tomados como alvéolos de 0,75·h de alto centrados en la altura.
// - Fuerza de los cordones en rotura: la que da por equilibrio la resistencia de la loseta, T·(d − a/2) = 1,6·Madm con
//   a = T/(0,85·f'c·b). Pretensado efectivo Pe = 0,65·T, la relación habitual entre la tensión efectiva y la de rotura.
//   Con ese Pe la tracción inferior bajo el Madm de la ficha da ≈ 0,5·√f'c en casi toda la tabla (LH12-2 en adelante).
const VOID_HEIGHT = 0.75;
const EFFECTIVE_OVER_NOMINAL = 0.65;
const WEB_WIDTH = 22; // cm por metro de ancho, suma de almas

type CatalogRow = Omit<CatalogEntry, 'area' | 'inertia' | 'tendonForce' | 'prestressForce' | 'eccentricity' | 'webWidth'>;

const enhanceEntry = (e: CatalogRow): CatalogEntry => {
  const h = e.thickness, b = 100;
  const area = (e.weight / CONCRETE_DENSITY) * 10000;
  const voids = b * h - area;
  const d = h - TENDON_COVER;
  const compression = 0.85 * SLAB_FC * MPA_TO_KGCM2 * b; // kg por cm de alto del bloque comprimido
  const tendonForce = compression * (d - Math.sqrt(d * d - (2 * MN_OVER_MADM * e.madm * 100) / compression));
  return {
    ...e,
    area,
    inertia: (b * h ** 3) / 12 - (voids * (VOID_HEIGHT * h) ** 2) / 12,
    tendonForce,
    prestressForce: EFFECTIVE_OVER_NOMINAL * tendonForce,
    eccentricity: h / 2 - TENDON_COVER,
    webWidth: WEB_WIDTH,
  };
};

// Ficha técnica SHAP 30/60/120 «Losas huecas pretensadas» (FICHA TÉCNICA LHP rev. 0.7), tabla de luces libres máximas.
// SHAP 60 (ancho 0,60 m) y SHAP 120 (ancho 1,20 m) comparten la tabla por metro de ancho; cambia qué espesores y series
// se fabrican en cada línea: SHAP 60 en 10/12 cm series 1-4, 16/20/24 cm series 1-3 y 26/30 cm series 1-2;
// SHAP 120 en 12 cm series 1-4 y 16/20/24 cm series 1-3.
const SHAP_60_120 = ["SHAP 60", "SHAP 120"];
const RAW_SHAP: CatalogRow[] = [
  { type: "LH10", thickness: 10, series: 1, lines: ["SHAP 60"], weight: 160, madm: 394, mortar: 4.4 },
  { type: "LH10", thickness: 10, series: 2, lines: ["SHAP 60"], weight: 160, madm: 590, mortar: 4.4 },
  { type: "LH10", thickness: 10, series: 3, lines: ["SHAP 60"], weight: 160, madm: 869, mortar: 4.4 },
  { type: "LH10", thickness: 10, series: 4, lines: ["SHAP 60"], weight: 160, madm: 1174, mortar: 4.4 },
  { type: "LH12", thickness: 12, series: 1, lines: SHAP_60_120, weight: 180, madm: 971, mortar: 6.1 },
  { type: "LH12", thickness: 12, series: 2, lines: SHAP_60_120, weight: 180, madm: 1424, mortar: 6.1 },
  { type: "LH12", thickness: 12, series: 3, lines: SHAP_60_120, weight: 180, madm: 1750, mortar: 6.1 },
  { type: "LH12", thickness: 12, series: 4, lines: SHAP_60_120, weight: 180, madm: 2176, mortar: 6.1 },
  { type: "LH16", thickness: 16, series: 1, lines: SHAP_60_120, weight: 215, madm: 2484, mortar: 8.8 },
  { type: "LH16", thickness: 16, series: 2, lines: SHAP_60_120, weight: 215, madm: 3136, mortar: 8.8 },
  { type: "LH16", thickness: 16, series: 3, lines: SHAP_60_120, weight: 215, madm: 4418, mortar: 8.8 },
  { type: "LH20", thickness: 20, series: 1, lines: SHAP_60_120, weight: 255, madm: 5049, mortar: 11.0 },
  { type: "LH20", thickness: 20, series: 2, lines: SHAP_60_120, weight: 255, madm: 5845, mortar: 11.0 },
  { type: "LH20", thickness: 20, series: 3, lines: SHAP_60_120, weight: 255, madm: 6564, mortar: 11.0 },
  { type: "LH24", thickness: 24, series: 1, lines: SHAP_60_120, weight: 305, madm: 7358, mortar: 12.3 },
  { type: "LH24", thickness: 24, series: 2, lines: SHAP_60_120, weight: 305, madm: 8346, mortar: 12.3 },
  { type: "LH24", thickness: 24, series: 3, lines: SHAP_60_120, weight: 305, madm: 9369, mortar: 12.3 },
  { type: "LH26", thickness: 26, series: 1, lines: ["SHAP 60"], weight: 350, madm: 10438, mortar: 14.5 },
  { type: "LH26", thickness: 26, series: 2, lines: ["SHAP 60"], weight: 350, madm: 12329, mortar: 14.5 },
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

// El corte vertical, la flecha y el servicio con capa dependen de propiedades de sección que no vienen de la ficha: se
// muestran marcadas y no alcanzan para decidir.
export const ESTIMATED_CHECKS_TITLE = "Verificaciones con valores estimados";
export const ESTIMATED_CHECKS_NOTE =
  "La ficha de SHAP no da los cordones, la fuerza de pretensado, el ancho de almas ni la inercia: se estiman a partir del " +
  "peso y del momento admisible de cada serie. Las verificaciones marcadas dependen de esos valores: sirven para " +
  "predimensionar y hay que confirmarlas con SHAP antes de decidir.";

export const SHAP_LINES = ["SHAP 30", "SHAP 60", "SHAP 120"];

// Las losetas de una línea, en el orden de la ficha
export const catalogForLine = (line: string): CatalogEntry[] => SHAP_CATALOG.filter((s) => s.lines.includes(line));

// Designación de la ficha: «SHAP 60 LH-24-3» (tipo, espesor, serie); SHAP 30 se designa por la serie: «SHAP 30 B»
export const designation = (line: string, s: CatalogEntry): string =>
  s.type === "SHAP30" ? `SHAP 30 ${s.seriesLabel}` : `${line} LH-${s.thickness}-${s.series}`;

export const SHAP_GRADES = [20, 25, 30, 35]; // hormigones de la capa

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
    isRoughSurface: false, // cara superior extrudada, sin rugosidad intencional
    shored: false,
  },
  materials: {
    concreteGrade: 25, // H25
  },
  loads: {
    deadLoad: 150, // kg/m2
    liveLoad: 200, // kg/m2
  },
};
