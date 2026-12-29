// Buscador: recorre todas las losas SHAP (con y sin capa) y todas las combinaciones de steel deck Alcor 75 para una luz
// y unas cargas, y las ordena por peso propio. Usa los mismos cálculos que las pestañas de cada sistema.

import { InputState, VerificationCheck } from "../types";
import { DEFAULT_INPUTS, SHAP_LINES, catalogForLine, designation } from "../constants";
import { calculateSlab } from "./calculations";
import { calculateSteelDeck, DEFAULT_STEEL_DECK, SteelDeckInputs } from "./steelDeck";
import { fmtMax } from "./format";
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

// La verificación con mayor relación valor/límite. Las de longitud (serie estándar, voladizo) son de alcance, no de
// resistencia: si fallan se listan en `failed`, pero no gobiernan.
const governing = (checks: VerificationCheck[]) => {
  let best = { ratio: 0, label: "—" };
  for (const c of checks) {
    if (!(c.limit > 0) || c.unit === "m") continue;
    const r = Math.abs(c.value) / c.limit;
    if (r > best.ratio) best = { ratio: r, label: c.label };
  }
  return best;
};
const passes = (checks: VerificationCheck[]) => checks.every((c) => c.passed);

export const axisSpan = (s: SearchInputs) => s.clearSpan + s.supportWidth;

export const shapCandidates = (s: SearchInputs): Candidate[] => {
  const out: Candidate[] = [];
  const thickness = s.toppingThickness * 100; // cm
  for (const line of SHAP_LINES) {
    for (const slab of catalogForLine(line)) {
      for (const hasTopping of [false, true]) {
        const inputsFor = (shored: boolean): InputState => ({
          selection: { line, type: slab.type, series: slab.series },
          geometry: { ...DEFAULT_INPUTS.geometry, span: s.clearSpan, hasTopping, toppingThickness: s.toppingThickness, shored },
          materials: { concreteGrade: s.toppingGrade },
          loads: { deadLoad: s.deadLoad, liveLoad: s.liveLoad },
        });
        let inputs = inputsFor(false);
        let r = calculateSlab(inputs);
        if (!r) continue;
        // Con capa, si sola no alcanza se prueba con una línea de puntales al centro mientras se hormigona
        if (hasTopping && !passes(r.checks)) {
          const shored = inputsFor(true);
          const rs = calculateSlab(shored);
          if (rs && passes(rs.checks)) { inputs = shored; r = rs; }
        }
        const g = governing(r.checks);
        const takeoff = shapTakeoff(inputs, r);
        out.push({
          system: "losetas",
          name: `${designation(line, slab)}${hasTopping ? ` + capa ${fmtMax(thickness)} cm` : ""}`,
          thickness: slab.thickness + (hasTopping ? thickness : 0),
          weight: r.loads.self + r.loads.topping,
          ratio: g.ratio,
          governing: g.label,
          passed: passes(r.checks),
          shoring: r.topping?.shored ? "1 línea" : "No",
          reaction: (r.loads.permanent + r.loads.live) * axisSpan(s),
          concreteInSitu: takeoff.concreteInSitu,
          steelInSitu: takeoff.steelInSitu,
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
        const r = calculateSteelDeck(inputs);
        const g = governing(r.checks);
        const takeoff = deckTakeoff(inputs, r);
        out.push({
          system: "steeldeck",
          name: `Alcor 75 cal. ${gauge} — ${75 + topping} mm${connectors ? " con conectores" : ""}`,
          thickness: r.totalThickness / 10,
          weight: r.systemWeight,
          ratio: g.ratio,
          governing: g.label,
          passed: r.valid && passes(r.checks),
          shoring: r.unshored.required ? `${r.unshored.shoreLines} línea${r.unshored.shoreLines > 1 ? "s" : ""}` : "No",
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

// Las que verifican primero, más livianas primero; a igual peso, la más fina y, a igual espesor, en el orden del catálogo
// (la serie más chica que alcanza, con menos acero). Después las que no verifican, de menor a mayor uso.
export const rankCandidates = (list: Candidate[]): Candidate[] =>
  [...list].sort((a, b) =>
    a.passed !== b.passed ? (a.passed ? -1 : 1)
      : a.passed ? a.weight - b.weight || a.thickness - b.thickness
      : a.ratio - b.ratio);

export const searchAll = (s: SearchInputs) => ({
  shap: rankCandidates(shapCandidates(s)),
  deck: rankCandidates(deckCandidates(s)),
});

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
