// Caso guardado: los datos del proyecto y las entradas de las tres pestañas (el archivo lo escribe y lo lee shared/web).
// Al abrir se completan con los valores por defecto los campos que falten (archivos de versiones anteriores).

import { InputState } from "../types";
import { DEFAULT_INPUTS, SHAP_GRADES, catalogForLine } from "../constants";
import { CantileverInputs } from "./cantilever";
import { DAMPING, DEFAULT_STEEL_DECK, DEFAULT_VIBRATION, OCCUPANCY_LIMITS, SteelDeckInputs } from "./steelDeck";
import { DECK_GRADES, GAUGES, TOPPINGS } from "../steelDeck/alcor75";
import { RANGO, Rango, enRango } from "./limites";
import { DEFAULT_SEARCH, SearchInputs } from "./optimizer";
import { DEFAULT_TAKEOFF_SETTINGS, TakeoffSettings } from "./takeoff";
import { cleanPrices } from "./costs";

export type System = "losetas" | "steeldeck" | "buscar";

export interface ProjectInfo {
  obra: string;
  comitente: string;
  ubicacion: string;
  profesional: string;
  matricula: string;
  revision: string;
}

export const EMPTY_PROJECT: ProjectInfo = { obra: "", comitente: "", ubicacion: "", profesional: "", matricula: "", revision: "" };

export interface CaseState {
  system: System;
  project: ProjectInfo;
  losetas: InputState;
  steelDeck: SteelDeckInputs;
  search: SearchInputs;
  takeoff: TakeoffSettings; // superficie, desperdicio, borde de voladizo y precios del cómputo
}

export const CASE_APP = "INGROMA Entrepisos";
const isObj = (x: unknown): x is Record<string, unknown> => typeof x === "object" && x !== null && !Array.isArray(x);

export const EMPTY_CASE: CaseState = {
  system: "losetas", project: EMPTY_PROJECT, losetas: DEFAULT_INPUTS, steelDeck: DEFAULT_STEEL_DECK, search: DEFAULT_SEARCH,
  takeoff: DEFAULT_TAKEOFF_SETTINGS,
};

// Copia los campos de `src` que tienen el mismo tipo que en `def` (recursivo); los demás quedan con el valor por defecto.
// Los opcionales (voladizo, vibraciones) se aceptan si vienen con la forma de `optional`.
const mergeLike = <T>(def: T, src: unknown, optional: Record<string, unknown> = {}): T => {
  if (!isObj(def) || !isObj(src)) return def;
  const out: Record<string, unknown> = { ...(def as Record<string, unknown>) };
  for (const [k, dv] of Object.entries(def as Record<string, unknown>)) {
    const sv = src[k];
    if (isObj(dv)) out[k] = mergeLike(dv, sv);
    else if (typeof dv === "number" ? typeof sv === "number" && Number.isFinite(sv) : typeof sv === typeof dv) out[k] = sv;
  }
  for (const [k, shape] of Object.entries(optional)) {
    if (isObj(src[k])) out[k] = mergeLike(shape, src[k]);
  }
  return out as T;
};

const CANTILEVER: CantileverInputs = { length: 1, edgeLoad: 0 };

// Cada campo numérico con el rango de su formulario: fuera de rango vuelve al valor por defecto.
const acotar = <T extends object>(o: T, def: T, rangos: Partial<Record<keyof T, Rango>>): T => {
  const out = { ...o };
  for (const k of Object.keys(rangos) as (keyof T)[]) {
    if (!enRango(out[k] as number, rangos[k]!)) out[k] = def[k];
  }
  return out;
};
const deLista = <T>(v: T, lista: readonly T[], def: T): T => (lista.includes(v) ? v : def);
const voladizo = (c: CantileverInputs | undefined) => c && acotar(c, CANTILEVER, { length: RANGO.voladizo, edgeLoad: RANGO.carga });
const CAPA_M: Rango = [RANGO.capa[0] / 100, RANGO.capa[1] / 100];

const normalizeSlab = (raw: unknown): InputState => {
  const s = mergeLike(DEFAULT_INPUTS, raw, { cantilever: CANTILEVER });
  const { selection: sel, geometry: g } = DEFAULT_INPUTS;
  const made = catalogForLine(s.selection.line).some((e) => e.type === s.selection.type && e.series === s.selection.series);
  return {
    selection: made ? s.selection : sel,
    geometry: acotar(s.geometry, g, { span: RANGO.luz, toppingThickness: CAPA_M }),
    materials: { concreteGrade: deLista(s.materials.concreteGrade, SHAP_GRADES, DEFAULT_INPUTS.materials.concreteGrade) },
    loads: acotar(s.loads, DEFAULT_INPUTS.loads, { deadLoad: RANGO.carga, liveLoad: RANGO.carga }),
    ...(s.cantilever && { cantilever: voladizo(s.cantilever) }),
  };
};

const normalizeDeck = (raw: unknown): SteelDeckInputs => {
  const def = DEFAULT_STEEL_DECK;
  const s = mergeLike(def, raw, { cantilever: CANTILEVER, vibration: DEFAULT_VIBRATION });
  const v = s.vibration;
  return {
    ...acotar(s, def, { span: RANGO.separacion, deadLoad: RANGO.carga, liveLoad: RANGO.carga }),
    gauge: deLista(s.gauge, GAUGES, def.gauge),
    topping: deLista(s.topping, TOPPINGS, def.topping),
    spans: deLista(s.spans, [1, 2, 3], def.spans),
    concreteGrade: deLista(s.concreteGrade, DECK_GRADES, def.concreteGrade),
    ...(s.cantilever && { cantilever: voladizo(s.cantilever) }),
    ...(v && {
      vibration: {
        ...acotar(v, DEFAULT_VIBRATION, { liveLoad: RANGO.sobrecargaPresente, beamSpan: RANGO.luzViga, beamInertia: RANGO.inercia, floorWidth: RANGO.anchoPiso }),
        occupancy: v.occupancy in OCCUPANCY_LIMITS ? v.occupancy : DEFAULT_VIBRATION.occupancy,
        damping: deLista(v.damping, DAMPING.map(([x]) => x), DEFAULT_VIBRATION.damping),
      },
    }),
  };
};

const normalizeSearch = (raw: unknown): SearchInputs => {
  const s = mergeLike(DEFAULT_SEARCH, raw);
  return {
    ...acotar(s, DEFAULT_SEARCH, { clearSpan: RANGO.luz, supportWidth: RANGO.apoyo, deadLoad: RANGO.carga, liveLoad: RANGO.carga, toppingThickness: CAPA_M }),
    toppingGrade: deLista(s.toppingGrade, SHAP_GRADES, DEFAULT_SEARCH.toppingGrade),
    deckSpans: deLista(s.deckSpans, [1, 2, 3], DEFAULT_SEARCH.deckSpans),
  };
};

// Datos de un caso leído (archivo o copia guardada en el dispositivo), completos y con valores que el cálculo admite.
export const normalizeCase = (raw: unknown): CaseState => {
  if (!isObj(raw)) return EMPTY_CASE;
  return {
    system: raw.system === "steeldeck" || raw.system === "buscar" ? raw.system : "losetas",
    project: mergeLike(EMPTY_PROJECT, raw.project),
    losetas: normalizeSlab(raw.losetas),
    steelDeck: normalizeDeck(raw.steelDeck),
    search: normalizeSearch(raw.search),
    takeoff: {
      ...acotar(mergeLike(DEFAULT_TAKEOFF_SETTINGS, raw.takeoff), DEFAULT_TAKEOFF_SETTINGS,
        { area: RANGO.superficie, waste: RANGO.desperdicio, edgeLength: RANGO.borde, usdRate: [0, 1e9] }),
      // Los precios son un diccionario de claves libres: mergeLike solo copia las claves del valor por defecto
      prices: cleanPrices(isObj(raw.takeoff) ? raw.takeoff.prices : undefined),
    },
  };
};
