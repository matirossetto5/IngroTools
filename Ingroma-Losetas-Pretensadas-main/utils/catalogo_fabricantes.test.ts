import { describe, expect, it } from "vitest";
import { calculateSlab } from "./calculations";
import { SHAP_CATALOG, DEFAULT_INPUTS, catalogForLine, designation } from "../constants";

// Contraste con la ficha del fabricante (SHAP 30/60/120 «Losas huecas pretensadas», FICHA TÉCNICA LHP rev. 0.7).
// Los datos de abajo están transcriptos de la tabla «Luces libres máximas para apoyos simples» (peso propio, consumo de
// mortero, momento flexor admisible y luz por sobrecarga) y de las páginas de tipos/series y capa de compresión.
// La ficha NO trae cordones, Pe, áreas ni inercias: eso sigue estimado en `constants.ts`.

type Fila = { tipo: string; serie: number; peso: number; madm: number; mortero: number };
const SHAP: Fila[] = [
  ...[394, 590, 869, 1174].map((m, i) => ({ tipo: "LH10", serie: i + 1, peso: 160, madm: m, mortero: 4.4 })),
  ...[971, 1424, 1750, 2176].map((m, i) => ({ tipo: "LH12", serie: i + 1, peso: 180, madm: m, mortero: 6.1 })),
  ...[2484, 3136, 4418].map((m, i) => ({ tipo: "LH16", serie: i + 1, peso: 215, madm: m, mortero: 8.8 })),
  ...[5049, 5845, 6564].map((m, i) => ({ tipo: "LH20", serie: i + 1, peso: 255, madm: m, mortero: 11.0 })),
  ...[7358, 8346, 9369].map((m, i) => ({ tipo: "LH24", serie: i + 1, peso: 305, madm: m, mortero: 12.3 })),
  ...[10438, 12329].map((m, i) => ({ tipo: "LH26", serie: i + 1, peso: 350, madm: m, mortero: 14.5 })),
  ...[14800, 16910].map((m, i) => ({ tipo: "LH30", serie: i + 1, peso: 430, madm: m, mortero: 18.0 })),
  // SHAP 30: series A, B, C = 1, 2, 3
  ...[680, 1175, 1483].map((m, i) => ({ tipo: "SHAP30", serie: i + 1, peso: 155, madm: m, mortero: 4.4 })),
];

// [tipo, serie, sobrecarga kg/m², luz libre máxima de la tabla (m)]
const SPANS_SHAP: [string, number, number, number][] = [
  ["LH10", 1, 200, 2.86], ["LH10", 4, 1000, 2.75], ["LH10", 3, 1500, 1.95], ["LH12", 2, 500, 3.99], ["LH12", 4, 200, 6.67],
  ["LH12", 1, 1500, 2.05], ["LH16", 1, 800, 4.32], ["LH16", 3, 500, 6.93], ["LH20", 2, 200, 10.04], ["LH20", 3, 1500, 5.37],
  ["LH24", 1, 600, 7.96], ["LH24", 3, 1000, 7.48], ["LH26", 1, 500, 9.81], ["LH26", 2, 1500, 7.20], ["LH30", 1, 200, 13.61],
  ["LH30", 2, 1000, 9.63],
  // SHAP 30 (las luces de 200 y 300 kgm/m² están topadas por la longitud estándar de la serie, por eso se usan sobrecargas altas)
  ["SHAP30", 1, 400, 3.03], ["SHAP30", 2, 400, 4.02], ["SHAP30", 3, 400, 4.52], ["SHAP30", 3, 1000, 3.10],
];

const calc = (line: string, tipo: string, serie: number, span: number, liveLoad: number, hasTopping = false) =>
  calculateSlab({
    ...DEFAULT_INPUTS,
    selection: { line, type: tipo, series: serie },
    geometry: { ...DEFAULT_INPUTS.geometry, span, hasTopping },
    loads: { deadLoad: 0, liveLoad },
  })!;
const lineaDe = (tipo: string) => (tipo === "SHAP30" ? "SHAP 30" : "SHAP 60");

describe("catálogo SHAP contra la ficha LHP rev. 0.7", () => {
  it("peso propio, momento admisible y consumo de mortero coinciden con la ficha", () => {
    expect(SHAP_CATALOG).toHaveLength(SHAP.length);
    for (const f of SHAP) {
      const e = SHAP_CATALOG.find((x) => x.type === f.tipo && x.series === f.serie);
      expect(e, `${f.tipo}-${f.serie}`).toBeDefined();
      expect(e!.weight, `${f.tipo}-${f.serie} peso`).toBe(f.peso);
      expect(e!.madm, `${f.tipo}-${f.serie} Madm`).toBe(f.madm);
      expect(e!.mortar, `${f.tipo}-${f.serie} mortero`).toBe(f.mortero);
    }
  });

  it("espesores y series por línea según «Tipos / Series»", () => {
    const resumen = (line: string) => {
      const m = new Map<number, number[]>();
      catalogForLine(line).forEach((s) => m.set(s.thickness, [...(m.get(s.thickness) ?? []), s.series]));
      return Object.fromEntries(m);
    };
    // SHAP 60: 10/12 cm series 1-4; 16/20/24 cm series 1-3; 26/30 cm series 1-2
    expect(resumen("SHAP 60")).toEqual({ 10: [1, 2, 3, 4], 12: [1, 2, 3, 4], 16: [1, 2, 3], 20: [1, 2, 3], 24: [1, 2, 3], 26: [1, 2], 30: [1, 2] });
    // SHAP 120: 12 cm series 1-4; 16/20/24 cm series 1-3
    expect(resumen("SHAP 120")).toEqual({ 12: [1, 2, 3, 4], 16: [1, 2, 3], 20: [1, 2, 3], 24: [1, 2, 3] });
    // SHAP 30: 9,5 cm series A, B, C
    expect(catalogForLine("SHAP 30").map((x) => x.seriesLabel)).toEqual(["A", "B", "C"]);
  });

  it("designación como en la ficha: «SHAP 60 LH-24-3» y «SHAP 30 B»", () => {
    const lh24 = SHAP_CATALOG.find((x) => x.type === "LH24" && x.series === 3)!;
    expect(designation("SHAP 60", lh24)).toBe("SHAP 60 LH-24-3");
    expect(designation("SHAP 120", lh24)).toBe("SHAP 120 LH-24-3");
    expect(designation("SHAP 30", catalogForLine("SHAP 30")[1])).toBe("SHAP 30 B");
  });

  it("la luz de cálculo de la app (libre + 0,10 m) reproduce la tabla de luces máximas", () => {
    // La tabla sale de (peso + sobrecarga)·L²/8 = Madm con L = luz libre + 0,10 m. Con la luz de la tabla el momento de
    // servicio de la app debe dar el Madm del catálogo (la luz está redondeada a 1 cm: tolerancia 1 %).
    for (const [tipo, serie, q, luz] of SPANS_SHAP) {
      const madm = SHAP_CATALOG.find((x) => x.type === tipo && x.series === serie)!.madm;
      const r = calc(lineaDe(tipo), tipo, serie, luz, q);
      expect(Math.abs(r.forces.momentService / madm - 1), `${tipo}-${serie} q=${q}`).toBeLessThan(0.01);
    }
  });
});

describe("SHAP 30 con capa de compresión y longitudes estándar", () => {
  const servicio = (r: ReturnType<typeof calc>) => r.checks.find((c) => c.label.startsWith("Servicio"))!;
  const longitud = (r: ReturnType<typeof calc>) => r.checks.find((c) => c.label.startsWith("Longitud"));

  it("con capa usa el Madm compuesto de la ficha: A 903, B 1691 y C 2098 hasta 4,60 m / 1757 hasta 5,30 m", () => {
    expect(servicio(calc("SHAP 30", "SHAP30", 1, 3, 200, true)).limit).toBe(903);
    expect(servicio(calc("SHAP 30", "SHAP30", 2, 4, 200, true)).limit).toBe(1691);
    expect(servicio(calc("SHAP 30", "SHAP30", 3, 4.6, 200, true)).limit).toBe(2098);
    expect(servicio(calc("SHAP 30", "SHAP30", 3, 4.61, 200, true)).limit).toBe(1757);
    expect(servicio(calc("SHAP 30", "SHAP30", 3, 5.3, 200, true)).limit).toBe(1757);
  });

  it("con capa compara el momento de servicio total (loseta + capa + cargas) y falla si lo supera", () => {
    // B con capa de 5 cm (120 kg/m²): (155 + 120 + 200)·(3,9 + 0,1)²/8 = 950 < 1691
    const ok = servicio(calc("SHAP 30", "SHAP30", 2, 3.9, 200, true));
    expect(ok.value).toBeCloseTo(((155 + 120 + 200) * 4 * 4) / 8, 6);
    expect(ok.passed).toBe(true);
    // A con capa, 3,30 m y 600 kg/m²: (155 + 120 + 600)·3,4²/8 = 1264 > 903
    expect(servicio(calc("SHAP 30", "SHAP30", 1, 3.3, 600, true)).passed).toBe(false);
  });

  it("la pieza (luz libre + 0,20 m) no puede superar la longitud estándar de la serie", () => {
    expect(longitud(calc("SHAP 30", "SHAP30", 1, 3.3, 200))!.passed).toBe(true); // pieza de 3,50 = máximo de la A
    expect(longitud(calc("SHAP 30", "SHAP30", 1, 3.4, 200))!.passed).toBe(false);
    expect(longitud(calc("SHAP 30", "SHAP30", 3, 5.3, 200))!.passed).toBe(true);
    // las losas SHAP 60/120 se hacen a pedido: no hay verificación de longitud
    expect(longitud(calc("SHAP 60", "LH12", 2, 9, 200))).toBeUndefined();
  });

  it("avisa si la pieza es más corta que la serie (corresponde a una serie menor)", () => {
    expect(calc("SHAP 30", "SHAP30", 3, 3, 200).warnings.join(" ")).toMatch(/serie C se fabrica de 4,60 a 5,50/);
    expect(calc("SHAP 30", "SHAP30", 3, 4.5, 200).warnings.join(" ")).not.toMatch(/serie/);
  });
});

describe("recomendaciones de la ficha para la capa de compresión", () => {
  const conCapa = (t: number, grado = 25, g: Partial<typeof DEFAULT_INPUTS.geometry> = {}) =>
    calculateSlab({ ...DEFAULT_INPUTS, geometry: { ...DEFAULT_INPUTS.geometry, isRoughSurface: true, ...g, toppingThickness: t }, materials: { concreteGrade: grado } })!;

  it("4 a 6 cm de H20 o superior y superficie rugosa no genera avisos", () => {
    expect(conCapa(0.04).warnings).toEqual([]);
    expect(conCapa(0.06, 20).warnings).toEqual([]);
  });

  it("avisa fuera de 4-6 cm, por capas de más de 6 cm sin apuntalar y por hormigón menor que H20", () => {
    expect(conCapa(0.03).warnings.join(" ")).toMatch(/4 a 6 cm/);
    expect(conCapa(0.08).warnings.join(" ")).toMatch(/capas de 5 cm/);
    expect(conCapa(0.08, 25, { shored: true }).warnings.join(" ")).not.toMatch(/capas de 5 cm/);
    expect(conCapa(0.05, 17).warnings.join(" ")).toMatch(/H20/);
  });

  it("con superficie lisa avisa que el reglamento no da resistencia sin conectores", () => {
    expect(conCapa(0.05, 25, { isRoughSurface: false }).warnings.join(" ")).toMatch(/16\.4\.4\.2/);
  });

  it("sin capa y con luz/espesor > 40 recomienda junta de contracción en pisos rígidos", () => {
    const r = calc("SHAP 60", "LH12", 4, 5, 200); // 500/12 = 42
    expect(r.warnings.join(" ")).toMatch(/junta de contracción/);
    expect(calc("SHAP 60", "LH12", 4, 4.5, 200).warnings).toEqual([]); // 450/12 = 37,5
  });
});
