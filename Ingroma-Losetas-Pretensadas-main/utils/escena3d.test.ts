import { describe, expect, it } from "vitest";
import { calculateSlab } from "./calculations";
import { calculateSteelDeck, DEFAULT_STEEL_DECK } from "./steelDeck";
import { DEFAULT_INPUTS } from "../constants";
import { CAMARA_INICIAL, escenaDeck, escenaShap, estadio, proyectar } from "./escena3d";
import { memoriaShap, memoriaSteelDeck } from "./memoria";
import { EMPTY_PROJECT } from "./projectFile";

const finita = (e: ReturnType<typeof escenaShap>) => {
  expect(e.caras.length).toBeGreaterThan(50);
  for (const c of e.caras) for (const p of c.pts) for (const v of p) expect(Number.isFinite(v)).toBe(true);
};

describe("vista 3D", () => {
  it("SHAP: losas con alvéolos, apoyos y la luz del caso", () => {
    const r = calculateSlab(DEFAULT_INPUTS);
    const e = escenaShap(DEFAULT_INPUTS, r.slabProperties!, false);
    finita(e);
    expect(e.caras.some((c) => c.color === "#334155")).toBe(true); // huecos de los alvéolos
    const xs = e.caras.flatMap((c) => c.pts.map((p) => p[0]));
    expect(Math.max(...xs)).toBeCloseTo(DEFAULT_INPUTS.geometry.span + 0.1, 1); // apoyo de 7 cm + viga
    expect(e.rotulos[0].texto).toContain("luz libre");
  });

  it("SHAP con voladizo y apuntalada suma puntales", () => {
    const inputs = { ...DEFAULT_INPUTS, geometry: { ...DEFAULT_INPUTS.geometry, hasTopping: true }, cantilever: { length: 1, edgeLoad: 100 } };
    const sin = escenaShap({ ...inputs, cantilever: undefined }, calculateSlab(inputs).slabProperties!, false);
    const con = escenaShap(inputs, calculateSlab(inputs).slabProperties!, true);
    const puntales = (e: typeof sin) => e.caras.filter((c) => c.color === "#a16207").length;
    expect(puntales(con)).toBeGreaterThan(puntales(sin));
    expect(con.rotulos.some((r) => r.texto.startsWith("voladizo"))).toBe(true);
  });

  it("steel deck: chapa, hormigón y un apoyo por tramo", () => {
    const inputs = { ...DEFAULT_STEEL_DECK, spans: 2 as const };
    const e = escenaDeck(inputs, calculateSteelDeck(inputs));
    finita(e);
    expect(e.caras.some((c) => c.color === "#1e40af")).toBe(true);
    const xs = e.caras.flatMap((c) => c.pts.map((p) => p[0]));
    expect(Math.max(...xs)).toBeGreaterThan(2 * inputs.span);
  });

  it("estadio: contorno cerrado dentro de su caja", () => {
    const pts = estadio(0, 0, 0.08, 0.12);
    for (const [y, z] of pts) { expect(Math.abs(y)).toBeLessThanOrEqual(0.0400001); expect(Math.abs(z)).toBeLessThanOrEqual(0.0600001); }
  });

  it("proyección: ordena de atrás hacia adelante y da una caja finita", () => {
    const e = escenaShap(DEFAULT_INPUTS, calculateSlab(DEFAULT_INPUTS).slabProperties!, false);
    const p = proyectar(e, CAMARA_INICIAL);
    // las caras traseras de los sólidos opacos se descartan: quedan menos, pero más de la mitad
    expect(p.caras.length).toBeLessThan(e.caras.length);
    expect(p.caras.length).toBeGreaterThan(e.caras.length / 3);
    expect(p.caja.every(Number.isFinite)).toBe(true);
  });

  it("la memoria trae la vista 3D en los dos sistemas", () => {
    const m1 = memoriaShap(DEFAULT_INPUTS, calculateSlab(DEFAULT_INPUTS), EMPTY_PROJECT)!;
    const m2 = memoriaSteelDeck(DEFAULT_STEEL_DECK, calculateSteelDeck(DEFAULT_STEEL_DECK), EMPTY_PROJECT)!;
    for (const m of [m1, m2]) expect(m.bloques.some((b) => b.tipo === "figura" && b.texto === "Vista 3D" && b.svg?.includes("<polygon"))).toBe(true);
  });
});
