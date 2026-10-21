// Cómputo de materiales por m² de entrepiso, a partir de las entradas y resultados de cada sistema. Cantidades netas:
// sin desperdicios ni solapes de mallas, que dependen de la obra.

import { CalculationResult, InputState } from "../types";
import { designation } from "../constants";
import { SteelDeckInputs, SteelDeckResult } from "./steelDeck";
import { CantileverDesign } from "./cantilever";
import { fmt } from "./format";
import { DECK } from "../steelDeck/alcor75";

export interface TakeoffItem {
  item: string;
  unit: string;
  qty: number;
  decimals: number;
  note?: string;
  waste?: boolean; // lleva desperdicio (no las piezas hechas a medida: losas SHAP, placa; ni los puntales)
  priceKey?: string; // precio de la lista que le corresponde (ver utils/costs.ts); sin clave no se cotiza aparte
  priceUnit?: string; // unidad del precio si no es la del cómputo (mortero: l en el cómputo, m³ el precio)
  priceFactor?: number; // cantidad del cómputo → unidad del precio
}

// Claves de precio de los ítems del cómputo
export const priceKeys = {
  shap: (line: string, desig: string) => `shap:${line}:${desig}`,
  deck: (gauge: number) => `placa:${gauge}`,
  concrete: (grade: number) => `hormigon:H${grade}`,
  mesh: "malla",
  bars: "barras",
  mortar: "mortero",
  bonding: "adherente",
  shores: "puntales",
  fixings: "fijaciones",
  stitch: "tornillos",
  connectors: "conectores",
  laborShap: "mo:shap",
  laborDeck: "mo:deck",
};


// Superficie y desperdicio que carga el usuario para pasar del cómputo por m² al total de la obra
export interface TakeoffSettings {
  area: number; // m² de entrepiso (0 = solo por m²)
  waste: number; // %, sobre los materiales que se cortan o se pierden en obra
  edgeLength: number; // m de borde de voladizo (0 = solo por metro)
  currency: string; // símbolo de la moneda de los precios
  usdRate: number; // dólar del día: unidades de `currency` por US$ (0 = sin cargar)
  showUsd: boolean; // mostrar los importes en US$ (usa usdRate)
  prices: Record<string, number>; // precios unitarios por clave (ver utils/costs.ts)
}
export const DEFAULT_TAKEOFF_SETTINGS: TakeoffSettings = { area: 0, waste: 0, edgeLength: 0, currency: "$", usdRate: 0, showUsd: false, prices: {} };

// Unidad del total de obra a partir de la unidad por m² o por metro de borde
export const totalUnit = (unit: string): string =>
  ({ "m²": "m²", "l/m²": "l", "m³/m²": "m³", "kg/m²": "kg", "u/m²": "u", "m/m²": "m", "kg/m": "kg" } as Record<string, string>)[unit] ?? unit;

// Cantidad con desperdicio y total (por superficie o por metros de borde)
export const withWaste = (it: TakeoffItem, waste: number) => it.qty * (it.waste ? 1 + waste / 100 : 1);
export const totalQty = (it: TakeoffItem, waste: number, measure: number) => withWaste(it, waste) * measure;

export interface Takeoff {
  perM2: TakeoffItem[]; // por m² de entrepiso
  perEdge: TakeoffItem[]; // por metro de borde de voladizo
  concreteInSitu: number; // m³/m², hormigón y mortero colocados en obra
  steelInSitu: number; // kg/m², acero colocado en obra (placa y mallas; sin la armadura del premoldeado)
}

// Peso de acero por metro de barra (kg/m)
export const BAR_WEIGHT: Record<number, number> = { 6: 0.222, 8: 0.395, 10: 0.617, 12: 0.888 };

// Mallas Q de la serie habitual: cuantía (cm²/m) en cada dirección; peso = 2·As·0,785 kg/m² (Q131 → 2,06, como el manual Alcor)
export const MESH_AREA: Record<string, number> = { Q131: 1.31, Q188: 1.88, Q335: 3.35, Q524: 5.24 };
export const meshWeight = (name: string): number | undefined => {
  const area = MESH_AREA[name.slice(0, 4)];
  return area === undefined ? undefined : 2 * area * 0.785;
};

// Tornillos de costura entre placas: uno cada 35 cm (manual: cada 30/40 cm) en cada unión longitudinal (una cada 0,85 m)
export const STITCH_SPACING = 0.35;

// Armadura superior del voladizo por metro de borde: barras de largo 2·Lv + 40·Ø (el largo del voladizo dentro del tramo
// más el anclaje, como dice la memoria)
const cantileverBars = (design: CantileverDesign | undefined, length: number): TakeoffItem[] => {
  if (!design?.bars) return [];
  const { d, s } = design.bars;
  const barLength = 2 * length + (40 * d) / 1000; // m (Ø en mm)
  const perMeter = 100 / s; // barras por metro de borde
  return [{
    item: `Armadura superior del voladizo Ø${d} c/${fmt(s, s % 1 ? 1 : 0)} cm (ADN 420)`,
    unit: "kg/m",
    qty: perMeter * barLength * BAR_WEIGHT[d],
    decimals: 2,
    waste: true,
    priceKey: priceKeys.bars,
    note: `${fmt(perMeter, 1)} barras de ${fmt(barLength, 2)} m por metro de borde`,
  }];
};

export const shapTakeoff = (inputs: InputState, r: CalculationResult): Takeoff | undefined => {
  const slab = r.slabProperties;
  if (!slab) return undefined;
  const width = inputs.selection.line === "SHAP 120" ? 1.2 : 0.6;
  const mortar = (slab.mortar ?? 0) / width; // l/m²: una junta por cada ancho de losa
  const t = inputs.geometry.hasTopping ? inputs.geometry.toppingThickness : 0;
  const perM2: TakeoffItem[] = [
    { item: `Losa hueca pretensada ${designation(inputs.selection.line, slab)}`, unit: "m²", qty: 1, decimals: 2,
      note: `${slab.weight} kg/m², ancho ${fmt(width, 2)} m`, priceKey: priceKeys.shap(inputs.selection.line, designation(inputs.selection.line, slab)) },
    { item: "Mortero de cemento 1:3 en juntas", unit: "l/m²", qty: mortar, decimals: 1, waste: true,
      priceKey: priceKeys.mortar, priceUnit: "m³", priceFactor: 0.001,
      note: `${fmt(slab.mortar ?? 0, 1)} l por metro de junta` },
  ];
  let steel = 0;
  if (t > 0) {
    perM2.push({ item: `Hormigón H${inputs.materials.concreteGrade} capa de compresión`, unit: "m³/m²", qty: t, decimals: 3, waste: true,
      priceKey: priceKeys.concrete(inputs.materials.concreteGrade) });
    const mw = meshWeight(r.composite.suggestedMesh);
    if (mw !== undefined) {
      perM2.push({ item: `Malla ${r.composite.suggestedMesh}`, unit: "kg/m²", qty: mw, decimals: 2, note: "sin solapes", waste: true, priceKey: priceKeys.mesh });
      steel += mw;
    }
    perM2.push({ item: "Adherente (tipo Sikalátex o lechada con Sika-Cim)", unit: "m²", qty: 1, decimals: 2, waste: true, priceKey: priceKeys.bonding });
  }
  if (r.composite.shoredRequired && inputs.geometry.hasTopping) {
    perM2.push({ item: "Línea de puntales al centro de la luz (hormigonado)", unit: "m/m²", qty: 1 / inputs.geometry.span, decimals: 3, priceKey: priceKeys.shores });
  }
  return {
    perM2,
    perEdge: inputs.cantilever ? cantileverBars(r.cantilever?.design, inputs.cantilever.length) : [],
    concreteInSitu: t + mortar / 1000,
    steelInSitu: steel,
  };
};

export const deckTakeoff = (inputs: SteelDeckInputs, r: SteelDeckResult): Takeoff | undefined => {
  if (!r.valid) return undefined;
  const L = inputs.span;
  const supportsPerM2 = 1 / L; // líneas de apoyo por m² (una viga cada L)
  const perM2: TakeoffItem[] = [
    { item: `Placa colaborante Alcor 75 cal. ${inputs.gauge} (${fmt(r.section.t, 2)} mm)`, unit: "m²", qty: 1, decimals: 2,
      note: `ancho útil ${DECK.usefulWidth} mm; más la pisada de 5 cm en cada empalme sobre viga`, priceKey: priceKeys.deck(inputs.gauge) },
    { item: "Acero de la placa", unit: "kg/m²", qty: r.section.weight, decimals: 1 },
    { item: `Hormigón H${inputs.concreteGrade}`, unit: "m³/m²", qty: r.concrete.volume, decimals: 3, note: `losa de ${r.totalThickness} mm`, waste: true,
      priceKey: priceKeys.concrete(inputs.concreteGrade) },
    { item: `Malla de retracción ${DECK.mesh.name}`, unit: "kg/m²", qty: DECK.mesh.weight, decimals: 2, note: "sin solapes", waste: true,
      priceKey: priceKeys.mesh },
    { item: "Fijaciones a los apoyos (clavo, autoperforante o soldadura, una por valle)", unit: "u/m²", qty: DECK.connector.perMeter * supportsPerM2, decimals: 2, waste: true,
      priceKey: priceKeys.fixings },
    { item: 'Tornillos de costura T1 punta mecha 8 × 9/16"', unit: "u/m²", qty: 1 / (DECK.usefulWidth / 1000) / STITCH_SPACING, decimals: 2,
      note: "uno cada 35 cm en cada unión longitudinal", waste: true, priceKey: priceKeys.stitch },
  ];
  if (inputs.connectors) {
    perM2.push({ item: `Conectores de corte Ø ${DECK.connector.diameter} (uno por valle sobre cada viga)`, unit: "u/m²", qty: DECK.connector.perMeter * supportsPerM2, decimals: 2, waste: true,
      priceKey: priceKeys.connectors });
  }
  if (r.unshored.required) {
    perM2.push({ item: `Líneas de puntales (${r.unshored.shoreLines} por tramo, hormigonado)`, unit: "m/m²", qty: r.unshored.shoreLines / L, decimals: 3, priceKey: priceKeys.shores });
  }
  return {
    perM2,
    perEdge: inputs.cantilever ? cantileverBars(r.cantilever?.design, inputs.cantilever.length) : [],
    concreteInSitu: r.concrete.volume,
    steelInSitu: r.section.weight + DECK.mesh.weight,
  };
};

