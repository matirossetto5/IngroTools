import { describe, expect, it } from "vitest";
import { calculateSlab } from "./calculations";
import { SHAP_CATALOG, SHAP_LINES, catalogForLine, DEFAULT_INPUTS } from "../constants";
import type { CalculationResult, InputState } from "../types";

// Los valores esperados se calculan acá con las fórmulas del reglamento y de la estática, no con el código bajo prueba.
// Unidades: kg, cm, m (momentos en kgm); 1 MPa = 10,1972 kg/cm².

const MPA = 1 / 0.0980665;
const con = (cambios: {
  selection?: Partial<InputState["selection"]>;
  geometry?: Partial<InputState["geometry"]>;
  materials?: Partial<InputState["materials"]>;
  loads?: Partial<InputState["loads"]>;
} = {}): InputState => ({
  selection: { ...DEFAULT_INPUTS.selection, ...cambios.selection },
  geometry: { ...DEFAULT_INPUTS.geometry, ...cambios.geometry },
  materials: { ...DEFAULT_INPUTS.materials, ...cambios.materials },
  loads: { ...DEFAULT_INPUTS.loads, ...cambios.loads },
});
const calc = (c?: Parameters<typeof con>[0]) => calculateSlab(con(c))!;
const sinCapa = (c: Parameters<typeof con>[0] = {}) => calc({ ...c, geometry: { ...c.geometry, hasTopping: false } });
const check = (r: CalculationResult, prefijo: string) => r.checks.find((c) => c.label.startsWith(prefijo))!;
const cerca = (real: number, esperado: number, tol = 1e-6) =>
  expect(Math.abs(real - esperado), `${real} ≠ ${esperado}`).toBeLessThanOrEqual(tol * Math.max(1, Math.abs(esperado)));

// Loseta del caso por defecto: LH12 serie 2, 180 kg/m², Madm 1424 kgm; luz de cálculo 4,60 m; capa de 5 cm H25
const BASE = SHAP_CATALOG.find((s) => s.type === "LH12" && s.series === 2)!;
const L = 4.6;
const E = 4700 * Math.sqrt(30) * MPA; // kg/cm², hormigón de la loseta H30
const I1 = (100 * 12 ** 3) / 12 - (450 * 9 ** 2) / 12; // cm⁴: 450 cm² de vacíos de 0,75·h de alto
// Fuerza de los cordones: T·(9 − a/2) = 1,6·Madm con a = T/(0,85·f'c·b)
const T = (() => { const k = 0.85 * 30 * MPA * 100; return k * (9 - Math.sqrt(81 - (2 * 1.6 * 142400) / k)); })();
const PE = 0.65 * T;
// Sección compuesta con la capa transformada
const n = Math.sqrt(25 / 30), A2 = 500 * n;
const Y = (750 * 6 + A2 * 14.5) / (750 + A2);
const IC = I1 + 750 * (Y - 6) ** 2 + (100 * n * 125) / 12 + A2 * (14.5 - Y) ** 2;

describe("catálogo", () => {
  it("24 losetas, ninguna repetida", () => {
    expect(SHAP_CATALOG).toHaveLength(24);
    expect(new Set(SHAP_CATALOG.map((s) => `${s.type}|${s.series}`)).size).toBe(24);
  });

  it("el momento admisible y el pretensado crecen con la serie; el peso y el espesor son del tipo", () => {
    for (const tipo of new Set(SHAP_CATALOG.map((s) => s.type))) {
      const series = SHAP_CATALOG.filter((s) => s.type === tipo).sort((a, b) => a.series - b.series);
      series.forEach((s, i) => {
        if (i > 0) {
          expect(s.madm, `${tipo}-${s.series}`).toBeGreaterThan(series[i - 1].madm);
          expect(s.prestressForce, `${tipo}-${s.series}`).toBeGreaterThan(series[i - 1].prestressForce);
        }
        expect(s.weight).toBe(series[0].weight);
        expect(s.thickness).toBe(tipo === "SHAP30" ? 9.5 : Number(tipo.replace(/\D/g, "")));
      });
    }
  });

  it("propiedades estimadas de LH12-2: área del peso, inercia sin los alvéolos y pretensado del equilibrio en rotura", () => {
    cerca(BASE.area, 750);
    cerca(BASE.inertia, I1);
    cerca(BASE.eccentricity, 3);
    cerca(BASE.tendonForce, T);
    cerca(BASE.prestressForce, PE);
    expect(T).toBeCloseTo(26857, 0);
  });

  it("bajo el Madm la fibra inferior queda cerca de 0,5·√f'c, la tracción admisible en servicio (LH12-2 a LH30-2)", () => {
    for (const s of SHAP_CATALOG.filter((x) => x.thickness >= 12 && !(x.type === "LH12" && x.series === 1))) {
      const S = s.inertia / (s.thickness / 2);
      const sigma = (s.madm * 100) / S - s.prestressForce * (1 / s.area + s.eccentricity / S); // tracción, kg/cm²
      expect(sigma / (Math.sqrt(30) * MPA), `${s.type}-${s.series}`).toBeGreaterThan(0.3);
      expect(sigma / (Math.sqrt(30) * MPA), `${s.type}-${s.series}`).toBeLessThan(0.7);
    }
  });
});

describe("caso por defecto (SHAP 60 LH-12-2, 4,50 m, capa de 5 cm H25)", () => {
  const r = calc();

  it("cargas: 180 + 120 + 150 = 450 kg/m; qu = 1,2·450 + 1,6·200 = 860 kg/m", () => {
    expect(r.loads).toMatchObject({ self: 180, dead: 150, live: 200, combination: "1,2·D + 1,6·L" });
    cerca(r.loads.topping, 120);
    cerca(r.loads.permanent, 450);
    cerca(r.loads.ultimate, 860);
  });

  it("esfuerzos con la luz de cálculo 4,60 m", () => {
    cerca(r.designSpan, L);
    cerca(r.forces.momentService, (650 * L * L) / 8);
    cerca(r.forces.momentUltimate, (860 * L * L) / 8);
    cerca(r.forces.shearUltimate, (860 * L) / 2);
  });

  it("aprueba todas las verificaciones, sin puntales; las que dependen de valores estimados van marcadas", () => {
    expect(r.checks.map((c) => [c.label, !!c.estimated])).toEqual([
      ["Flexión (Mu vs φMn)", false],
      ["Servicio con capa (M equivalente vs Madm)", true],
      ["Corte vertical (Vu vs φVn)", true],
      ["Corte horizontal losa-capa (Vu vs φVnh)", false],
      ["Etapa constructiva (hormigonado de la capa)", false],
      ["Flecha activa (L/480)", true],
      ["Flecha inmediata por sobrecarga (L/360)", true],
    ]);
    expect(r.checks.filter((c) => !c.passed)).toEqual([]);
    expect(r.topping).toMatchObject({ shoringRequired: false, shored: false });
  });
});

describe("combinación de cargas", () => {
  const qu = (deadLoad: number, liveLoad: number) => calc({ loads: { deadLoad, liveLoad } }).loads;
  it("1,2·D + 1,6·L, o 1,4·D si es mayor (sobrecarga menor que D/8)", () => {
    cerca(qu(150, 200).ultimate, 1.2 * 450 + 1.6 * 200);
    cerca(qu(700, 100).ultimate, 1.4 * 1000);
    expect(qu(700, 100).combination).toBe("1,4·D");
    cerca(qu(700, 125).ultimate, 1.2 * 1000 + 1.6 * 125); // D/8: dan lo mismo
  });
});

describe("flexión", () => {
  it("sin capa: Mn = 1,6·Madm y φ = 0,9", () => {
    const { capacity } = sinCapa();
    cerca(capacity.Mn, 1.6 * 1424);
    cerca(capacity.phiMn, 0.9 * 1.6 * 1424);
  });

  it("con capa: la misma T con más brazo, T·(h + t − 3 − a/2) y el bloque en la capa", () => {
    const { capacity } = calc();
    const a = T / (0.85 * 25 * MPA * 100);
    cerca(capacity.a, a);
    cerca(capacity.Mn, (T * (14 - a / 2)) / 100);
  });

  it("si el bloque no entra en la capa, el resto comprime la loseta", () => {
    const s = SHAP_CATALOG.find((x) => x.type === "LH30" && x.series === 2)!;
    const r = calc({ selection: { type: "LH30", series: 2 }, geometry: { span: 8, toppingThickness: 0.03 }, materials: { concreteGrade: 20 } });
    const kc = 0.85 * 20 * MPA * 100, ks = 0.85 * 30 * MPA * 100;
    const C1 = kc * 3, C2 = s.tendonForce - C1;
    expect(C2).toBeGreaterThan(0); // premisa del caso
    cerca(r.capacity.Mn, (C1 * (30 - 1.5) + C2 * (30 - 3 - C2 / ks / 2)) / 100);
  });

  it("todas las series: la capa nunca baja la resistencia y crece con su hormigón", () => {
    for (const s of catalogForLine("SHAP 60")) {
      const selection = { type: s.type, series: s.series };
      const sin = sinCapa({ selection }).capacity.Mn;
      const h20 = calc({ selection, materials: { concreteGrade: 20 } }).capacity.Mn;
      const h35 = calc({ selection, materials: { concreteGrade: 35 } }).capacity.Mn;
      expect(h20, s.type).toBeGreaterThan(sin);
      expect(h35, s.type).toBeGreaterThan(h20);
    }
  });
});

describe("sección que resiste", () => {
  it("sin capa es la loseta sola", () => {
    const { section } = sinCapa();
    cerca(section.I, I1);
    cerca(section.yBot, 6);
    cerca(section.Sb, I1 / 6);
    expect(section.n).toBe(1);
  });

  it("con capa: transformada con n = √(25/30)", () => {
    const { section } = calc();
    cerca(section.n, n);
    cerca(section.yBot, Y);
    cerca(section.I, IC);
    cerca(section.Sb, IC / Y);
    cerca(section.SbSlab, I1 / 6);
  });
});

describe("servicio contra el Madm de la ficha", () => {
  it("sin capa: (peso + cargas)·L²/8 ≤ Madm", () => {
    const c = check(sinCapa({ loads: { deadLoad: 0, liveLoad: 300 } }), "Servicio");
    cerca(c.value, (480 * L * L) / 8);
    expect(c).toMatchObject({ limit: 1424, passed: true });
    expect(c.estimated).toBeUndefined();
  });

  it("falla apenas supera el Madm aunque la flexión mayorada todavía pase", () => {
    // q = 100 y 6,40 m: 280·6,5²/8 = 1479 > 1424, pero 1,2·180 + 1,6·100 = 376 → 1986 < 0,9·1,6·1424 = 2051
    const r = sinCapa({ geometry: { span: 6.4 }, loads: { deadLoad: 0, liveLoad: 100 } });
    expect(check(r, "Servicio")).toMatchObject({ passed: false, info: "Supera el Madm del catálogo" });
    expect(check(r, "Flexión").passed).toBe(true);
  });

  it("alrededor de la luz máxima de la ficha (5,38 m, redondeada al cm) pasa de verificar a no verificar", () => {
    const uso = (span: number) => { const c = check(sinCapa({ geometry: { span }, loads: { deadLoad: 0, liveLoad: 200 } }), "Servicio"); return c.value / c.limit; };
    expect(uso(5.37)).toBeGreaterThan(0.99);
    expect(uso(5.37)).toBeLessThanOrEqual(1);
    expect(uso(5.39)).toBeGreaterThan(1);
  });

  it("con capa: la tracción inferior, M1/S1 + M2/Sb, no pasa la de la loseta sola bajo su Madm", () => {
    const S1 = I1 / 6, Sb = IC / Y, k = (L * L) / 8;
    cerca(check(calc(), "Servicio").value, 300 * k + (350 * k * S1) / Sb); // la loseta carga su peso y la capa
    cerca(check(calc({ geometry: { shored: true } }), "Servicio").value, 180 * k + (470 * k * S1) / Sb); // apuntalada, solo su peso
  });
});

describe("corte vertical (22.5.6.3)", () => {
  const r = calc();
  const S1 = I1 / 6, Sb = IC / Y, yc = Y - 6, web = 22 * 14, raiz = Math.sqrt(30) * MPA;

  it("en la sección crítica, a h/2 de la cara del apoyo, con el pretensado transferido en parte", () => {
    const x = 0.05 + 0.17 / 2;
    const s = r.shear.critical;
    cerca(s.x, x);
    cerca(s.transfer, (x + 0.02) / 0.475); // pieza 2 cm más allá del apoyo teórico; transferencia 50·9,5 mm
    cerca(s.Vu, 860 * (2.3 - x));
    const m = ((x * (L - x)) / 2) * 100; // momento por kg/m², en kg·cm
    const P = PE * s.transfer;
    const fpc = P / 750 - (P * 3 * yc) / I1 + (300 * m * yc) / I1;
    cerca(s.fpc, fpc);
    cerca(s.Vcw, (0.29 * raiz + 0.3 * fpc) * web);
  });

  it("lejos del apoyo: Vci con el momento de fisuración de la sección compuesta", () => {
    const { x, Vci, Mcre, Vd, phiVn, transfer } = r.shear.worst;
    expect(transfer).toBe(1); // premisa: pretensado completo
    const m = ((x * (L - x)) / 2) * 100;
    const fd = (300 * m) / S1 + (150 * m) / Sb;
    const mcre = (Sb * (0.5 * raiz + PE * (1 / 750 + 3 / S1) - fd)) / 100;
    cerca(Mcre, mcre);
    cerca(Vd, 450 * (2.3 - x));
    cerca(Vci, 0.05 * raiz * web + Vd + ((L - 2 * x) / (x * (L - x))) * mcre);
    cerca(phiVn, 0.75 * Vci);
  });

  it("la verificación toma la sección más exigida del diagrama", () => {
    const c = check(r, "Corte vertical");
    const uso = c.value / c.limit;
    for (const p of r.shearData.filter((q) => q.x >= r.shear.critical.x)) expect(p.Vu / p.phiVn).toBeLessThanOrEqual(uso + 1e-3);
    expect(r.shearData).toHaveLength(41);
    cerca(r.shearData[0].Vu, 860 * 2.3);
    expect(Math.abs(r.shearData[40].Vu)).toBeLessThan(1e-9);
  });
});

describe("corte horizontal losa-capa", () => {
  const limite = (isRoughSurface: boolean) => check(calc({ geometry: { isRoughSurface } }), "Corte horizontal").limit;
  it("φVnh = 0,75·ν·b·d con 0,55 MPa (rugosa) o 0,20 MPa (lisa)", () => {
    cerca(limite(true), 0.75 * 0.55 * MPA * 100 * 14);
    cerca(limite(false), 0.75 * 0.2 * MPA * 100 * 14);
  });
  it("sin capa no corresponde: no figura, ni la etapa constructiva", () => {
    const r = sinCapa();
    expect(r.checks.some((c) => /Corte horizontal|Etapa/.test(c.label))).toBe(false);
    expect(r.topping).toBeUndefined();
  });
});

describe("etapa constructiva", () => {
  it("sin puntales: la loseta sola con la capa fresca y 100 kg/m² de operarios, última o de servicio", () => {
    const k = (L * L) / 8;
    const ult = ((1.2 * 180 + 1.6 * 220) * k) / (0.9 * 1.6 * 1424), serv = (400 * k) / 1424;
    const c = check(calc(), "Etapa");
    cerca(c.value / c.limit, Math.max(ult, serv));
  });

  it("si no alcanza lo avisa; con la línea de puntales la capa carga dos tramos continuos (9/128·q·(L/2)²)", () => {
    const geometry = { span: 5.4, toppingThickness: 0.06 };
    const Lc = 5.5, wet = 0.06 * 2400 + 100;
    const sin = calc({ geometry });
    expect(((180 + wet) * Lc * Lc) / 8).toBeGreaterThan(1424); // premisa del caso
    expect(check(sin, "Etapa")).toMatchObject({ passed: false, info: "Requiere una línea de puntales al centro" });
    expect(sin.topping).toMatchObject({ shoringRequired: true, shored: false });
    const con1 = calc({ geometry: { ...geometry, shored: true } });
    const c = check(con1, "Etapa");
    const k = (Lc * Lc) / 8, kp = (9 / 128) * (Lc / 2) ** 2;
    cerca(c.value / c.limit, Math.max((1.2 * 180 * k + 1.6 * wet * kp) / (0.9 * 1.6 * 1424), (180 * k + wet * kp) / 1424));
    expect(c.passed).toBe(true);
    cerca(con1.topping!.shoreLoad, 1.25 * wet * (Lc / 2)); // reacción central de dos tramos
  });

  it("sin capa el apuntalamiento guardado no cambia nada", () => {
    expect(sinCapa({ geometry: { shored: true } })).toEqual(sinCapa());
  });
});

describe("flechas", () => {
  const Lcm = 460;
  const delta = (q: number, I: number) => (5 * (q / 100) * Lcm ** 4) / (384 * E * I);
  const contraflecha = (PE * 3 * Lcm ** 2) / (8 * E * I1);

  it("contraflecha Pe·e·L²/(8·E·I); peso y capa sobre la loseta, el resto sobre la compuesta", () => {
    const { deflections: d } = calc();
    cerca(d.camber, contraflecha);
    cerca(d.instantDead, delta(300, I1) + delta(150, IC));
    cerca(d.instantLive, delta(200, IC));
    cerca(calc({ geometry: { shored: true } }).deflections.instantDead, delta(180, I1) + delta(270, IC));
  });

  it("activa: diferida = 2·(permanentes − contraflecha), con la sobrecarga si la aumenta", () => {
    const { deflections: d } = calc();
    const diferida = 2 * (delta(300, I1) + delta(150, IC) - contraflecha);
    cerca(d.longTerm, diferida);
    cerca(d.active, diferida + delta(200, IC)); // las dos hacia abajo
    cerca(d.limitActive, 460 / 480);
    cerca(d.limitLive, 460 / 360);
  });

  it("si la losa sigue subiendo la sobrecarga la alivia: gobierna la diferida sola, en valor absoluto", () => {
    const r = sinCapa({ selection: { type: "LH30", series: 2 }, geometry: { span: 6.5 } });
    expect(r.deflections.longTerm).toBeLessThan(0);
    expect(r.deflections.active).toBe(r.deflections.longTerm);
    const c = check(r, "Flecha activa");
    expect(c.passed).toBe(-r.deflections.active <= r.deflections.limitActive);
    expect(c.passed).toBe(false);
    expect(c.info).toMatch(/subiendo/);
  });
});

describe("malla de retracción (0,0018·100·t)", () => {
  it.each([
    [0.05, 0.9, "Q131 (Ø5 c/15)"],
    [0.07, 1.26, "Q131 (Ø5 c/15)"],
    [0.08, 1.44, "Q188 (Ø6 c/15)"],
    [0.12, 2.16, "Q335 (Ø8 c/15)"],
    [0.2, 3.6, "Q524 (Ø10 c/15)"],
    [0.3, 5.4, "Especial (>Q524)"],
  ])("capa de %f m → %f cm²/m → %s", (toppingThickness, area, nombre) => {
    const t = calc({ geometry: { toppingThickness } }).topping!;
    cerca(t.meshArea, area);
    expect(t.mesh).toBe(nombre);
  });
});

describe("diagramas", () => {
  it("momento nulo en los apoyos y máximo en el centro; corte antisimétrico", () => {
    const r = calc();
    expect(r.chartData).toHaveLength(41);
    cerca(r.chartData[0].moment, 0);
    cerca(r.chartData[40].moment, 0);
    cerca(r.chartData[20].moment, r.forces.momentUltimate);
    cerca(r.chartData[0].shear, -r.chartData[40].shear);
  });
});

describe("robustez", () => {
  it("una loseta que no existe o que la línea no fabrica no da resultado", () => {
    expect(calculateSlab(con({ selection: { type: "XX99", series: 9 } }))).toBeUndefined();
    expect(calculateSlab(con({ selection: { line: "SHAP 120", type: "LH10", series: 1 } }))).toBeUndefined();
  });

  it("todas las losetas dan números finitos y verificaciones coherentes, con y sin capa, de 0,5 a 20 m", () => {
    for (const line of SHAP_LINES) {
      for (const s of catalogForLine(line)) {
        for (const span of [0.5, 2.5, 4.5, 9, 20]) {
          for (const geometry of [{ hasTopping: false }, { hasTopping: true }, { hasTopping: true, shored: true }]) {
            const r = calculateSlab({ ...con({ selection: { line, type: s.type, series: s.series }, geometry: { span, ...geometry } }), cantilever: { length: 1, edgeLoad: 100 } })!;
            const caso = `${line} ${s.type}/${s.series} L=${span} ${JSON.stringify(geometry)}`;
            for (const c of r.checks) {
              expect(Number.isFinite(c.value) && Number.isFinite(c.limit), `${caso}: ${c.label}`).toBe(true);
              if (c.passed) expect(Math.abs(c.value), `${caso}: ${c.label}`).toBeLessThanOrEqual(c.limit + 1e-9);
            }
            for (const p of r.shearData) expect(Number.isFinite(p.Vu) && Number.isFinite(p.phiVn), caso).toBe(true);
          }
        }
      }
    }
  });

  it("más sobrecarga nunca mejora la flexión, el servicio ni el corte", () => {
    const uso = (liveLoad: number, p: string) => { const c = check(calc({ loads: { liveLoad } }), p); return c.value / c.limit; };
    for (const p of ["Flexión", "Servicio", "Corte vertical", "Corte horizontal"]) {
      expect(uso(300, p), p).toBeGreaterThan(uso(200, p));
      expect(uso(600, p), p).toBeGreaterThan(uso(300, p));
    }
  });
});
