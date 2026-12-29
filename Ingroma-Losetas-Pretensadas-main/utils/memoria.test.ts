import { describe, expect, it } from "vitest";
import { calculateSlab } from "./calculations";
import { calculateSteelDeck, DEFAULT_STEEL_DECK, DEFAULT_VIBRATION } from "./steelDeck";
import { DEFAULT_INPUTS } from "../constants";
import { EMPTY_PROJECT } from "./projectFile";
import { MemoriaNeutra, memoriaShap, memoriaSteelDeck } from "./memoria";

const TIPOS = new Set(["titulo", "seccion", "sub", "texto", "dato", "nota", "ok", "nok", "sep", "tabla", "figura"]);

const controlar = (m: MemoriaNeutra) => {
  expect(m.bloques.length).toBeGreaterThan(20);
  for (const b of m.bloques) {
    expect(TIPOS.has(b.tipo), b.tipo).toBe(true);
    if (b.tipo === "tabla") {
      expect(b.filas!.length).toBeGreaterThan(0);
      expect(b.estilos!.length).toBe(b.filas!.length);
      const cols = b.filas![0].length;
      for (const f of b.filas!) expect(f.length).toBe(cols);
    } else if (b.tipo === "figura") {
      expect(Boolean(b.svg) !== Boolean(b.archivo)).toBe(true);
      if (b.svg) expect(b.svg).toMatch(/^<svg xmlns="http:\/\/www\.w3\.org\/2000\/svg" /);
      if (b.archivo) expect(b.archivo).toMatch(/\.webp$/);
    } else {
      expect(b.texto, b.tipo).toBeTruthy();
    }
  }
  // las secciones, numeradas de corrido, y los subtítulos dentro de la suya
  let n = 0, k = 0;
  for (const b of m.bloques) {
    if (b.tipo === "seccion") { k = 0; expect(b.texto).toMatch(new RegExp(`^${++n}\\. `)); }
    if (b.tipo === "sub") expect(b.texto).toMatch(new RegExp(`^${n}\\.${++k} `));
  }
  // sin NaN / undefined / Infinity colados en el texto
  const todo = JSON.stringify(m);
  expect(todo).not.toMatch(/undefined|NaN|Infinity|∞/);
};

const seccion = (m: MemoriaNeutra, titulo: string) => m.bloques.some((b) => b.tipo === "seccion" && b.texto!.replace(/^\d+\. /, "").startsWith(titulo));

describe("memoria neutra", () => {
  it("losa SHAP por defecto", () => {
    const m = memoriaShap(DEFAULT_INPUTS, calculateSlab(DEFAULT_INPUTS)!, EMPTY_PROJECT);
    controlar(m);
    expect(m.bloques.filter((b) => b.tipo === "figura" && b.svg).length).toBe(3); // corte, esquema longitudinal y vista 3D
    expect(m.bloques.filter((b) => b.tipo === "figura" && b.archivo).length).toBeGreaterThan(2);
    expect(seccion(m, "Etapa constructiva")).toBe(true);
    expect(seccion(m, "Voladizo")).toBe(false);
  });

  it("todas las verificaciones del caso figuran en el resumen y con su veredicto en el desarrollo", () => {
    const geometry = { ...DEFAULT_INPUTS.geometry, shored: true };
    for (const inputs of [DEFAULT_INPUTS, { ...DEFAULT_INPUTS, geometry, cantilever: { length: 1, edgeLoad: 100 } }, { ...DEFAULT_INPUTS, geometry: { ...geometry, hasTopping: false } },
      { ...DEFAULT_INPUTS, geometry: { ...geometry, hasTopping: false }, cantilever: { length: 1, edgeLoad: 100 } }]) {
      const r = calculateSlab(inputs)!;
      const m = memoriaShap(inputs, r, EMPTY_PROJECT);
      controlar(m);
      expect(m.bloques.filter((b) => b.tipo === "ok" || b.tipo === "nok")).toHaveLength(r.checks.length + 1); // y la conclusión
    }
    const deck = { ...DEFAULT_STEEL_DECK, cantilever: { length: 1, edgeLoad: 50 }, vibration: { ...DEFAULT_VIBRATION, beamInertia: 50000 } };
    const r = calculateSteelDeck(deck);
    const m = memoriaSteelDeck(deck, r, EMPTY_PROJECT)!;
    controlar(m);
    expect(m.bloques.filter((b) => b.tipo === "ok" || b.tipo === "nok")).toHaveLength(r.checks.length + 1);
    expect(seccion(m, "Vibraciones")).toBe(true);
  });

  it("losa SHAP sin capa: sin las secciones de la capa y con una sola columna si gobierna la sección crítica", () => {
    const inputs = { ...DEFAULT_INPUTS, geometry: { ...DEFAULT_INPUTS.geometry, hasTopping: false } };
    const m = memoriaShap(inputs, calculateSlab(inputs)!, EMPTY_PROJECT);
    controlar(m);
    expect(seccion(m, "Etapa constructiva") || seccion(m, "Corte horizontal")).toBe(false);
  });

  it("SHAP 30 con longitud estándar: también tiene su veredicto", () => {
    const inputs = { ...DEFAULT_INPUTS, selection: { line: "SHAP 30", type: "SHAP30", series: 1 }, geometry: { ...DEFAULT_INPUTS.geometry, span: 3 } };
    const r = calculateSlab(inputs)!;
    const m = memoriaShap(inputs, r, EMPTY_PROJECT);
    controlar(m);
    expect(m.bloques.filter((b) => b.tipo === "ok" || b.tipo === "nok")).toHaveLength(r.checks.length + 1);
  });

  it("con voladizo y precios", () => {
    const inputs = { ...DEFAULT_INPUTS, cantilever: { length: 1, edgeLoad: 100 } };
    const m = memoriaShap(inputs, calculateSlab(inputs)!, { ...EMPTY_PROJECT, obra: "Prueba" },
      { area: 100, waste: 5, edgeLength: 10, currency: "$", usdRate: 0, showUsd: false, prices: { malla: 10, "mo:shap": 500 } });
    controlar(m);
    expect(m.proyecto.obra).toBe("Prueba");
    expect(seccion(m, "Voladizo")).toBe(true);
    expect(m.bloques.some((b) => b.tipo === "sub" && b.texto!.endsWith("Análisis económico"))).toBe(true);
  });

  it("steel deck fuera de tabla: sin memoria si no hay resultado, y sin números inventados si la luz no entra", () => {
    const largo = { ...DEFAULT_STEEL_DECK, span: 6 };
    const m = memoriaSteelDeck(largo, calculateSteelDeck(largo), EMPTY_PROJECT)!;
    controlar(m);
    expect(m.bloques.at(-1)).toBeDefined();
    expect(m.resultados.at(-1)![1]).toBe("NO VERIFICA");
    const invalido = { ...DEFAULT_STEEL_DECK, topping: 50, connectors: true };
    expect(memoriaSteelDeck(invalido, calculateSteelDeck(invalido), EMPTY_PROJECT)).toBeUndefined();
  });
});
