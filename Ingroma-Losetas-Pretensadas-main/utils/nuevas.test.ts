import { describe, expect, it } from "vitest";
import { chooseBars, designCantilever, shapCantileverLimit, barsLabel } from "./cantilever";
import { calculateSlab } from "./calculations";
import { calculateSteelDeck, DEFAULT_STEEL_DECK, DEFAULT_VIBRATION, SteelDeckInputs } from "./steelDeck";
import { DEFAULT_SEARCH, axisSpan, deckCandidates, rankCandidates, searchAll, shapCandidates } from "./optimizer";
import { EMPTY_CASE, EMPTY_PROJECT, normalizeCase } from "./projectFile";
import { fmt, leerEnRango } from "./format";
import { RANGO } from "./limites";
import { DEFAULT_TAKEOFF_SETTINGS, deckTakeoff, shapTakeoff, totalQty, totalUnit, withWaste } from "./takeoff";
import { DEFAULT_INPUTS, SHAP_CATALOG } from "../constants";
import type { InputState } from "../types";

// Valores esperados calculados a mano. Unidades: kg, cm, m.
const MPA = 1 / 0.0980665;
const cerca = (a: number, b: number, tol = 1e-9) => expect(Math.abs(a - b)).toBeLessThanOrEqual(tol * Math.max(1, Math.abs(b)));

describe("formato de la memoria (es-AR)", () => {
  it("coma decimal y punto de miles", () => {
    expect(fmt(24422.2, 1)).toBe("24.422,2");
    expect(fmt(0.6944, 3)).toBe("0,694");
    expect(fmt(5)).toBe("5");
    expect(fmt(NaN)).toBe("—");
  });
});

describe("voladizos: armadura superior y corte", () => {
  const p = { length: 1.2, edgeLoad: 100, wDead: 450, wLive: 200, hTotal: 17, bComp: 100, fcComp: 30, webWidth: 22, fcShear: 30 };
  const r = designCantilever(p);

  it("1,2·D + 1,6·L con P como permanente; 1,4·D si es mayor", () => {
    cerca(r.MD, (450 * 1.44) / 2 + 100 * 1.2);
    cerca(r.ML, (200 * 1.44) / 2);
    cerca(r.Mu, 1.2 * 444 + 1.6 * 144);
    cerca(r.Vu, 1.2 * 640 + 1.6 * 240);
    const solo = designCantilever({ ...p, wLive: 0 });
    cerca(solo.Mu, 1.4 * 444);
    cerca(solo.Vu, 1.4 * 640);
  });

  it("As de la ecuación cuadrática cumple Mu = φ·As·fy·(d − a/2); se toma el mínimo 0,0018·b·h si es mayor", () => {
    const fy = 420 * MPA, fc = 30 * MPA, d = 17 - 3;
    const a = (r.AsReq * fy) / (0.85 * fc * 100);
    cerca((0.9 * r.AsReq * fy * (d - a / 2)) / 100, r.Mu, 1e-9);
    cerca(r.AsMin, 0.0018 * 100 * 17);
    expect(r.AsDesign).toBe(Math.max(r.AsReq, r.AsMin));
    expect(r.bars!.area).toBeGreaterThanOrEqual(r.AsDesign);
    expect(r.phiMn).toBeGreaterThanOrEqual(r.Mu);
  });

  it("φVc sin estribos (Tabla 22.5.5.1): 0,66·λs·ρw^⅓·√f'c·bw·d, con λs = 1 hasta 25 cm de altura útil", () => {
    cerca(r.phiVc, 0.75 * 0.66 * Math.cbrt(r.bars!.area / (22 * 14)) * Math.sqrt(30) * MPA * 22 * 14);
    expect(r.lambdaS).toBe(1);
    cerca(designCantilever({ ...p, hTotal: 38 }).lambdaS, Math.sqrt(2 / (1 + 0.004 * 350)));
  });

  it("espesor mínimo sin calcular la flecha: Lv/10 (Tabla 7.3.1.1)", () => {
    cerca(r.hMin, 12);
    const chk = (length: number) => calculateSlab({ ...DEFAULT_INPUTS, cantilever: { length, edgeLoad: 0 } })!.checks.find((c) => c.label.startsWith("Voladizo: espesor"))!;
    expect(chk(1.7).passed).toBe(true); // 17 cm de losa con capa
    expect(chk(1.75)).toMatchObject({ passed: false, info: "Aumentar el espesor o calcular la flecha aparte" });
  });

  it("barras: la de menor área por metro que cubre As, con separación de 10 a 25 cm", () => {
    expect(chooseBars(2.5)).toMatchObject({ d: 8, s: 20 }); // 2,515 cm²/m
    expect(chooseBars(3.06)).toMatchObject({ d: 10, s: 25 }); // 3,14
    expect(barsLabel(chooseBars(1.3))).toBe("Ø6 c/20 cm"); // 1,415
    expect(chooseBars(20)).toBeUndefined(); // más que Ø12 c/10
  });

  it("si la sección no alcanza lo dice en vez de dar una armadura", () => {
    const x = designCantilever({ ...p, length: 6, edgeLoad: 2000, hTotal: 8 });
    expect(x.sectionOk).toBe(false);
    expect(x.bars).toBeUndefined();
  });

  it("límites de la ficha SHAP", () => {
    expect(shapCantileverLimit("SHAP30", 9.5, 2)).toBe(1.2);
    expect(shapCantileverLimit("LH12", 12, 2)).toBe(1.4);
    expect(shapCantileverLimit("LH24", 24, 3)).toBe(1.0);
    expect(shapCantileverLimit("LH30", 30, 1)).toBe(1.0);
    expect(shapCantileverLimit("LH12", 12, 4)).toBe(0.4);
    expect(shapCantileverLimit("LH12", 12, 3)).toBeUndefined(); // la ficha no lo da: consultar
  });

  it("losa SHAP: con capa verifica largo, flexión, corte y espesor; sin capa falla porque la ficha exige capa", () => {
    const con = calculateSlab({ ...DEFAULT_INPUTS, cantilever: { length: 1.2, edgeLoad: 100 } })!;
    const v = con.checks.filter((c) => c.label.startsWith("Voladizo"));
    expect(v.map((c) => c.label)).toEqual([
      "Voladizo: longitud (ficha SHAP)", "Voladizo: flexión negativa (Mu vs φMn)", "Voladizo: corte en el empotramiento (Vu vs φVc)",
      "Voladizo: espesor mínimo sin calcular la flecha (Lv/10)",
    ]);
    expect(v.every((c) => c.passed)).toBe(true);
    // carga muerta de la losa (pp + capa + adicional) = 180 + 120 + 150; viva 200
    expect(con.cantilever!.design!.wDead).toBe(450);
    const sin = calculateSlab({ ...DEFAULT_INPUTS, geometry: { ...DEFAULT_INPUTS.geometry, hasTopping: false }, cantilever: { length: 1.2, edgeLoad: 100 } })!;
    expect(sin.checks.find((c) => c.label.startsWith("Voladizo: longitud"))!.info).toMatch(/capa/);
    expect(sin.cantilever!.design).toBeUndefined();
    const largo = calculateSlab({ ...DEFAULT_INPUTS, cantilever: { length: 1.5, edgeLoad: 100 } })!;
    expect(largo.checks.find((c) => c.label.startsWith("Voladizo: longitud"))!.passed).toBe(false);
  });

  it("steel deck: compresión y corte en los nervios, con su ancho medio", () => {
    const r = calculateSteelDeck({ ...DEFAULT_STEEL_DECK, cantilever: { length: 1.2, edgeLoad: 100 } });
    const d = r.cantilever!.design;
    cerca(d.b, r.deflection.ribRatio * 100);
    cerca(d.d, 12.5 - 3);
    cerca(d.bw, r.deflection.ribRatio * 100);
    cerca(d.wDead, r.systemWeight + 150);
    expect(r.checks.filter((c) => c.label.startsWith("Voladizo")).every((c) => c.passed)).toBe(true);
    expect(r.warnings.join(" ")).toMatch(/apuntalar/);
  });
});

describe("vibraciones por caminata (AISC DG11)", () => {
  const base: SteelDeckInputs = { ...DEFAULT_STEEL_DECK, span: 2.5, vibration: { ...DEFAULT_VIBRATION, beamSpan: 7, floorWidth: 15 } };

  it("paño de losa: fn = 0,18·√(g/Δ) con E = 1,35·Ec y ap/g = P0·e^(−0,35·fn)/(β·W)", () => {
    const r = calculateSteelDeck(base);
    const v = r.vibration!;
    const w = r.systemWeight + 150 + 50;
    expect(v.weight).toBeCloseTo(w, 9);
    const Ec = 4700 * Math.sqrt(21) * MPA;
    cerca(v.slab.delta, (5 * (w / 100) * 250 ** 4) / (384 * 1.35 * Ec * v.IuDyn));
    cerca(v.fn, 0.18 * Math.sqrt(980.665 / v.slab.delta));
    // B = 2·(Ds/Dj)^¼·L, Ds = (5 + 3,75)³/12
    cerca(v.Ds, 8.75 ** 3 / 12);
    cerca(v.slab.B, Math.min(2 * (v.Ds / (v.IuDyn / 100)) ** 0.25 * 2.5, (2 / 3) * 7));
    cerca(v.W, w * v.slab.B * 2.5);
    cerca(v.ratio, ((0.29 / 0.00980665) * Math.exp(-0.35 * v.fn)) / (0.03 * v.W));
    expect(r.warnings.join(" ")).toMatch(/solo el paño de losa/);
  });

  it("con la viga: Δ total = Δj + Δg y W ponderado por las flechas", () => {
    const r = calculateSteelDeck({ ...base, vibration: { ...base.vibration!, beamInertia: 25000 } });
    const v = r.vibration!;
    const Es = 200000 * MPA;
    cerca(v.beam!.delta, (5 * ((v.weight * 2.5) / 100) * 700 ** 4) / (384 * Es * 25000));
    cerca(v.deltaTotal, v.slab.delta + v.beam!.delta);
    cerca(v.W, (v.slab.delta * v.slab.W + v.beam!.delta * v.beam!.W) / v.deltaTotal);
    expect(v.beam!.B).toBeLessThanOrEqual(10 + 1e-9); // ⅔ de 15 m
    expect(v.fn).toBeLessThan(v.slab.fn);
  });

  it("vigas más rígidas o más amortiguamiento bajan la aceleración; el límite depende del uso", () => {
    const acc = (I: number, beta = 0.03) => calculateSteelDeck({ ...base, vibration: { ...base.vibration!, beamInertia: I, damping: beta } }).vibration!.ratio;
    expect(acc(40000)).toBeLessThan(acc(15000));
    expect(acc(15000, 0.05)).toBeLessThan(acc(15000, 0.02));
    const ofi = calculateSteelDeck({ ...base, vibration: { ...base.vibration!, beamInertia: 15000 } });
    const com = calculateSteelDeck({ ...base, vibration: { ...base.vibration!, beamInertia: 15000, occupancy: "comercio" } });
    expect(ofi.vibration!.limit).toBe(0.005);
    expect(com.vibration!.limit).toBe(0.015);
    const chk = (r: typeof ofi) => r.checks.find((c) => c.label.startsWith("Vibraciones"))!;
    expect(chk(ofi).passed).toBe(ofi.vibration!.ratio <= 0.005);
    expect(chk(com).passed).toBe(true);
  });

  it("sin el toggle no se verifica", () => {
    expect(calculateSteelDeck(DEFAULT_STEEL_DECK).vibration).toBeUndefined();
  });
});

describe("buscador y comparación", () => {
  const all = searchAll(DEFAULT_SEARCH);

  it("prueba todas las losas SHAP con y sin capa y todas las combinaciones tabuladas de steel deck", () => {
    expect(all.shap).toHaveLength((3 + 21 + 13) * 2); // SHAP 30, 60 y 120
    expect(all.deck).toHaveLength(3 * (6 + 5)); // sin conectores 6 espesores, con conectores 5
  });

  it("primero las que verifican, de la más liviana a la más pesada; la mejor de cada sistema verifica", () => {
    for (const list of [all.shap, all.deck]) {
      const ok = list.filter((c) => c.passed);
      expect(list.slice(0, ok.length).every((c) => c.passed)).toBe(true);
      ok.slice(1).forEach((c, i) => expect(c.weight).toBeGreaterThanOrEqual(ok[i].weight));
    }
    expect(all.shap[0].passed).toBe(true);
    expect(all.deck[0].passed).toBe(true);
  });

  it("cada opción reproduce el cálculo de su pestaña; steel deck entre ejes = luz libre + ancho de apoyo", () => {
    const c = all.shap[0];
    const direct = calculateSlab(c.slabInputs!)!;
    expect(direct.checks.every((x) => x.passed)).toBe(true);
    expect(c.slabInputs!.geometry.span).toBe(DEFAULT_SEARCH.clearSpan);
    const d = all.deck[0];
    expect(d.deckInputs!.span).toBeCloseTo(axisSpan(DEFAULT_SEARCH), 9);
    expect(calculateSteelDeck(d.deckInputs!).checks.every((x) => x.passed)).toBe(true);
    cerca(d.reaction, (d.weight + 150 + 300) * axisSpan(DEFAULT_SEARCH));
  });

  it("si con capa la loseta no aguanta el hormigonado, la ofrece apuntalada", () => {
    const c = shapCandidates({ ...DEFAULT_SEARCH, clearSpan: 4.9, liveLoad: 200 }).find((x) => x.shoring === "1 línea")!;
    expect(c.passed).toBe(true);
    expect(c.slabInputs!.geometry.shored).toBe(true);
    const sola = { ...c.slabInputs!, geometry: { ...c.slabInputs!.geometry, shored: false } };
    expect(calculateSlab(sola)!.checks.every((x) => x.passed)).toBe(false);
  });

  it("más carga nunca agrega opciones que verifiquen", () => {
    const pasa = (live: number) => {
      const s = { ...DEFAULT_SEARCH, liveLoad: live };
      return [...shapCandidates(s), ...deckCandidates(s)].filter((c) => c.passed).length;
    };
    expect(pasa(600)).toBeLessThanOrEqual(pasa(300));
    expect(pasa(300)).toBeLessThanOrEqual(pasa(150));
  });

  it("si nada verifica, ordena por relación de uso", () => {
    const r = rankCandidates(deckCandidates({ ...DEFAULT_SEARCH, clearSpan: 6 }));
    expect(r.every((c) => !c.passed)).toBe(true);
    r.slice(1).forEach((c, i) => expect(c.ratio).toBeGreaterThanOrEqual(r[i].ratio));
  });
});

describe("casos guardados", () => {
  const state = {
    system: "steeldeck" as const,
    project: { ...EMPTY_PROJECT, obra: "Edificio Mitre 1234", profesional: "Ing. X", matricula: "123" },
    losetas: { ...DEFAULT_INPUTS, selection: { line: "SHAP 120", type: "LH20", series: 3 }, cantilever: { length: 1, edgeLoad: 50 } },
    steelDeck: { ...DEFAULT_STEEL_DECK, gauge: 18 as const, topping: 80, vibration: { ...DEFAULT_VIBRATION, beamInertia: 20000 } },
    search: { ...DEFAULT_SEARCH, clearSpan: 5.2 },
    takeoff: { area: 320, waste: 5, edgeLength: 24, currency: "US$", usdRate: 0, showUsd: false, prices: { "hormigon:H25": 120, "malla": 2.5 } },
  };

  it("guardar y abrir devuelve el mismo estado", () => {
    expect(normalizeCase(JSON.parse(JSON.stringify(state)))).toEqual(state);
    expect(normalizeCase(null)).toEqual(EMPTY_CASE);
  });

  it("los campos que faltan o tienen tipo incorrecto toman el valor por defecto", () => {
    const s = normalizeCase({
      system: "losetas",
      losetas: { geometry: { span: 6 }, loads: { liveLoad: "mucho" } },
      steelDeck: { gauge: 19, spans: 7, topping: 70 },
    });
    expect(s.losetas.geometry.span).toBe(6);
    expect(s.losetas.loads.liveLoad).toBe(DEFAULT_INPUTS.loads.liveLoad);
    expect(s.losetas.selection).toEqual(DEFAULT_INPUTS.selection);
    expect(s.losetas.cantilever).toBeUndefined();
    expect(s.steelDeck.gauge).toBe(DEFAULT_STEEL_DECK.gauge);
    expect(s.steelDeck.spans).toBe(DEFAULT_STEEL_DECK.spans);
    expect(s.steelDeck.topping).toBe(DEFAULT_STEEL_DECK.topping);
    expect(s.project).toEqual(EMPTY_PROJECT);
    expect(s.takeoff).toEqual(DEFAULT_TAKEOFF_SETTINGS); // casos guardados antes de tener superficie y desperdicio
    expect(calculateSteelDeck(s.steelDeck).valid).toBe(true);
  });
});

it("el catálogo no cambió con las funciones nuevas", () => {
  expect(SHAP_CATALOG).toHaveLength(24);
});

it("valores que el cálculo no admite vuelven al valor por defecto", () => {
  const s = normalizeCase({
    losetas: { selection: { line: "SHAP 120", type: "LH10", series: 1 }, geometry: { span: 1e9, toppingThickness: -1 }, materials: { concreteGrade: 17 }, cantilever: { length: 0, edgeLoad: 50 } },
    steelDeck: { span: 0, deadLoad: -5, concreteGrade: 40, vibration: { occupancy: "baile", damping: 0, beamSpan: 0, liveLoad: 40 } },
    search: { clearSpan: null, toppingGrade: 1, deckSpans: 9, liveLoad: 250 },
    takeoff: { area: -3, waste: 500, prices: { malla: 5 } },
  });
  expect(s.losetas).toEqual({ ...DEFAULT_INPUTS, cantilever: { length: 1, edgeLoad: 50 } }); // SHAP 120 no fabrica LH10
  expect(s.steelDeck).toEqual({ ...DEFAULT_STEEL_DECK, vibration: { ...DEFAULT_VIBRATION, liveLoad: 40 } });
  expect(s.search).toEqual({ ...DEFAULT_SEARCH, liveLoad: 250 });
  expect(s.takeoff).toEqual({ ...DEFAULT_TAKEOFF_SETTINGS, prices: { malla: 5 } });
});

it("lo que se escribe en un campo: coma o punto, miles si entran en el rango y nada a medio escribir", () => {
  expect(leerEnRango("4,5", RANGO.luz)).toBe(4.5);
  expect(leerEnRango("4.5", RANGO.luz)).toBe(4.5);
  expect(leerEnRango("1.250", RANGO.carga)).toBe(1250);
  expect(leerEnRango("1.250", RANGO.luz)).toBe(1.25);
  for (const t of ["", " ", "-3", "abc", "4,5 m", "45", "1e3", ","]) expect(leerEnRango(t, RANGO.luz), t).toBeUndefined();
  expect(leerEnRango("0", RANGO.carga)).toBe(0);
});

describe("cómputo de materiales por m²", () => {
  const item = (list: { item: string; qty: number }[], txt: string) => list.find((x) => x.item.includes(txt))!;

  it("losa SHAP (caso por defecto: SHAP 60 LH-12-2 con capa de 5 cm)", () => {
    const t = shapTakeoff(DEFAULT_INPUTS, calculateSlab(DEFAULT_INPUTS)!);
    expect(item(t.perM2, "Losa hueca").qty).toBe(1);
    cerca(item(t.perM2, "Mortero").qty, 6.1 / 0.6); // 6,1 l por metro de junta, una junta cada 0,60 m
    cerca(item(t.perM2, "capa de compresión").qty, 0.05);
    cerca(item(t.perM2, "Malla Q131").qty, 2 * 1.31 * 0.785); // 2,06 kg/m², como el manual Alcor
    cerca(t.concreteInSitu, 0.05 + 6.1 / 0.6 / 1000);
    cerca(t.steelInSitu, 2 * 1.31 * 0.785);
    expect(t.perEdge).toEqual([]);
  });

  it("SHAP 120 tiene la mitad de juntas por m²; sin capa no hay hormigón de capa ni malla", () => {
    const i: InputState = { ...DEFAULT_INPUTS, selection: { line: "SHAP 120", type: "LH12", series: 2 }, geometry: { ...DEFAULT_INPUTS.geometry, hasTopping: false } };
    const t = shapTakeoff(i, calculateSlab(i)!);
    cerca(item(t.perM2, "Mortero").qty, 6.1 / 1.2);
    expect(t.perM2.some((x) => x.item.includes("Malla"))).toBe(false);
    expect(t.steelInSitu).toBe(0);
  });

  it("steel deck (caso por defecto: cal. 22, 125 mm, apoyos cada 2,50 m)", () => {
    const t = deckTakeoff(DEFAULT_STEEL_DECK, calculateSteelDeck(DEFAULT_STEEL_DECK))!;
    cerca(item(t.perM2, "Acero de la placa").qty, 8.3);
    cerca(item(t.perM2, "Hormigón").qty, 0.088);
    cerca(item(t.perM2, "Malla").qty, 2.06);
    cerca(item(t.perM2, "Fijaciones").qty, 3 / 0.85 / 2.5); // 3 valles por placa de 850 mm, una viga cada 2,50 m
    cerca(item(t.perM2, "costura").qty, 1 / 0.85 / 0.35);
    expect(t.perM2.some((x) => x.item.includes("Conectores"))).toBe(false);
    cerca(t.steelInSitu, 8.3 + 2.06);
  });

  it("steel deck con conectores, puntales y voladizo", () => {
    const i: SteelDeckInputs = { ...DEFAULT_STEEL_DECK, connectors: true, topping: 55, spans: 1, span: 3, cantilever: { length: 1.2, edgeLoad: 100 } };
    const r = calculateSteelDeck(i);
    const t = deckTakeoff(i, r)!;
    cerca(item(t.perM2, "Conectores").qty, 3 / 0.85 / 3);
    cerca(item(t.perM2, "puntales").qty, r.unshored.shoreLines / 3);
    const bars = r.cantilever!.design.bars!;
    const w = { 6: 0.222, 8: 0.395, 10: 0.617, 12: 0.888 }[bars.d as 6 | 8 | 10 | 12];
    cerca(t.perEdge[0].qty, (100 / bars.s) * (2 * 1.2 + (40 * bars.d) / 1000) * w);
  });

  it("el buscador informa hormigón y acero en obra de cada opción", () => {
    const c = searchAll(DEFAULT_SEARCH).deck[0];
    const t = deckTakeoff(c.deckInputs!, calculateSteelDeck(c.deckInputs!))!;
    cerca(c.concreteInSitu, t.concreteInSitu);
    cerca(c.steelInSitu, t.steelInSitu);
  });
});

describe("cómputo: desperdicio y totales de obra", () => {
  const t = deckTakeoff(DEFAULT_STEEL_DECK, calculateSteelDeck(DEFAULT_STEEL_DECK))!;
  const it_ = (txt: string) => t.perM2.find((x) => x.item.includes(txt))!;

  it("el desperdicio se aplica al hormigón, mallas y fijaciones, no a la placa (hecha a medida)", () => {
    cerca(withWaste(it_("Hormigón"), 5), 0.088 * 1.05);
    cerca(withWaste(it_("Malla"), 5), 2.06 * 1.05);
    cerca(withWaste(it_("Fijaciones"), 10), (3 / 0.85 / 2.5) * 1.1);
    expect(withWaste(it_("Placa colaborante"), 5)).toBe(1);
    expect(withWaste(it_("Acero de la placa"), 5)).toBe(8.3);
    const shap = shapTakeoff(DEFAULT_INPUTS, calculateSlab(DEFAULT_INPUTS)!);
    expect(withWaste(shap.perM2[0], 5)).toBe(1); // la losa SHAP se fabrica a medida
  });

  it("total = por m² con desperdicio × superficie, con la unidad de obra", () => {
    cerca(totalQty(it_("Hormigón"), 5, 320), 0.088 * 1.05 * 320);
    expect(totalUnit("m³/m²")).toBe("m³");
    expect(totalUnit("l/m²")).toBe("l");
    expect(totalUnit("u/m²")).toBe("u");
    expect(totalUnit("kg/m")).toBe("kg");
    cerca(totalQty(it_("Placa colaborante"), 5, 320), 320);
  });
});
