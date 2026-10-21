// Casos guardados: un archivo JSON con los datos del proyecto y las entradas de las tres pestañas.
// Al abrir se completan con los valores por defecto los campos que falten (archivos de versiones anteriores).

import { InputState } from "../types";
import { DEFAULT_INPUTS } from "../constants";
import { DEFAULT_STEEL_DECK, OCCUPANCY_LIMITS, SteelDeckInputs } from "./steelDeck";
import { GAUGES, TOPPINGS } from "../steelDeck/alcor75";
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
}

export const EMPTY_PROJECT: ProjectInfo = { obra: "", comitente: "", ubicacion: "", profesional: "", matricula: "" };

export interface CaseState {
  system: System;
  project: ProjectInfo;
  losetas: InputState;
  steelDeck: SteelDeckInputs;
  search: SearchInputs;
  takeoff: TakeoffSettings; // superficie, desperdicio, borde de voladizo y precios del cómputo
}

export const CASE_APP = "INGROMA Entrepisos";
export const CASE_VERSION = 1;

export const serializeCase = (state: CaseState): string =>
  JSON.stringify({ app: CASE_APP, version: CASE_VERSION, savedAt: new Date().toISOString(), ...state }, null, 2);

export const caseFileName = (project: ProjectInfo): string => {
  const base = project.obra.trim().replace(/[^\p{L}\p{N}]+/gu, "_").replace(/^_+|_+$/g, "").slice(0, 60);
  return `${base || "entrepiso"}.entrepiso.json`;
};

const isObj = (x: unknown): x is Record<string, unknown> => typeof x === "object" && x !== null && !Array.isArray(x);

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

const CANTILEVER_SHAPE = { length: 1, edgeLoad: 0 };
const VIBRATION_SHAPE = { occupancy: "oficina", damping: 0.03, liveLoad: 50, beamSpan: 6, beamInertia: 0, floorWidth: 12 };

export const parseCase = (text: string): { ok: true; state: CaseState } | { ok: false; error: string } => {
  let raw: unknown;
  try {
    raw = JSON.parse(text);
  } catch {
    return { ok: false, error: "El archivo no es un JSON válido." };
  }
  if (!isObj(raw) || raw.app !== CASE_APP) return { ok: false, error: "El archivo no es un caso de INGROMA Entrepisos." };
  if (typeof raw.version !== "number" || raw.version > CASE_VERSION) {
    return { ok: false, error: "El caso es de una versión más nueva de la herramienta." };
  }
  const system: System = raw.system === "steeldeck" || raw.system === "buscar" ? raw.system : "losetas";
  const steelDeck = mergeLike(DEFAULT_STEEL_DECK, raw.steelDeck, { cantilever: CANTILEVER_SHAPE, vibration: VIBRATION_SHAPE });
  // Valores que tienen que ser de una lista (si no, el cálculo no tiene tabla para ellos)
  if (!GAUGES.includes(steelDeck.gauge)) steelDeck.gauge = DEFAULT_STEEL_DECK.gauge;
  if (!TOPPINGS.includes(steelDeck.topping)) steelDeck.topping = DEFAULT_STEEL_DECK.topping;
  if (![1, 2, 3].includes(steelDeck.spans)) steelDeck.spans = DEFAULT_STEEL_DECK.spans;
  if (steelDeck.vibration && !(steelDeck.vibration.occupancy in OCCUPANCY_LIMITS)) steelDeck.vibration.occupancy = "oficina";
  const search = mergeLike(DEFAULT_SEARCH, raw.search);
  if (![1, 2, 3].includes(search.deckSpans)) search.deckSpans = DEFAULT_SEARCH.deckSpans;
  // Los precios son un diccionario de claves libres: mergeLike solo copia las claves del valor por defecto
  const takeoff = mergeLike(DEFAULT_TAKEOFF_SETTINGS, raw.takeoff);
  takeoff.prices = cleanPrices(isObj(raw.takeoff) ? raw.takeoff.prices : undefined);
  return {
    ok: true,
    state: {
      system,
      project: mergeLike(EMPTY_PROJECT, raw.project),
      losetas: mergeLike(DEFAULT_INPUTS, raw.losetas, { cantilever: CANTILEVER_SHAPE }),
      steelDeck,
      search,
      takeoff,
    },
  };
};
