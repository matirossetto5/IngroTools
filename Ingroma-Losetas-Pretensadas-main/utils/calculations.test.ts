import { describe, expect, it } from "vitest";
import { calculateSlab } from "./calculations";
import { SHAP_CATALOG, SHAP_LINES, catalogForLine, CONCRETE_DENSITY, DEFAULT_INPUTS, GRAVITY } from "../constants";
import type { InputState } from "../types";

// Los valores esperados se calculan acá a mano con las fórmulas del reglamento / de estática, no con el código
// bajo prueba. Unidades como en la app: kg, kgm, cm; internamente SI.

const con = (cambios: {
  selection?: Partial<InputState["selection"]>;
  geometry?: Partial<InputState["geometry"]>;
  materials?: Partial<InputState["materials"]>;
  loads?: Partial<InputState["loads"]>;
}): InputState => ({
  selection: { ...DEFAULT_INPUTS.selection, ...cambios.selection },
  geometry: { ...DEFAULT_INPUTS.geometry, ...cambios.geometry },
  materials: { ...DEFAULT_INPUTS.materials, ...cambios.materials },
  loads: { ...DEFAULT_INPUTS.loads, ...cambios.loads },
});
const sinCapa = (c: Parameters<typeof con>[0] = {}) => con({ ...c, geometry: { ...c.geometry, hasTopping: false } });
const cerca = (real: number, esperado: number, tol = 1e-6) =>
  expect(Math.abs(real - esperado)).toBeLessThanOrEqual(tol * Math.max(1, Math.abs(esperado)));

const BASE = SHAP_CATALOG.find((s) => s.type === "LH12" && s.series === 2)!; // loseta del caso por defecto
const L = DEFAULT_INPUTS.geometry.span + 0.1; // SHAP: luz de cálculo = luz libre + 0,10 m
const E_LOSETA = 4700 * Math.sqrt(30) * 1e6; // Pa, hormigón de la loseta H30

describe("catálogos", () => {
  it("tienen las cantidades esperadas y ninguna loseta repetida", () => {
    expect(SHAP_CATALOG).toHaveLength(24);
    for (const lista of [SHAP_CATALOG]) {
      const claves = lista.map((s) => `${s.type}|${s.series}`);
      expect(new Set(claves).size).toBe(claves.length);
    }
  });

  it("el momento admisible crece con la serie dentro de cada tipo, y el peso y el espesor son del tipo", () => {
    for (const lista of [SHAP_CATALOG]) {
      const porTipo = new Map<string, typeof lista>();
      lista.forEach((s) => porTipo.set(s.type, [...(porTipo.get(s.type) ?? []), s]));
      for (const [tipo, series] of porTipo) {
        const ordenadas = [...series].sort((a, b) => a.series - b.series);
        ordenadas.forEach((s, i) => {
          if (i > 0) expect(s.madm, `${tipo} serie ${s.series}`).toBeGreaterThan(ordenadas[i - 1].madm);
          expect(s.weight).toBe(series[0].weight);
          expect(s.thickness).toBe(series[0].thickness);
        });
        expect(series[0].thickness).toBe(tipo === "SHAP30" ? 9.5 : Number(tipo.replace(/\D/g, "")));
      }
    }
  });

  it("el área sale del peso propio de la ficha (hormigón de 2400 kg/m³) y la inercia se escala con el mismo factor de vacíos", () => {
    for (const s of SHAP_CATALOG) {
      cerca(s.area, (s.weight / 2400) * 10000);
      const vacios = s.area / (100 * s.thickness);
      expect(vacios).toBeGreaterThan(0.5);
      expect(vacios).toBeLessThan(0.75);
      cerca(s.inertia, (vacios * 100 * s.thickness ** 3) / 12);
      cerca(s.eccentricity, s.thickness / 2 - 3);
      expect(s.prestressForce).toBe(15000 + s.series * 6000 + s.thickness * 500);
    }
  });
});

describe("caso por defecto (SHAP LH12 serie 2, 4,5 m, capa de 5 cm H25)", () => {
  const r = calculateSlab(DEFAULT_INPUTS);

  it("cargas: pp 180 + capa 120 + muerta 150 = 450 kg/m; u = 1,2·450 + 1,6·200 = 860 kg/m", () => {
    expect(r.details!.loads.w_slab).toBeCloseTo(180, 6);
    expect(r.details!.loads.w_topping).toBeCloseTo(0.05 * CONCRETE_DENSITY, 6);
    expect(r.details!.loads.w_dead_add).toBeCloseTo(150, 6);
    expect(r.details!.loads.w_live).toBeCloseTo(200, 6);
    expect(r.details!.loads.w_u).toBeCloseTo(860, 6);
  });

  it("esfuerzos con la luz de cálculo L+0,10: M = wL²/8 y V = wL/2", () => {
    cerca(r.forces.momentService, (650 * L * L) / 8);
    cerca(r.forces.momentUltimate, (860 * L * L) / 8);
    cerca(r.forces.shearUltimate, (860 * L) / 2);
    expect(r.forces.momentUltimate).toBeCloseTo(2274.7, 1);
  });

  it("resultado coherente: aprueba las 6 verificaciones y no pide puntales", () => {
    expect(r.checks.map((c) => c.label)).toEqual([
      "Flexión (Mu vs φMn)", "Corte Vertical (Vu vs φVn)", "Corte Horizontal (Rasante)", "Etapa Constructiva", "Flecha Activa",
      "Servicio (M vs Madm del catálogo)",
    ]);
    expect(r.checks.every((c) => c.passed)).toBe(true);
    expect(r.composite.shoredRequired).toBe(false);
  });
});

describe("luz de cálculo según el fabricante", () => {
  it("SHAP usa L+0,10 m, igual en SHAP 60 y SHAP 120 (misma tabla por metro de ancho)", () => {
    for (const line of ["SHAP 60", "SHAP 120"]) {
      const shap = calculateSlab(sinCapa({ selection: { line, type: "LH12", series: 2 }, loads: { deadLoad: 0, liveLoad: 0 } }));
      cerca(shap.forces.momentService, (BASE.weight * (4.6 * 4.6)) / 8);
    }
  });
});

describe("combinación de cargas", () => {
  it("la carga viva entra con 1,6 y la muerta con 1,2", () => {
    const a = calculateSlab(con({ loads: { deadLoad: 100, liveLoad: 100 } })).details!.loads.w_u;
    cerca(calculateSlab(con({ loads: { deadLoad: 100, liveLoad: 200 } })).details!.loads.w_u - a, 1.6 * 100);
    cerca(calculateSlab(con({ loads: { deadLoad: 200, liveLoad: 100 } })).details!.loads.w_u - a, 1.2 * 100);
  });
});

describe("capacidad a flexión", () => {
  it("sin capa de compresión: Mn = 1,6·Madm y φ = 0,9 (CIRSOC 201, sección controlada por tracción)", () => {
    const r = calculateSlab(sinCapa());
    cerca(r.capacity.baseMadm, BASE.madm);
    cerca(r.capacity.compositeMn, 1.6 * BASE.madm);
    expect(r.capacity.phiMn).toBeCloseTo(0.9 * r.capacity.compositeMn, 9);
    expect(r.details!.coeffs.phi_flexure).toBe(0.9);
    const flex = r.checks.find((c) => c.label.startsWith("Flexión"))!;
    expect(flex.limit).toBeCloseTo(r.capacity.phiMn, 9);
  });

  it("con capa: brazo interno aumentado, Mn = T·(h+t−0,03 − a/2) con a = T/(0,85·f'c·b)", () => {
    const fc = 25e6;
    const h = BASE.thickness / 100;
    const T = (1.6 * BASE.madm * GRAVITY) / (0.85 * (h - 0.025));
    const a = T / (0.85 * fc * 1.0);
    const esperado = (T * (h + 0.05 - 0.03 - a / 2)) / GRAVITY;
    cerca(calculateSlab(DEFAULT_INPUTS).capacity.compositeMn, esperado);
  });

  it("la capa mejora la capacidad y un hormigón de capa más resistente la mejora un poco más", () => {
    const sin = calculateSlab(sinCapa()).capacity.compositeMn;
    const h25 = calculateSlab(con({ materials: { concreteGrade: 25 } })).capacity.compositeMn;
    const h35 = calculateSlab(con({ materials: { concreteGrade: 35 } })).capacity.compositeMn;
    expect(sin).toBeLessThan(h25);
    expect(h25).toBeLessThan(h35);
  });

  it("crece con la serie", () => {
    const m = [1, 2, 3, 4].map((s) => calculateSlab(con({ selection: { type: "LH12", series: s } })).capacity.compositeMn);
    expect([...m].sort((a, b) => a - b)).toEqual(m);
  });
});

describe("sección compuesta", () => {
  it("sin capa la inercia compuesta es la de la loseta", () => {
    const d = calculateSlab(sinCapa()).details!;
    cerca(d.section.I_comp, d.section.I_base);
    cerca(d.section.I_base, BASE.inertia);
    expect(d.section.n_ratio).toBe(1);
  });

  it("con capa: relación modular √(25/30), fibra neutra entre h/2 y h+t, mayor inercia", () => {
    const d = calculateSlab(DEFAULT_INPUTS).details!;
    cerca(d.section.n_ratio, Math.sqrt(25 / 30));
    cerca(d.section.b_eff, 100 * Math.sqrt(25 / 30));
    expect(d.section.y_bot).toBeGreaterThan(BASE.thickness / 2);
    expect(d.section.y_bot).toBeLessThan(BASE.thickness + 5);
    expect(d.section.I_comp).toBeGreaterThan(d.section.I_base);
  });

  it("con capa del mismo hormigón que la loseta (H30) la sección transformada es la suma geométrica", () => {
    const d = calculateSlab(con({ materials: { concreteGrade: 30 } })).details!;
    const h = 12, t = 5, A1 = BASE.area, A2 = 100 * t;
    const y = (A1 * (h / 2) + A2 * (h + t / 2)) / (A1 + A2);
    cerca(d.section.y_bot, y);
    const I = BASE.inertia + A1 * (y - h / 2) ** 2 + (100 * t ** 3) / 12 + A2 * (h + t / 2 - y) ** 2;
    cerca(d.section.I_comp, I);
  });
});

describe("flechas", () => {
  const r = calculateSlab(DEFAULT_INPUTS);
  const d = r.details!;
  const Ipp = BASE.inertia / 1e8; // m4
  const Icomp = d.section.I_comp / 1e8;
  const dd = (w_kgm: number, I: number) => (5 * w_kgm * GRAVITY * L ** 4) / (384 * E_LOSETA * I);

  it("contraflecha del pretensado: Pe·e·L²/(8EI)", () => {
    cerca(r.deflections.camber, 100 * ((BASE.prestressForce * GRAVITY * (BASE.eccentricity / 100) * L ** 2) / (8 * E_LOSETA * Ipp)), 1e-9);
    expect(r.deflections.camber).toBeCloseTo(1.1084, 3);
  });

  it("flecha instantánea: pp y capa con la inercia de la loseta, muerta adicional y viva con la compuesta", () => {
    cerca(r.deflections.instantDead, 100 * (dd(180, Ipp) + dd(120, Ipp) + dd(150, Icomp)), 1e-9);
    cerca(r.deflections.instantLive, 100 * dd(200, Icomp), 1e-9);
  });

  it("flecha activa = viva + λ·(sostenida − contraflecha), con λ = 2, y es la que se verifica contra L/480", () => {
    const sostenida = r.deflections.instantDead / 100;
    const activa = r.deflections.instantLive / 100 + 2 * (sostenida - r.deflections.camber / 100);
    cerca(r.deflections.activeDeflection, activa * 100, 1e-9);
    cerca(r.deflections.limits.l480, (L * 100) / 480);
    cerca(r.deflections.limits.l240, (L * 100) / 240);
    const chequeo = r.checks.find((c) => c.label === "Flecha Activa")!;
    expect(chequeo.passed).toBe(Math.abs(r.deflections.activeDeflection) <= r.deflections.limits.l480);
  });

  it("la flecha viva crece con la luz a la cuarta potencia", () => {
    const a = calculateSlab(con({ geometry: { span: 4 } })).deflections.instantLive;
    const b = calculateSlab(con({ geometry: { span: 5 } })).deflections.instantLive;
    cerca(b / a, (5.1 / 4.1) ** 4, 1e-9);
  });
});

describe("corte vertical", () => {
  const r = calculateSlab(DEFAULT_INPUTS);

  it("diagrama de media luz con 41 puntos: Vu(0) = wuL/2 y Vu = 0 en el centro", () => {
    expect(r.shearData).toHaveLength(41);
    cerca(r.shearData[0].Vu, (860 * L) / 2, 1e-4);
    expect(Math.abs(r.shearData[40].Vu)).toBeLessThan(1e-6);
    cerca(r.shearData[40].x, L / 2, 1e-3);
  });

  it("φVcw = 0,75·(0,29√f'c + 0,3·fpc)·bw·dp con f'c = 30 MPa", () => {
    const fpc = (BASE.prestressForce * GRAVITY) / (BASE.area / 1e4) / 1e6; // MPa
    const esperado = (0.75 * (0.29 * Math.sqrt(30) + 0.3 * fpc) * 0.22 * (0.17 - 0.03) * 1e6) / GRAVITY;
    cerca(r.shearData[0].Vcw, esperado, 1e-4);
    expect(esperado).toBeCloseTo(6790.6, 1);
  });

  it("la resistencia de diseño nunca supera φVcw ni φVci, y φ = 0,75", () => {
    for (const p of r.shearData) {
      expect(p.phiVn).toBeLessThanOrEqual(Math.min(p.Vcw, p.Vci) + 1e-6);
      expect(p.phiVn).toBeGreaterThan(0);
    }
    expect(r.details!.coeffs.phi_shear).toBe(0.75);
  });

  it("la sección crítica (h/2 del apoyo) coincide con el diagrama", () => {
    const x = 0.17 / 2;
    const chequeo = r.checks.find((c) => c.label.startsWith("Corte Vertical"))!;
    cerca(chequeo.value, 860 * (L / 2 - x), 2e-2); // 40 puntos: se toma el más cercano a h/2
  });
});

describe("corte horizontal (rasante) de la capa", () => {
  const lim = (rugosa: boolean) =>
    calculateSlab(con({ geometry: { isRoughSurface: rugosa } })).checks.find((c) => c.label.startsWith("Corte Horizontal"))!.limit;

  it("superficie rugosa 0,55 MPa frente a lisa 0,20 MPa: relación 2,75", () => {
    cerca(lim(true) / lim(false), 0.55 / 0.2);
  });

  it("φVnh = 0,75·ν·bv·d con d = h + t − 0,03", () => {
    cerca(lim(false), (0.75 * 0.2e6 * 1.0 * (0.12 + 0.05 - 0.03)) / GRAVITY, 1e-9);
  });

  it("sin capa no corresponde y no puede fallar", () => {
    const c = calculateSlab(sinCapa()).checks.find((x) => x.label.startsWith("Corte Horizontal"))!;
    expect(c.passed).toBe(true);
    expect(c.info).toBe("N/A");
  });
});

describe("etapa constructiva", () => {
  const momentoConst = (span: number, e: number) => {
    const Lc = span + 0.1;
    const w = 1.2 * BASE.weight + 1.6 * (e * CONCRETE_DENSITY) + 1.6 * 100;
    return (w * Lc * Lc) / 8;
  };

  it("momento de obra = (1,2·pp + 1,6·capa + 1,6·100 kg/m²)·L²/8 frente a φ·1,6·Madm con φ = 0,9", () => {
    const r = calculateSlab(DEFAULT_INPUTS);
    const c = r.checks.find((x) => x.label === "Etapa Constructiva")!;
    cerca(c.value, momentoConst(4.5, 0.05));
    cerca(c.limit, 0.9 * 1.6 * BASE.madm);
    expect(c.passed).toBe(momentoConst(4.5, 0.05) <= 0.9 * 1.6 * BASE.madm);
  });

  it("pide puntales cuando el momento de obra supera la capacidad de la loseta sola, y avisa", () => {
    const i = con({ geometry: { span: 6.5 } });
    expect(momentoConst(6.5, 0.05)).toBeGreaterThan(0.9 * 1.6 * BASE.madm); // premisa del caso
    const r = calculateSlab(i);
    expect(r.composite.shoredRequired).toBe(true);
    const c = r.checks.find((x) => x.label === "Etapa Constructiva")!;
    expect(c.passed).toBe(false);
    expect(c.info).toBe("REQUIERE PUNTALES");
  });

  it("sin capa no hay etapa constructiva que verificar", () => {
    expect(calculateSlab(sinCapa({ geometry: { span: 6.5 } })).checks.find((x) => x.label === "Etapa Constructiva")!.passed).toBe(true);
  });
});

describe("malla de retracción (0,0018·b·t)", () => {
  const malla = (t: number) => calculateSlab(con({ geometry: { toppingThickness: t } })).composite;
  it.each([
    [0.05, 0.9, "Q131 (Ø5 c/15)"],
    [0.07, 1.26, "Q131 (Ø5 c/15)"],
    [0.08, 1.44, "Q188 (Ø6 c/15)"],
    [0.1, 1.8, "Q188 (Ø6 c/15)"],
    [0.12, 2.16, "Q335 (Ø8 c/15)"],
    [0.18, 3.24, "Q335 (Ø8 c/15)"],
    [0.2, 3.6, "Q524 (Ø10 c/15)"],
    [0.28, 5.04, "Q524 (Ø10 c/15)"],
    [0.3, 5.4, "Especial (>Q524)"],
  ])("capa de %f m -> %f cm²/m -> %s", (t, area, nombre) => {
    cerca(malla(t).minMeshArea, area, 1e-9);
    expect(malla(t).suggestedMesh).toBe(nombre);
  });

  it("sin capa no hay malla", () => {
    const r = calculateSlab(sinCapa()).composite;
    expect(r.minMeshArea).toBe(0);
    expect(r.suggestedMesh).toBe("");
  });
});

describe("diagramas", () => {
  const r = calculateSlab(DEFAULT_INPUTS);
  it("momento nulo en los apoyos y máximo wL²/8 en el centro; cortante antisimétrico", () => {
    expect(r.chartData).toHaveLength(41);
    expect(r.chartData[0].moment).toBe(0);
    expect(r.chartData[40].moment).toBe(0);
    cerca(r.chartData[20].moment, r.forces.momentUltimate, 1e-4);
    cerca(r.chartData[0].shear, -r.chartData[40].shear, 1e-4);
    expect(Math.max(...r.chartData.map((p) => p.moment))).toBe(r.chartData[20].moment);
  });
});

describe("robustez", () => {
  it("una loseta inexistente devuelve un resultado vacío en vez de fallar", () => {
    const r = calculateSlab(con({ selection: { type: "XX99", series: 9 } }));
    expect(r.slabProperties).toBeUndefined();
    expect(r.checks).toEqual([]);
    expect(r.forces.momentUltimate).toBe(0);
    // una loseta que la línea no fabrica: SHAP 120 no tiene LH10
    expect(calculateSlab(con({ selection: { line: "SHAP 120", type: "LH10", series: 1 } })).slabProperties).toBeUndefined();
  });

  it("todas las losetas de las tres líneas dan números finitos con y sin capa, de 1 a 9 m", () => {
    const finito = (x: unknown): boolean =>
      typeof x === "number" ? Number.isFinite(x) : Array.isArray(x) ? x.every(finito)
        : x && typeof x === "object" ? Object.values(x).every(finito) : true;
    for (const marca of SHAP_LINES) {
      for (const s of catalogForLine(marca)) {
        for (const span of [1, 2.5, 4.5, 7, 9]) {
          for (const hasTopping of [true, false]) {
            const r = calculateSlab(con({ selection: { line: marca, type: s.type, series: s.series }, geometry: { span, hasTopping } }));
            expect(finito(r), `${marca} ${s.type}/${s.series} L=${span} capa=${hasTopping}`).toBe(true);
          }
        }
      }
    }
  });

  it("más luz o más carga nunca mejoran el resultado: el momento de cálculo es monótono", () => {
    const mu = (span: number, live: number) => calculateSlab(con({ geometry: { span }, loads: { liveLoad: live } })).forces.momentUltimate;
    expect(mu(3, 200)).toBeLessThan(mu(4, 200));
    expect(mu(4, 200)).toBeLessThan(mu(4, 400));
  });

  it("coherencia de cada verificación: pasa si y solo si el valor no supera el límite (las condicionadas a la capa aparte)", () => {
    for (const span of [2, 4.5, 6, 8]) {
      for (const live of [100, 300, 800]) {
        const r = calculateSlab(con({ geometry: { span }, loads: { liveLoad: live } }));
        for (const c of r.checks) {
          if (c.label.startsWith("Flexión") || c.label.startsWith("Corte Vertical")) expect(c.passed).toBe(c.value <= c.limit);
        }
      }
    }
  });

  describe("verificación de servicio contra el Madm del catálogo", () => {
    const servicio = (r: ReturnType<typeof calculateSlab>) => r.checks.find((c) => c.label.startsWith("Servicio"))!;

    it("sin capa compara (peso + sobrecarga)·L²/8 con el Madm de la ficha", () => {
      const r = calculateSlab(sinCapa({ loads: { deadLoad: 0, liveLoad: 300 } }));
      const c = servicio(r);
      cerca(c.value, ((BASE.weight + 300) * L * L) / 8, 1e-9);
      cerca(c.limit, BASE.madm, 1e-9);
      expect(c.passed).toBe(true);
    });

    it("falla apenas se supera el Madm aunque la flexión mayorada todavía pase", () => {
      // LH12-2 (Madm 1424, peso 180) con q = 100 y 6,40 m: M de servicio = 280·6,5²/8 = 1479 > 1424, pero
      // Mu = 376·6,5²/8 = 1986 < φ·1,6·Madm = 2051. Con φ = 0,9 esa ventana existe solo si q < 1,5·peso propio.
      const r = calculateSlab(sinCapa({ geometry: { span: 6.4 }, loads: { deadLoad: 0, liveLoad: 100 } }));
      expect(servicio(r).passed).toBe(false);
      expect(servicio(r).info).toMatch(/Madm/);
      expect(r.checks.find((x) => x.label.startsWith("Flexión"))!.passed).toBe(true);
    });

    it("con la luz máxima de la ficha da el Madm y pasa; 5 cm más ya no", () => {
      const justo = calculateSlab(sinCapa({ geometry: { span: 5.38 }, loads: { deadLoad: 0, liveLoad: 200 } }));
      expect(servicio(justo).value / servicio(justo).limit).toBeGreaterThan(0.99);
      expect(servicio(calculateSlab(sinCapa({ geometry: { span: 5.43 }, loads: { deadLoad: 0, liveLoad: 200 } }))).passed).toBe(false);
    });

    it("con capa de compresión en SHAP 60/120 no se aplica (N/A) porque la ficha no trae el Madm compuesto", () => {
      const c = servicio(calculateSlab(con({ geometry: { span: 8 } })));
      expect(c.passed).toBe(true);
      expect(c.info).toMatch(/N\/A/);
    });
  });
});

describe("verificaciones estimadas", () => {
  it("el corte vertical y la flecha se marcan como estimados; la flexión no", () => {
    const r = calculateSlab(DEFAULT_INPUTS);
    const marcadas = r.checks.filter((c) => c.estimated).map((c) => c.label);
    expect(marcadas).toEqual(["Corte Vertical (Vu vs φVn)", "Flecha Activa"]);
    expect(r.checks.find((c) => c.label.startsWith("Flexión"))!.estimated).toBeUndefined();
  });
});
