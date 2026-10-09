import { describe, expect, it } from "vitest";
import { calculateSlab } from "./calculations";
import { CATALOGS, DEFAULT_INPUTS } from "../constants";

// Contraste con las fichas de los fabricantes (SHAP: FICHA TÉCNICA LHP rev. 0.7; VIBROCOM: folleto Losa Hueca Pretensada 2022).
// Los datos de abajo están transcriptos de las tablas «Momento flexor admisible» y «Luces libres máximas / sobrecargas».
// Las fichas NO traen cordones, Pe, áreas ni inercias: eso sigue estimado en `constants.ts`.

type Fila = { tipo: string; serie: number; peso: number; madm: number };
const SHAP: Fila[] = [
  ...[394, 590, 869, 1174].map((m, i) => ({ tipo: "LH10", serie: i + 1, peso: 160, madm: m })),
  ...[971, 1424, 1750, 2176].map((m, i) => ({ tipo: "LH12", serie: i + 1, peso: 180, madm: m })),
  ...[2484, 3136, 4418].map((m, i) => ({ tipo: "LH16", serie: i + 1, peso: 215, madm: m })),
  ...[5049, 5845, 6564].map((m, i) => ({ tipo: "LH20", serie: i + 1, peso: 255, madm: m })),
  ...[7358, 8346, 9369].map((m, i) => ({ tipo: "LH24", serie: i + 1, peso: 305, madm: m })),
  ...[10438, 12329].map((m, i) => ({ tipo: "LH26", serie: i + 1, peso: 350, madm: m })),
  ...[14800, 16910].map((m, i) => ({ tipo: "LH30", serie: i + 1, peso: 430, madm: m })),
  // SHAP 30: series A, B, C = 1, 2, 3
  ...[680, 1175, 1483].map((m, i) => ({ tipo: "SHAP30", serie: i + 1, peso: 155, madm: m })),
];
const VIBROCOM: Fila[] = [
  ...[430, 589, 827, 1079].map((m, i) => ({ tipo: "LP 10", serie: i + 1, peso: 170, madm: m })),
  ...[982, 1390, 1663, 2091].map((m, i) => ({ tipo: "LP 12", serie: i + 1, peso: 200, madm: m })),
  ...[2540, 2868, 4276, 4683].map((m, i) => ({ tipo: "LP 16", serie: i + 1, peso: 250, madm: m })),
  ...[4077, 4567, 5585, 6269].map((m, i) => ({ tipo: "LP 20", serie: i + 1, peso: 310, madm: m })),
  ...[5062, 6034, 7849, 8908].map((m, i) => ({ tipo: "LP 24", serie: i + 1, peso: 330, madm: m })),
  ...[11771, 12240].map((m, i) => ({ tipo: "LP 26", serie: i + 1, peso: 350, madm: m })),
  ...[15390, 16736].map((m, i) => ({ tipo: "LP 30", serie: i + 1, peso: 370, madm: m })),
];

// [tipo, serie, sobrecarga kg/m², luz libre máxima de la tabla (m)]
const SPANS_SHAP: [string, number, number, number][] = [
  ["LH10", 1, 200, 2.86], ["LH10", 4, 1000, 2.75], ["LH12", 2, 500, 3.99], ["LH12", 4, 200, 6.67],
  ["LH16", 3, 500, 6.93], ["LH20", 2, 200, 10.04], ["LH24", 3, 1000, 7.48], ["LH26", 1, 500, 9.81], ["LH30", 2, 1000, 9.63],
  // SHAP 30 (las luces de 200 y 300 kgm/m² están topadas por la longitud estándar de la serie, por eso se usan sobrecargas altas)
  ["SHAP30", 1, 400, 3.03], ["SHAP30", 2, 400, 4.02], ["SHAP30", 3, 400, 4.52], ["SHAP30", 3, 1000, 3.10],
];
const SPANS_VIBROCOM: [string, number, number, number][] = [
  ["LP 10", 1, 100, 3.67], ["LP 10", 4, 600, 3.45], ["LP 12", 2, 300, 4.82], ["LP 16", 3, 100, 9.99],
  ["LP 20", 4, 600, 7.52], ["LP 24", 2, 300, 8.85], ["LP 26", 1, 600, 10.06], ["LP 30", 2, 100, 16.98],
];

const sinCapa = (brand: string, tipo: string, serie: number, span: number, liveLoad: number) =>
  calculateSlab({
    ...DEFAULT_INPUTS,
    selection: { brand, type: tipo, series: serie },
    geometry: { ...DEFAULT_INPUTS.geometry, span, hasTopping: false },
    loads: { deadLoad: 0, liveLoad },
  });

describe("catálogo contra las fichas de los fabricantes", () => {
  it.each([["SHAP", SHAP], ["VIBROCOM", VIBROCOM]] as const)("%s: peso propio y momento admisible coinciden con la ficha", (marca, filas) => {
    expect(CATALOGS[marca]).toHaveLength(filas.length);
    for (const f of filas) {
      const e = CATALOGS[marca].find((x) => x.type === f.tipo && x.series === f.serie);
      expect(e, `${marca} ${f.tipo}-${f.serie}`).toBeDefined();
      expect(e!.weight, `${marca} ${f.tipo}-${f.serie} peso`).toBe(f.peso);
      expect(e!.madm, `${marca} ${f.tipo}-${f.serie} Madm`).toBe(f.madm);
    }
  });

  it("SHAP 30 tiene series A, B y C", () => {
    expect(CATALOGS.SHAP.filter((x) => x.type === "SHAP30").map((x) => x.seriesLabel)).toEqual(["A", "B", "C"]);
  });

  it("SHAP: la luz de cálculo de la app (libre + 0,10 m) reproduce la tabla de luces máximas", () => {
    // Las tablas salen de (peso + sobrecarga)·L²/8 = Madm con L = luz libre + 0,10 m. Con la luz de la tabla el momento de
    // servicio de la app debe dar el Madm del catálogo (la luz está redondeada a 1 cm: tolerancia 1 %).
    for (const [tipo, serie, q, luz] of SPANS_SHAP) {
      const madm = CATALOGS.SHAP.find((x) => x.type === tipo && x.series === serie)!.madm;
      const r = sinCapa("SHAP", tipo, serie, luz, q);
      expect(Math.abs(r.forces.momentService / madm - 1), `${tipo}-${serie} q=${q}`).toBeLessThan(0.01);
    }
  });

  it("VIBROCOM: la tabla del folleto equivale a una luz de cálculo = luz libre − 0,10 m; la app usa la luz libre (más conservador)", () => {
    // Con la luz de la tabla la app obtiene un momento de servicio 2·0,10/L % mayor que el Madm: nunca menor.
    for (const [tipo, serie, q, luz] of SPANS_VIBROCOM) {
      const madm = CATALOGS.VIBROCOM.find((x) => x.type === tipo && x.series === serie)!.madm;
      const r = sinCapa("VIBROCOM", tipo, serie, luz, q);
      const relacion = r.forces.momentService / madm;
      expect(relacion, `${tipo}-${serie} q=${q}`).toBeGreaterThan(0.99);
      expect(relacion, `${tipo}-${serie} q=${q}`).toBeLessThan(1 + (2 * 0.1) / luz + 0.015);
    }
  });
});
