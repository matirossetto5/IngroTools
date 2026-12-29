import { describe, expect, it } from "vitest";
import { PRICE_GROUPS, cleanPrices, costTakeoff, money, parsePricesCsv, priceKeys, pricesToCsv, totalCost } from "./costs";
import { DEFAULT_TAKEOFF_SETTINGS, deckTakeoff, shapTakeoff } from "./takeoff";
import { calculateSlab } from "./calculations";
import { calculateSteelDeck, DEFAULT_STEEL_DECK } from "./steelDeck";
import { DEFAULT_SEARCH, rankByCost, searchAll } from "./optimizer";
import { DEFAULT_INPUTS, SHAP_CATALOG } from "../constants";
import { normalizeCase, EMPTY_PROJECT } from "./projectFile";
import { shapSectionGeometry, voidWidth } from "./alveolos";
import { parseAmount } from "./format";

const cerca = (a: number, b: number, tol = 1e-9) => expect(Math.abs(a - b)).toBeLessThanOrEqual(tol * Math.max(1, Math.abs(b)));

describe("análisis económico", () => {
  const inputs = DEFAULT_INPUTS; // SHAP 60 LH-12-2 con capa de 5 cm H25
  const t = shapTakeoff(inputs, calculateSlab(inputs)!)!;
  const prices = {
    [priceKeys.shap("SHAP 60", "SHAP 60 LH-12-2")]: 45000,
    [priceKeys.mortar]: 90000,
    [priceKeys.concrete(25)]: 120000,
    [priceKeys.mesh]: 2500,
    [priceKeys.bonding]: 800,
    [priceKeys.laborShap]: 15000,
  };

  it("cada ítem del cómputo con precio tiene su clave en la lista del editor", () => {
    const keys = new Set(PRICE_GROUPS.flatMap((g) => g.entries.map((e) => e.key)));
    for (const it of t.perM2) if (it.priceKey) expect(keys.has(it.priceKey)).toBe(true);
    const d = deckTakeoff({ ...DEFAULT_STEEL_DECK, topping: 80, connectors: true }, calculateSteelDeck({ ...DEFAULT_STEEL_DECK, topping: 80, connectors: true }))!;
    for (const it of d.perM2) if (it.priceKey) expect(keys.has(it.priceKey)).toBe(true);
    expect(keys.has(priceKeys.laborDeck)).toBe(true);
  });

  it("costo por m² = Σ cantidad·(1 + desperdicio)·precio, con el mortero de litros a m³ y la mano de obra", () => {
    const c = costTakeoff(t, 10, prices, priceKeys.laborShap);
    const mortarL = t.perM2[1].qty; // l/m²
    const mesh = t.perM2.find((i) => i.priceKey === priceKeys.mesh)!.qty;
    const esperado = 45000 + mortarL * 1.1 * 0.001 * 90000 + 0.05 * 1.1 * 120000 + mesh * 1.1 * 2500 + 1.1 * 800 + 15000;
    cerca(c.costPerM2, esperado);
    expect(c.complete).toBe(true);
    cerca(totalCost(c, 320, 0), esperado * 320);
  });

  it("los ítems sin precio no suman y se listan como faltantes", () => {
    const c = costTakeoff(t, 0, { [priceKeys.mesh]: 2500 }, priceKeys.laborShap);
    expect(c.complete).toBe(false);
    expect(c.missing).toContain(t.perM2[0].item);
    expect(c.missing.some((m) => m.includes("Losas SHAP: montaje"))).toBe(true);
    cerca(c.costPerM2, t.perM2.find((i) => i.priceKey === priceKeys.mesh)!.qty * 2500);
  });

  it("el acero de la placa no se cotiza aparte (va en el precio por m² de la placa)", () => {
    const d = deckTakeoff(DEFAULT_STEEL_DECK, calculateSteelDeck(DEFAULT_STEEL_DECK))!;
    expect(d.perM2.find((i) => i.item === "Acero de la placa")!.priceKey).toBeUndefined();
    const c = costTakeoff(d, 0, { [priceKeys.deck(22)]: 30000 }, priceKeys.laborDeck);
    expect(c.costPerM2).toBe(30000);
  });

  it("importes es-AR y con punto decimal; los inválidos se descartan", () => {
    expect(parseAmount("1.234,5")).toBe(1234.5);
    expect(parseAmount("$ 120.000")).toBe(120000);
    expect(parseAmount("1234.5")).toBe(1234.5);
    expect(parseAmount("abc")).toBeNaN();
    expect(cleanPrices({ a: 3, b: -1, c: "4", d: NaN })).toEqual({ a: 3 });
    expect(money(72857.4, "$")).toBe("$ 72.857");
    expect(money(2.5, "US$")).toBe("US$ 2,50");
  });

  it("planilla CSV: bajar y volver a cargar da los mismos precios; reconoce filas por descripción", () => {
    const csv = pricesToCsv({ ...prices, [priceKeys.concrete(25)]: 120000.75 }, "$");
    expect(parsePricesCsv(csv).prices).toEqual({ ...prices, [priceKeys.concrete(25)]: 120000.75 });
    const r = parsePricesCsv("Hormigón H30;95.000\nAlgo raro;12\nmalla;;kg;2.600,5\nAlcor 75 calibre 22;Alcor 75 calibre 22;m²;\n");
    expect(r.prices).toEqual({ [priceKeys.concrete(30)]: 95000, [priceKeys.mesh]: 2600.5 });
    expect(r.unknown).toEqual(["Algo raro"]);
  });

  it("los precios se guardan con el caso", () => {
    const state = {
      system: "losetas" as const, project: EMPTY_PROJECT, losetas: DEFAULT_INPUTS, steelDeck: DEFAULT_STEEL_DECK,
      search: DEFAULT_SEARCH, takeoff: { ...DEFAULT_TAKEOFF_SETTINGS, currency: "US$", prices },
    };
    expect(normalizeCase(state).takeoff).toEqual(state.takeoff);
    expect(normalizeCase({ ...state, takeoff: { ...state.takeoff, prices: { a: -2, b: 5 } } }).takeoff.prices).toEqual({ b: 5 });
  });

  it("buscador por costo: primero las que verifican con todos los precios, de la más barata a la más cara", () => {
    const res = searchAll(DEFAULT_SEARCH);
    const fake = new Map(res.shap.map((c, i) => [c, { value: 1000 - i, complete: i % 2 === 0 }]));
    const ranked = rankByCost(res.shap, (c) => fake.get(c));
    const firstGroup = ranked.filter((c) => c.passed && fake.get(c)!.complete);
    expect(ranked.slice(0, firstGroup.length)).toEqual(firstGroup);
    for (let i = 1; i < firstGroup.length; i++) expect(fake.get(firstGroup[i])!.value).toBeGreaterThanOrEqual(fake.get(firstGroup[i - 1])!.value);
    expect(ranked.findIndex((c) => !c.passed)).toBeGreaterThanOrEqual(res.shap.filter((c) => c.passed).length);
  });
});

// Área de un estadio de ancho a y alto c
const stadiumArea = (a: number, c: number) => {
  const m = Math.min(a, c);
  return m * (Math.max(a, c) - m) + (Math.PI * m * m) / 4;
};

describe("esquema del corte SHAP", () => {
  it("el alvéolo de estadio tiene el área pedida", () => {
    cerca(stadiumArea(voidWidth(40, 8), 8), 40); // vertical
    expect(voidWidth(40, 8)).toBeLessThan(8);
    cerca(stadiumArea(voidWidth(40, 6), 6), 40); // horizontal (losas finas)
    expect(voidWidth(40, 6)).toBeGreaterThan(6);
  });

  it("el hormigón del corte dibujado coincide con el área que sale del peso de la ficha (con alvéolos que entran)", () => {
    for (const slab of SHAP_CATALOG) {
      const g = shapSectionGeometry(slab, 0.6);
      const voids = g.n * stadiumArea(g.a, g.c);
      expect(g.a).toBeLessThan(g.pitch);
      expect(g.c).toBeLessThan(g.h);
      cerca((g.b * g.h - voids) * (100 / g.b), slab.area, 0.02);
    }
  });
});
