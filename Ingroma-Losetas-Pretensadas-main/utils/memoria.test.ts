import { describe, expect, it } from "vitest";
import { calculateSlab } from "./calculations";
import { calculateSteelDeck, DEFAULT_STEEL_DECK } from "./steelDeck";
import { DEFAULT_INPUTS } from "../constants";
import { EMPTY_PROJECT } from "./projectFile";
import { memoriaShap, memoriaSteelDeck } from "./memoria";

const TIPOS = new Set(["titulo", "seccion", "sub", "texto", "dato", "nota", "ok", "nok", "sep", "tabla", "figura"]);

const controlar = (m: ReturnType<typeof memoriaShap>) => {
  expect(m).toBeDefined();
  expect(m!.bloques.length).toBeGreaterThan(20);
  for (const b of m!.bloques) {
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
  // sin NaN / undefined colados en el texto
  const todo = JSON.stringify(m);
  expect(todo).not.toMatch(/undefined|NaN/);
};

describe("memoria neutra", () => {
  it("losa SHAP por defecto", () => {
    const m = memoriaShap(DEFAULT_INPUTS, calculateSlab(DEFAULT_INPUTS), EMPTY_PROJECT);
    controlar(m);
    expect(m!.bloques.some((b) => b.tipo === "seccion" && b.texto!.startsWith("1. Datos"))).toBe(true);
    expect(m!.bloques.filter((b) => b.tipo === "figura" && b.svg).length).toBe(3); // corte, esquema longitudinal y vista 3D
    expect(m!.bloques.filter((b) => b.tipo === "figura" && b.archivo).length).toBeGreaterThan(2);
  });

  it("losa SHAP con voladizo y precios", () => {
    const inputs = { ...DEFAULT_INPUTS, cantilever: { length: 1, edgeLoad: 100 } };
    const m = memoriaShap(inputs, calculateSlab(inputs), { ...EMPTY_PROJECT, obra: "Prueba" },
      { area: 100, waste: 5, edgeLength: 10, currency: "$", usdRate: 0, showUsd: false, prices: { malla: 10, "mo:shap": 500 } });
    controlar(m);
    expect(m!.proyecto.obra).toBe("Prueba");
    expect(m!.bloques.some((b) => b.tipo === "seccion" && b.texto!.includes("Voladizo"))).toBe(true);
    expect(m!.bloques.some((b) => b.tipo === "sub" && b.texto === "Análisis económico")).toBe(true);
  });

  it("steel deck por defecto, con voladizo y vibraciones", () => {
    const base = DEFAULT_STEEL_DECK;
    controlar(memoriaSteelDeck(base, calculateSteelDeck(base), EMPTY_PROJECT));
    const con = { ...base, cantilever: { length: 1, edgeLoad: 50 }, vibration: { occupancy: "oficina", damping: 0.03, liveLoad: 50, beamSpan: 6, beamInertia: 50000, floorWidth: 12 } } as typeof base;
    const m = memoriaSteelDeck(con, calculateSteelDeck(con), EMPTY_PROJECT);
    controlar(m);
    expect(m!.bloques.some((b) => b.tipo === "seccion" && b.texto!.startsWith("7 ter"))).toBe(true);
  });
});
