// Buscador: recorre todas las losas SHAP (con y sin capa) y todas las combinaciones de steel deck Alcor 75 para una luz
// y unas cargas, y las ordena por peso propio. Usa los mismos cálculos que las pestañas de cada sistema.

import { CalculationResult, InputState, VerificationCheck } from "../types";
import { CONCRETE_DENSITY, DEFAULT_INPUTS, SHAP_LINES, catalogForLine, designation } from "../constants";
import { calculateSlab } from "./calculations";
import { calculateSteelDeck, DEFAULT_STEEL_DECK, SteelDeckInputs, SteelDeckResult } from "./steelDeck";
import { Takeoff, deckTakeoff, shapTakeoff } from "./takeoff";
import { GAUGES, LOAD_NO_CONNECTORS, LOAD_WITH_CONNECTORS, SpanCount, TOPPINGS } from "../steelDeck/alcor75";

export interface SearchInputs {
  clearSpan: number; // m, luz libre entre caras de apoyo
  supportWidth: number; // m, ancho de la viga de apoyo: steel deck se verifica entre ejes = luz libre + ancho
  deadLoad: number; // kg/m², muerta adicional
  liveLoad: number; // kg/m²
  toppingThickness: number; // m, capa de compresión de las opciones SHAP «con capa»
  toppingGrade: number; // MPa, hormigón de la capa
  deckSpans: SpanCount; // tramos continuos de la placa al hormigonar
}

export const DEFAULT_SEARCH: SearchInputs = {
  clearSpan: 4.5, supportWidth: 0.2, deadLoad: 150, liveLoad: 300, toppingThickness: 0.05, toppingGrade: 25, deckSpans: 3,
};

export interface Candidate {
  system: "losetas" | "steeldeck";
  name: string;
  thickness: number; // cm, espesor total
  weight: number; // kg/m², peso propio del entrepiso (con capa u hormigón)
  ratio: number; // relación de uso de la verificación que gobierna
  governing: string; // nombre de esa verificación
  passed: boolean;
  shoring: string; // apuntalamiento al hormigonar
  reaction: number; // kg/m, viga interior en servicio, tramos simples entre ejes
  concreteInSitu: number; // m³/m², hormigón y mortero en obra
  steelInSitu: number; // kg/m², acero colocado en obra
  failed: string[]; // verificaciones que no pasan
  takeoff?: Takeoff; // cómputo por m², para el costo con la lista de precios
  slabInputs?: InputState;
  deckInputs?: SteelDeckInputs;
}

// La verificación con mayor relación valor/límite, sin las que no aplican (N/A) ni las de límite nulo
const governing = (checks: VerificationCheck[]) => {
  let best = { ratio: 0, label: "—" };
  for (const c of checks) {
    if (!(c.limit > 0) || c.info?.startsWith("N/A")) continue;
    const r = Math.abs(c.value) / c.limit;
    if (r > best.ratio) best = { ratio: r, label: c.label };
  }
  return best;
};

export const axisSpan = (s: SearchInputs) => s.clearSpan + s.supportWidth;

export const shapCandidates = (s: SearchInputs): Candidate[] => {
  const out: Candidate[] = [];
  for (const line of SHAP_LINES) {
    for (const slab of catalogForLine(line)) {
      for (const hasTopping of [false, true]) {
        const inputs: InputState = {
          selection: { line, type: slab.type, series: slab.series },
          geometry: { ...DEFAULT_INPUTS.geometry, span: s.clearSpan, hasTopping, toppingThickness: s.toppingThickness },
          materials: { concreteGrade: s.toppingGrade },
          loads: { deadLoad: s.deadLoad, liveLoad: s.liveLoad },
        };
        const r: CalculationResult = calculateSlab(inputs);
        const g = governing(r.checks);
        const takeoff = shapTakeoff(inputs, r);
        const weight = slab.weight + (hasTopping ? s.toppingThickness * CONCRETE_DENSITY : 0);
        out.push({
          system: "losetas",
          name: `${designation(line, slab)}${hasTopping ? ` + capa ${(s.toppingThickness * 100).toString().replace(".", ",")} cm` : ""}`,
          thickness: slab.thickness + (hasTopping ? s.toppingThickness * 100 : 0),
          weight,
          ratio: g.ratio,
          governing: g.label,
          passed: r.checks.every((c) => c.passed),
          shoring: "No",
          reaction: (weight + s.deadLoad + s.liveLoad) * axisSpan(s),
          concreteInSitu: takeoff?.concreteInSitu ?? 0,
          steelInSitu: takeoff?.steelInSitu ?? 0,
          takeoff,
          failed: r.checks.filter((c) => !c.passed).map((c) => c.label),
          slabInputs: inputs,
        });
      }
    }
  }
  return out;
};

export const deckCandidates = (s: SearchInputs): Candidate[] => {
  const out: Candidate[] = [];
  for (const gauge of GAUGES) {
    for (const topping of TOPPINGS) {
      for (const connectors of [false, true]) {
        if (!(connectors ? LOAD_WITH_CONNECTORS : LOAD_NO_CONNECTORS)[gauge][topping]) continue;
        const inputs: SteelDeckInputs = {
          ...DEFAULT_STEEL_DECK, gauge, topping, connectors, span: axisSpan(s), spans: s.deckSpans,
          deadLoad: s.deadLoad, liveLoad: s.liveLoad,
        };
        const r: SteelDeckResult = calculateSteelDeck(inputs);
        const g = governing(r.checks);
        const takeoff = deckTakeoff(inputs, r);
        out.push({
          system: "steeldeck",
          name: `Alcor 75 cal. ${gauge} — ${75 + topping} mm${connectors ? " con conectores" : ""}`,
          thickness: r.totalThickness / 10,
          weight: r.systemWeight,
          ratio: g.ratio,
          governing: g.label,
          passed: r.valid && r.checks.every((c) => c.passed),
          shoring: r.unshored.required ? `${r.unshored.shoreLines} línea(s)` : "No",
          reaction: r.reactions.interior,
          concreteInSitu: takeoff?.concreteInSitu ?? 0,
          steelInSitu: takeoff?.steelInSitu ?? 0,
          takeoff,
          failed: r.checks.filter((c) => !c.passed).map((c) => c.label),
          deckInputs: inputs,
        });
      }
    }
  }
  return out;
};

// Las que verifican primero, más livianas primero; a igual peso, la más fina y, a igual espesor, la de mayor relación de
// uso (la serie o el calibre más chico que alcanza, con menos acero). Después las que no verifican, de menor a mayor uso.
export const rankCandidates = (list: Candidate[]): Candidate[] =>
  [...list].sort((a, b) =>
    a.passed !== b.passed ? (a.passed ? -1 : 1)
      : a.passed ? a.weight - b.weight || a.thickness - b.thickness || b.ratio - a.ratio
      : a.ratio - b.ratio);

export const searchAll = (s: SearchInputs) => {
  const shap = rankCandidates(shapCandidates(s));
  const deck = rankCandidates(deckCandidates(s));
  return { shap, deck, bestShap: shap.find((c) => c.passed), bestDeck: deck.find((c) => c.passed) };
};

// Orden por costo por m² (con la lista de precios): primero las que verifican y tienen todos los precios, de la más
// barata a la más cara (a igual costo, la más liviana); después las que verifican con precios incompletos, en el orden por
// peso; al final las que no verifican.
export const rankByCost = (list: Candidate[], cost: (c: Candidate) => { value: number; complete: boolean } | undefined): Candidate[] => {
  const byWeight = rankCandidates(list);
  const pos = new Map(byWeight.map((c, i) => [c, i]));
  const key = (c: Candidate) => {
    const k = cost(c);
    return { group: !c.passed ? 2 : k?.complete ? 0 : 1, value: k?.value ?? Infinity };
  };
  return [...byWeight].sort((a, b) => {
    const ka = key(a), kb = key(b);
    return ka.group - kb.group || (ka.group === 0 ? ka.value - kb.value : 0) || pos.get(a)! - pos.get(b)!;
  });
};
