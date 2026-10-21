import { describe, expect, it } from "vitest";
import { calculateSteelDeck, DEFAULT_STEEL_DECK, lookupLoadTable, SteelDeckInputs, unshoredLength } from "./steelDeck";
import {
  CONCRETE_BY_TOPPING, DECK_SECTIONS, GAUGES, LOAD_NO_CONNECTORS, LOAD_SPANS, LOAD_WITH_CONNECTORS, TOPPINGS,
  UNSHORED_LENGTH, UNSHORED_TOPPINGS, SpanCount,
} from "../steelDeck/alcor75";

// Placa colaborante Alcor 75 (Manual Técnico 2025 rev. 00). Los valores esperados se calculan acá a mano.

const con = (c: Partial<SteelDeckInputs> = {}): SteelDeckInputs => ({ ...DEFAULT_STEEL_DECK, ...c });
const MPA = 1 / 0.0980665; // kg/cm² por MPa

describe("datos transcriptos del manual", () => {
  it("peso total del sistema = hormigón + placa, como la tabla «Peso propio de los elementos» (redondeado)", () => {
    const totales: Record<number, [number, number, number]> = {
      50: [218, 220, 224], 55: [230, 232, 236], 60: [242, 244, 248], 80: [290, 292, 296], 100: [338, 340, 344], 120: [386, 388, 392],
    };
    for (const t of TOPPINGS) {
      GAUGES.forEach((g, i) => expect(Math.round(CONCRETE_BY_TOPPING[t].weight + DECK_SECTIONS[g].weight), `${t} mm cal. ${g}`).toBe(totales[t][i]));
    }
  });

  it("el volumen de hormigón da el mismo ancho medio de nervio en todos los espesores (Wr/Cs ≈ 0,507)", () => {
    for (const t of TOPPINGS) {
      expect((CONCRETE_BY_TOPPING[t].volume * 100 - t / 10) / 7.5, `${t} mm`).toBeCloseTo(0.5067, 3);
    }
  });

  it("tablas de sobrecarga: bajan con la luz, suben con el hormigón y el calibre, los conectores nunca restan, tope 2000", () => {
    for (const set of [LOAD_NO_CONNECTORS, LOAD_WITH_CONNECTORS]) {
      for (const g of GAUGES) {
        const espesores = Object.keys(set[g]).map(Number);
        for (const t of espesores) {
          const row = set[g][t];
          expect(row).toHaveLength(LOAD_SPANS.length);
          row.forEach((q, i) => {
            expect(q).toBeLessThanOrEqual(2000);
            if (i > 0) expect(q, `cal ${g} ${t} mm L=${LOAD_SPANS[i]}`).toBeLessThanOrEqual(row[i - 1]);
          });
        }
        espesores.slice(1).forEach((t, k) => set[g][t].forEach((q, i) => expect(q).toBeGreaterThanOrEqual(set[g][espesores[k]][i])));
      }
      for (const t of Object.keys(set[22]).map(Number)) {
        set[22][t].forEach((q, i) => {
          expect(set[20][t][i]).toBeGreaterThanOrEqual(q);
          expect(set[18][t][i]).toBeGreaterThanOrEqual(set[20][t][i]);
        });
      }
    }
    for (const g of GAUGES) {
      for (const t of Object.keys(LOAD_WITH_CONNECTORS[g]).map(Number)) {
        LOAD_WITH_CONNECTORS[g][t].forEach((q, i) => expect(q).toBeGreaterThanOrEqual(LOAD_NO_CONNECTORS[g][t][i]));
      }
    }
    expect(LOAD_WITH_CONNECTORS[22][50]).toBeUndefined(); // el manual no tabula 50 mm con conectores
  });

  it("Tabla N° 1: baja con el hormigón, sube con los tramos y con el calibre", () => {
    for (const g of GAUGES) {
      for (const n of [1, 2, 3] as SpanCount[]) {
        const row = UNSHORED_LENGTH[g][n];
        expect(row).toHaveLength(UNSHORED_TOPPINGS.length);
        row.slice(1).forEach((v, i) => expect(v).toBeLessThan(row[i]));
        if (n > 1) row.forEach((v, i) => expect(v).toBeGreaterThan(UNSHORED_LENGTH[g][(n - 1) as SpanCount][i]));
      }
    }
    UNSHORED_LENGTH[22][1].forEach((v, i) => expect(UNSHORED_LENGTH[20][1][i]).toBeGreaterThan(v));
  });
});

describe("tabla de sobrecarga admisible", () => {
  const row = LOAD_NO_CONNECTORS[22][50];

  it("en los puntos de la tabla da el valor tabulado", () => {
    LOAD_SPANS.forEach((L, i) => expect(lookupLoadTable(row, L).value).toBe(row[i]));
  });

  it("interpola linealmente entre dos luces: 2,50 m entre 715 (2,40) y 621 (2,60) = 668", () => {
    const t = lookupLoadTable(row, 2.5);
    expect(t.value).toBeCloseTo(668, 9);
    expect([t.spanLo, t.spanHi, t.qLo, t.qHi]).toEqual([2.4, 2.6, 715, 621]);
  });

  it("por debajo de 1,80 m toma el valor de 1,80 (del lado seguro) y por encima de 5,00 m queda fuera de tabla", () => {
    expect(lookupLoadTable(row, 1.2)).toMatchObject({ value: 1195, belowRange: true, outOfRange: false });
    expect(lookupLoadTable(row, 5.01).outOfRange).toBe(true);
    const r = calculateSteelDeck(con({ span: 5.2 }));
    expect(r.checks[0].passed).toBe(false);
    expect(r.checks[0].info).toMatch(/fuera de la tabla/);
  });

  it("compara la carga superpuesta (muerta adicional + uso) con la tabla del caso", () => {
    const r = calculateSteelDeck(con({ span: 2.5, deadLoad: 150, liveLoad: 300 }));
    expect(r.superimposed).toBe(450);
    expect(r.checks[0]).toMatchObject({ value: 450, passed: true });
    expect(calculateSteelDeck(con({ span: 2.5, deadLoad: 150, liveLoad: 519 })).checks[0].passed).toBe(false); // 669 > 668
  });

  it("con conectores usa la Tabla N° 3", () => {
    const r = calculateSteelDeck(con({ connectors: true, topping: 55, span: 3.0 }));
    expect(r.table.value).toBe(805);
    expect(r.table.name).toMatch(/N° 3/);
  });

  it("cargas puntuales: amplifica la carga superpuesta un 30 %", () => {
    const r = calculateSteelDeck(con({ deadLoad: 100, liveLoad: 200, pointLoads: true }));
    expect(r.superimposed).toBeCloseTo(390, 9);
    expect(r.warnings.join(" ")).toMatch(/punzonamiento/);
  });

  it("combinaciones que el manual no cubre devuelven un error en vez de un resultado", () => {
    expect(calculateSteelDeck(con({ connectors: true, topping: 50 }))).toMatchObject({ valid: false, checks: [] });
    expect(calculateSteelDeck(con({ concreteGrade: 17 })).error).toMatch(/H21/);
  });
});

describe("etapa constructiva (Tabla N° 1)", () => {
  it("60 mm se interpola entre 55 y 80 mm", () => {
    const v = unshoredLength(22, 60, 1);
    expect(v.interpolated).toBe(true);
    expect(v.value).toBeCloseTo(2.27 + ((2.06 - 2.27) * 5) / 25, 9);
  });

  it("sin puntales hasta la longitud de la tabla; más allá, una línea de puntales y la placa queda continua", () => {
    expect(calculateSteelDeck(con({ spans: 1, span: 2.32 })).unshored.required).toBe(false);
    const r = calculateSteelDeck(con({ spans: 1, span: 2.33 }));
    // simple: 2,32 m; con un puntal al centro, 2 tramos de 1,165 m contra la columna «doble» (2,90 m)
    expect(r.unshored).toMatchObject({ required: true, shoreLines: 1, subSpanMax: 2.9 });
    expect(r.unshored.subSpan).toBeCloseTo(1.165, 9);
  });

  it("si una línea no alcanza, agrega más", () => {
    // cal. 22, 120 mm, triple: 2,33 m. Con 5,00 m: 2 tramos de 2,50 > 2,33; 3 de 1,667 sí
    const r = calculateSteelDeck(con({ topping: 120, spans: 3, span: 5 }));
    expect(r.unshored.shoreLines).toBe(2);
  });
});

describe("verificaciones complementarias (caso por defecto: cal. 22, 50 mm, H21, L = 2,50 m, D = 150, L = 300)", () => {
  const r = calculateSteelDeck(DEFAULT_STEEL_DECK);
  const As = 9.58, Fy = 250 * MPA, fc = 21 * MPA, h = 12.5, hc = 5;
  const yb = 85.8 / 24.1;
  const d = h - yb;
  const wu = 1.2 * (210 + 8.3 + 150) + 1.6 * 300;

  it("peso propio 218,3 kg/m² y carga última 1,2·(218,3 + 150) + 1,6·300", () => {
    expect(r.systemWeight).toBeCloseTo(218.3, 9);
    expect(r.flexure.wu).toBeCloseTo(wu, 9);
  });

  it("flexión: Mn = As·Fy·(d − a/2), a = As·Fy/(0,85·f'c·100), φ = 0,9", () => {
    const T = As * Fy;
    const a = T / (0.85 * fc * 100);
    expect(r.flexure.d).toBeCloseTo(d, 9);
    expect(r.flexure.a).toBeCloseTo(a, 9);
    expect(r.flexure.Mn).toBeCloseTo((T * (d - a / 2)) / 100, 6);
    expect(r.flexure.phiMn).toBeCloseTo((0.9 * T * (d - a / 2)) / 100, 6);
    expect(r.flexure.Mu).toBeCloseTo((wu * 2.5 * 2.5) / 8, 9);
    // fluencia total: c = a/0,85 = 1,58 cm; ε en la cresta = 0,003·(5 − c)/c = 0,0065 > εy = 0,00125
    expect(r.flexure.fullYield).toBe(true);
  });

  it("corte: φVc = 0,75·0,17·√21 MPa·880 cm² (volumen 0,088 m³/m² por 1 m) contra wu·L/2", () => {
    expect(r.shear.Ac).toBeCloseTo(880, 9);
    expect(r.shear.phiVn).toBeCloseTo(0.75 * 0.17 * Math.sqrt(21) * MPA * 880, 6);
    expect(r.shear.Vu).toBeCloseTo((wu * 2.5) / 2, 9);
  });

  it("flecha: Id = (Iu + Ic)/2 del SDI, carga superpuesta contra L/360", () => {
    const n = 200000 / (4700 * Math.sqrt(21));
    const nAs = n * As;
    const ycc = (-nAs + Math.sqrt(nAs ** 2 + 2 * 100 * nAs * d)) / 100;
    expect(100 * ycc ** 2 / 2).toBeCloseTo(nAs * (d - ycc), 6);
    const Ic = (100 * ycc ** 3) / 3 + nAs * (d - ycc) ** 2 + n * 85.8;
    const rib = ((0.088 * 100 - hc) / 7.5) * 100 * 7.5;
    const yu = (0.5 * 100 * hc * hc + nAs * d + rib * (h - 3.75)) / (100 * hc + nAs + rib);
    const Iu = (100 * hc ** 3) / 12 + 100 * hc * (yu - hc / 2) ** 2 + n * 85.8 + nAs * (d - yu) ** 2 + rib * (7.5 ** 2 / 12 + (h - yu - 3.75) ** 2);
    expect(r.deflection.Ic).toBeCloseTo(Ic, 6);
    expect(r.deflection.Iu).toBeCloseTo(Iu, 6);
    const Ec = 4700 * Math.sqrt(21) * MPA;
    expect(r.deflection.delta).toBeCloseTo((5 * 4.5 * 250 ** 4) / (384 * Ec * (Iu + Ic) / 2), 9);
    expect(r.deflection.limit).toBeCloseTo(250 / 360, 9);
  });

  it("reacciones de servicio: (218,3 + 450)·L en viga interior y la mitad en la de borde", () => {
    expect(r.reactions.interior).toBeCloseTo(668.3 * 2.5, 9);
    expect(r.reactions.edge).toBeCloseTo((668.3 * 2.5) / 2, 9);
  });

  it("el caso por defecto verifica todo y no necesita puntales (triple: 2,99 m)", () => {
    expect(r.checks.every((c) => c.passed)).toBe(true);
    expect(r.unshored.required).toBe(false);
  });
});

describe("justificación de la tabla", () => {
  it("con la sobrecarga tabulada, flexión, corte y flecha teóricos verifican en todos los puntos: gobierna la adherencia", () => {
    // Lo que afirma la memoria: relaciones de uso máximas ≈ 0,95 (flexión), 0,82 (corte) y 0,92 (flecha).
    const max = { flex: 0, corte: 0, flecha: 0 };
    for (const connectors of [false, true]) {
      const set = connectors ? LOAD_WITH_CONNECTORS : LOAD_NO_CONNECTORS;
      for (const g of GAUGES) {
        for (const t of Object.keys(set[g]).map(Number)) {
          set[g][t].forEach((q, i) => {
            const r = calculateSteelDeck(con({ gauge: g, topping: t, connectors, span: LOAD_SPANS[i], deadLoad: 0, liveLoad: q }));
            expect(r.checks.every((c) => c.passed), `cal ${g} ${t} mm L=${LOAD_SPANS[i]} q=${q}`).toBe(true);
            max.flex = Math.max(max.flex, r.flexure.Mu / r.flexure.phiMn);
            max.corte = Math.max(max.corte, r.shear.Vu / r.shear.phiVn);
            max.flecha = Math.max(max.flecha, r.deflection.delta / r.deflection.limit);
          });
        }
      }
    }
    expect(max.flex).toBeGreaterThan(0.94);
    expect(max.flex).toBeLessThan(0.96);
    expect(max.corte).toBeGreaterThan(0.81);
    expect(max.corte).toBeLessThan(0.83);
    expect(max.flecha).toBeGreaterThan(0.91);
    expect(max.flecha).toBeLessThan(0.93);
  });
});
