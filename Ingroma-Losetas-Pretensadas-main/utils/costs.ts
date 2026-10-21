// Análisis económico: precios unitarios de los materiales del cómputo y costo por m² y de la obra.
// Los precios los carga el usuario (no hay precios de referencia en la herramienta); se guardan con el caso y en el
// navegador. Cada ítem del cómputo apunta a un precio por su clave: las losas SHAP y la placa tienen un precio por pieza
// del catálogo y los materiales comunes (hormigón por clase, mallas, mortero...) uno solo para los dos sistemas.

import { SHAP_LINES, catalogForLine, designation } from "../constants";
import { GAUGES } from "../steelDeck/alcor75";
import { Takeoff, TakeoffItem, priceKeys, withWaste } from "./takeoff";

export { priceKeys };

export type Prices = Record<string, number>; // clave → precio por unidad de precio (sin precio = no está o vale 0)

export interface PriceEntry {
  key: string;
  label: string;
  unit: string; // unidad del precio
}

// Lista completa para el editor de precios, por grupos
export const PRICE_GROUPS: { title: string; entries: PriceEntry[] }[] = [
  {
    title: "Losas huecas SHAP (puestas en obra)",
    entries: SHAP_LINES.flatMap((line) =>
      catalogForLine(line).map((s) => ({ key: priceKeys.shap(line, designation(line, s)), label: designation(line, s), unit: "m²" }))),
  },
  {
    title: "Placa colaborante Alcor 75",
    entries: GAUGES.map((g) => ({ key: priceKeys.deck(g), label: `Alcor 75 calibre ${g}`, unit: "m²" })),
  },
  {
    title: "Hormigón elaborado",
    entries: [20, 21, 25, 30, 35].map((g) => ({ key: priceKeys.concrete(g), label: `Hormigón H${g}`, unit: "m³" })),
  },
  {
    title: "Acero y mortero",
    entries: [
      { key: priceKeys.mesh, label: "Malla soldada (Q131, Q188...)", unit: "kg" },
      { key: priceKeys.bars, label: "Barras ADN 420 (voladizos)", unit: "kg" },
      { key: priceKeys.mortar, label: "Mortero de cemento 1:3 (juntas)", unit: "m³" },
      { key: priceKeys.bonding, label: "Adherente (Sikalátex o lechada)", unit: "m²" },
    ],
  },
  {
    title: "Fijaciones y apuntalamiento",
    entries: [
      { key: priceKeys.fixings, label: "Fijación de placa a la viga", unit: "u" },
      { key: priceKeys.stitch, label: "Tornillo de costura", unit: "u" },
      { key: priceKeys.connectors, label: 'Conector de corte Ø 3/4"', unit: "u" },
      { key: priceKeys.shores, label: "Línea de puntales (alquiler y colocación)", unit: "m" },
    ],
  },
  {
    title: "Mano de obra y montaje",
    entries: [
      { key: priceKeys.laborShap, label: "Losas SHAP: montaje, juntas y capa", unit: "m²" },
      { key: priceKeys.laborDeck, label: "Steel deck: montaje, fijación y hormigonado", unit: "m²" },
    ],
  },
];

const ENTRY_BY_KEY: Record<string, PriceEntry> = Object.fromEntries(PRICE_GROUPS.flatMap((g) => g.entries).map((e) => [e.key, e]));
export const priceEntry = (key: string): PriceEntry | undefined => ENTRY_BY_KEY[key];

export const hasPrice = (prices: Prices, key?: string): boolean => key !== undefined && (prices[key] ?? 0) > 0;

// Solo los precios válidos (número finito > 0) de un objeto cualquiera: para abrir casos y leer el navegador
export const cleanPrices = (raw: unknown): Prices => {
  const out: Prices = {};
  if (typeof raw !== "object" || raw === null || Array.isArray(raw)) return out;
  for (const [k, v] of Object.entries(raw)) {
    if (typeof v === "number" && Number.isFinite(v) && v > 0) out[k] = v;
  }
  return out;
};

export interface CostLine {
  item: string;
  key?: string; // sin clave: el ítem no lleva precio propio (p. ej. el peso de acero de la placa, que va en el m²)
  unit: string; // unidad del precio
  qty: number; // cantidad con desperdicio, en la unidad del precio, por m² (o por metro de borde)
  price?: number; // precio unitario cargado
  cost: number; // qty · price (0 sin precio)
}

export interface CostSummary {
  perM2: CostLine[];
  perEdge: CostLine[];
  costPerM2: number; // suma de la superficie, con mano de obra
  costPerEdge: number; // por metro de borde de voladizo
  missing: string[]; // ítems con clave de precio pero sin precio cargado
  complete: boolean; // todos los ítems con clave tienen precio
}

const line = (it: TakeoffItem, waste: number, prices: Prices): CostLine => {
  const qty = withWaste(it, waste) * (it.priceFactor ?? 1);
  const price = it.priceKey !== undefined && hasPrice(prices, it.priceKey) ? prices[it.priceKey] : undefined;
  return { item: it.item, key: it.priceKey, unit: it.priceUnit ?? unitOf(it.unit), qty, price, cost: price === undefined ? 0 : qty * price };
};

// Unidad del precio a partir de la del cómputo: «m³/m²» → «m³», «kg/m» → «kg»
const unitOf = (unit: string) => unit.split("/")[0];

// Costo de un cómputo con una lista de precios. La mano de obra es una línea más, por m², según el sistema.
export const costTakeoff = (t: Takeoff, waste: number, prices: Prices, laborKey: string): CostSummary => {
  const labor: TakeoffItem = { item: priceEntry(laborKey)?.label ?? "Mano de obra", unit: "m²", qty: 1, decimals: 2, priceKey: laborKey };
  const perM2 = [...t.perM2, labor].map((it) => line(it, waste, prices));
  const perEdge = t.perEdge.map((it) => line(it, waste, prices));
  const all = [...perM2, ...perEdge];
  const missing = all.filter((l) => l.key !== undefined && l.price === undefined).map((l) => l.item);
  return {
    perM2,
    perEdge,
    costPerM2: perM2.reduce((s, l) => s + l.cost, 0),
    costPerEdge: perEdge.reduce((s, l) => s + l.cost, 0),
    missing,
    complete: missing.length === 0,
  };
};

export const totalCost = (c: CostSummary, area: number, edgeLength: number) => c.costPerM2 * area + c.costPerEdge * edgeLength;

// Importe con el símbolo de la moneda, sin decimales salvo montos chicos
export const money = (x: number, currency: string): string =>
  Number.isFinite(x)
    ? `${currency} ${x.toLocaleString("es-AR", { minimumFractionDigits: x < 100 ? 2 : 0, maximumFractionDigits: x < 100 ? 2 : 0 })}`
    : "—";

// Importe para mostrar: en US$ si el usuario lo pidió y cargó el dólar del día, si no en la moneda de los precios
export const moneyView = (x: number, s: { currency: string; usdRate: number; showUsd: boolean }): string =>
  s.showUsd && s.usdRate > 0 ? money(x / s.usdRate, "US$") : money(x, s.currency);

// Precios recordados en este equipo entre sesiones (la página puede no tener almacenamiento: se ignora)
const STORAGE_KEY = "ingroma-entrepisos:precios";
export const loadStoredPrices = (): { prices: Prices; currency?: string; usdRate?: number } => {
  try {
    const raw = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "{}");
    return { prices: cleanPrices(raw?.prices), currency: typeof raw?.currency === "string" ? raw.currency : undefined,
      usdRate: raw?.usdRate > 0 ? Number(raw.usdRate) : undefined };
  } catch {
    return { prices: {} };
  }
};
export const storePrices = (prices: Prices, currency: string, usdRate = 0) => {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ prices, currency, usdRate }));
  } catch {
    // sin almacenamiento: los precios quedan en el caso guardado
  }
};

// Planilla de precios (CSV con «;», coma decimal: la abre Excel en español). Columnas: clave; descripción; unidad; precio.
export const pricesToCsv = (prices: Prices, currency: string): string => {
  const rows = [`clave;descripción;unidad;precio (${currency})`];
  for (const g of PRICE_GROUPS) {
    for (const e of g.entries) {
      const p = prices[e.key];
      rows.push([e.key, e.label, e.unit, p ? p.toLocaleString("es-AR", { useGrouping: false, maximumFractionDigits: 4 }) : ""].join(";"));
    }
  }
  return rows.join("\r\n") + "\r\n";
};

// Número escrito en es-AR («1.234,5») o con punto decimal («1234.5»)
export const parseAmount = (text: string): number => {
  let t = text.replace(/[^\d.,-]/g, "");
  if (t.includes(",")) t = t.replace(/\./g, "").replace(",", ".");
  else if (/^\d{1,3}(\.\d{3})+$/.test(t)) t = t.replace(/\./g, ""); // «12.500»: punto de miles
  const x = parseFloat(t);
  return Number.isFinite(x) ? x : NaN;
};

// Lee una planilla de precios: cada fila se reconoce por la clave o por la descripción de la lista; el precio es la
// última columna con algo escrito (si no es un importe, la fila queda sin precio). Devuelve los precios leídos y las filas que no se reconocieron.
export const parsePricesCsv = (text: string): { prices: Prices; unknown: string[] } => {
  const byLabel: Record<string, string> = {};
  for (const e of Object.values(ENTRY_BY_KEY)) byLabel[e.label.toLowerCase()] = e.key;
  const prices: Prices = {};
  const unknown: string[] = [];
  for (const raw of text.replace(/^﻿/, "").split(/\r?\n/)) {
    if (!raw.trim()) continue;
    const sep = raw.includes(";") ? ";" : raw.includes("\t") ? "\t" : ",";
    const cols = raw.split(sep).map((c) => c.trim().replace(/^"|"$/g, ""));
    const key = ENTRY_BY_KEY[cols[0]] ? cols[0] : byLabel[(cols[0] ?? "").toLowerCase()] ?? byLabel[(cols[1] ?? "").toLowerCase()];
    if (!key) {
      if (!/^clave$/i.test(cols[0])) unknown.push(cols[0]);
      continue;
    }
    const last = [...cols.slice(1)].reverse().find((c) => c !== "");
    const value = last !== undefined && /^[\s$€US.,\d-]*\d[\s.,\d]*$/.test(last) ? parseAmount(last) : NaN;
    if (value > 0) prices[key] = value;
  }
  return { prices, unknown };
};
