import { VerificationCheck } from "../types";
import {
  CONCRETE_BY_TOPPING, DECK, DECK_SECTIONS, DeckSection, Gauge, LOAD_NO_CONNECTORS, LOAD_SPANS,
  LOAD_WITH_CONNECTORS, SpanCount, UNSHORED_LENGTH, UNSHORED_TOPPINGS,
} from "../steelDeck/alcor75";
import { MPA_TO_KGCM2 } from "../constants";
import { CantileverDesign, CantileverInputs, cantileverChecks, designCantilever } from "./cantilever";
import { combinacionUltima, nombreCombinacion } from "./combinaciones";
import { fmt } from "./format";

// Verificación de la placa colaborante Alcor 75.
//
// La verificación que decide es la del fabricante: sobrecarga admisible de las Tablas N° 2 y 3 (losa simplemente apoyada,
// H21) y longitud sin apuntalar de la Tabla N° 1. Esas tablas salen del Manual SDI con ensayos de adherencia (shear bond,
// constantes m-k) que el manual no publica, así que no se pueden recalcular.
// Para la memoria se agregan verificaciones teóricas independientes con los datos publicados de la placa (As, Ix, Sx,
// volumen de hormigón): flexión de la sección compuesta, corte vertical del hormigón y flecha con la inercia fisurada.
// Corte: del lado seguro respecto del SDI (sin aporte de las almas). Flecha: inercia de cálculo del SDI.
//
// Unidades: kg, cm y m; tensiones en kg/cm² salvo donde dice MPa.

const ES_MPA = 200000; // módulo de elasticidad del acero
const EPS_CU = 0.003; // deformación última del hormigón (CIRSOC 201)
const GRAVITY = 980.665; // cm/s²

export interface SteelDeckInputs {
  gauge: Gauge;
  topping: number; // mm de hormigón sobre la cresta
  connectors: boolean; // conectores de corte Ø 3/4" en cada valle (Tabla N° 3)
  span: number; // m, separación entre ejes de apoyos
  spans: SpanCount; // tramos continuos de cada placa durante el hormigonado (1, 2 o 3 o más)
  concreteGrade: number; // MPa, H21 como mínimo
  deadLoad: number; // kg/m², muerta adicional (contrapiso, solado, cielorraso)
  liveLoad: number; // kg/m², sobrecarga de uso
  pointLoads: boolean; // hay cargas puntuales: carga uniforme equivalente amplificada un 30 %
  cantilever?: CantileverInputs; // voladizo en un extremo (opcional)
  vibration?: VibrationInputs; // verificación de vibraciones por caminata (opcional)
}

// AISC Design Guide 11 (2.ª ed.), vibraciones por caminata: ap/g = P0·e^(−0,35·fn)/(β·W) ≤ a0/g.
export type Occupancy = "oficina" | "comercio" | "exterior";
export const OCCUPANCY_LIMITS: Record<Occupancy, { label: string; limit: number }> = {
  oficina: { label: "Oficinas, viviendas, aulas, culto", limit: 0.005 },
  comercio: { label: "Comercios, centros comerciales", limit: 0.015 },
  exterior: { label: "Pasarelas exteriores", limit: 0.05 },
};
export const DAMPING: [number, string][] = [
  [0.02, "sin tabiques ni cielorraso, poco mobiliario"],
  [0.03, "mobiliario y cielorraso"],
  [0.05, "tabiques a toda altura"],
];
export interface VibrationInputs {
  occupancy: Occupancy;
  damping: number; // β, uno de DAMPING
  liveLoad: number; // kg/m², sobrecarga realmente presente (DG11: ≈ 50 oficinas, ≈ 30 viviendas)
  beamSpan: number; // m, luz de las vigas que reciben la placa (= ancho del paño de losa)
  beamInertia: number; // cm⁴, inercia de la viga (compuesta, transformada); 0 = solo el paño de losa
  floorWidth: number; // m, ancho del piso perpendicular a las vigas (limita el ancho efectivo de la viga)
}
export const DEFAULT_VIBRATION: VibrationInputs = { occupancy: "oficina", damping: 0.03, liveLoad: 50, beamSpan: 6, beamInertia: 0, floorWidth: 12 };
const P0_KG = 0.29 / 0.00980665; // 0,29 kN (65 lb), valor de la guía para entrepisos

interface VibrationResult {
  weight: number; // kg/m², peso para vibraciones (pp + muerta adicional + sobrecarga presente)
  EcDyn: number; nDyn: number; IuDyn: number; // kg/cm², –, cm⁴/m
  de: number; Ds: number; // cm, cm⁴/cm (rigidez transversal de la losa)
  slab: { delta: number; fn: number; D: number; B: number; W: number }; // paño de losa: cm, Hz, cm⁴/cm, m, kg
  beam?: { delta: number; fn: number; D: number; B: number; W: number }; // paño de viga
  deltaTotal: number; fn: number; W: number; // modo combinado: cm, Hz, kg
  ratio: number; limit: number; // ap/g y a0/g
}

export const DEFAULT_STEEL_DECK: SteelDeckInputs = {
  gauge: 22,
  topping: 50,
  connectors: false,
  span: 2.5,
  spans: 3,
  concreteGrade: 21,
  deadLoad: 150,
  liveLoad: 300,
  pointLoads: false,
};

interface TableLookup {
  value: number; // kg/m², sobrecarga admisible interpolada
  spanLo: number; spanHi: number; qLo: number; qHi: number; // los dos puntos de la tabla que se usaron
  outOfRange: boolean; // luz mayor que la última de la tabla (5,00 m)
  belowRange: boolean; // luz menor que la primera (1,80 m): se toma el valor de 1,80 m, del lado seguro
}

export interface SteelDeckResult {
  valid: boolean;
  error?: string;
  section: DeckSection;
  totalThickness: number; // mm
  concrete: { volume: number; weight: number }; // m³/m², kg/m²
  systemWeight: number; // kg/m², placa + hormigón (manual, punto 3)
  loadFactor: number; // 1,3 con cargas puntuales
  superimposed: number; // kg/m², (muerta adicional + sobrecarga)·factor: lo que se compara con la tabla
  table: TableLookup & { name: string };
  unshored: {
    maxLength: number; // m, Tabla N° 1 para los tramos de montaje
    interpolated: boolean; // 60 mm no está en la Tabla N° 1: se interpola entre 55 y 80 mm
    required: boolean;
    shoreLines: number; // líneas de puntales por tramo
    subSpan: number; // m, luz entre puntales
    subSpanMax: number; // m, longitud admisible con la continuidad que dan los puntales
  };
  flexure: {
    wu: number; Mu: number; combination: string; // kg/m, kgm/m, combinación que gobierna
    T: number; a: number; c: number; d: number; yBot: number; // kg, cm
    Mn: number; phiMn: number; phi: number; // kgm/m
    fullYield: boolean; // la placa fluye entera (fibra superior de la chapa con ε >= εy)
    blockInTopping: boolean;
  };
  shear: { Ac: number; Vc: number; phiVn: number; Vu: number; phi: number }; // cm², kg/m
  deflection: {
    Ec: number; n: number; // kg/cm²
    ribRatio: number; // ancho medio de nervio / paso (Wr/Cs), del volumen de hormigón del manual
    ycc: number; Ic: number; // fisurada: cm, cm⁴/m
    yccU: number; Iu: number; // no fisurada: cm, cm⁴/m
    Id: number; // (Iu + Ic)/2
    delta: number; limit: number; naInTopping: boolean; // cm
  };
  reactions: { interior: number; edge: number; service: number }; // kg/m de viga en servicio, tramos simples; service: kg/m² totales
  cantilever?: { inputs: CantileverInputs; design: CantileverDesign };
  vibration?: VibrationResult;
  checks: VerificationCheck[];
  warnings: string[];
}

// Interpolación lineal en la tabla de sobrecargas: los valores bajan con la luz entre puntos de 0,20 m.
export const lookupLoadTable = (row: number[], span: number): TableLookup => {
  const first = LOAD_SPANS[0], last = LOAD_SPANS[LOAD_SPANS.length - 1];
  if (span <= first) {
    return { value: row[0], spanLo: first, spanHi: first, qLo: row[0], qHi: row[0], outOfRange: false, belowRange: span < first };
  }
  if (span > last + 1e-9) {
    return { value: 0, spanLo: last, spanHi: last, qLo: row[row.length - 1], qHi: row[row.length - 1], outOfRange: true, belowRange: false };
  }
  let i = 0;
  while (i < LOAD_SPANS.length - 2 && span > LOAD_SPANS[i + 1] + 1e-9) i++;
  const [s0, s1, q0, q1] = [LOAD_SPANS[i], LOAD_SPANS[i + 1], row[i], row[i + 1]];
  const value = q0 + ((q1 - q0) * (span - s0)) / (s1 - s0);
  return { value, spanLo: s0, spanHi: s1, qLo: q0, qHi: q1, outOfRange: false, belowRange: false };
};

// Tabla N° 1 para un espesor de hormigón; 60 mm (losa de 135) no está tabulado y se interpola entre 55 y 80 mm.
export const unshoredLength = (gauge: Gauge, topping: number, spans: SpanCount): { value: number; interpolated: boolean } => {
  const row = UNSHORED_LENGTH[gauge][spans];
  const i = UNSHORED_TOPPINGS.indexOf(topping);
  if (i >= 0) return { value: row[i], interpolated: false };
  const j = UNSHORED_TOPPINGS.findIndex((t) => t > topping);
  const [t0, t1] = [UNSHORED_TOPPINGS[j - 1], UNSHORED_TOPPINGS[j]];
  return { value: row[j - 1] + ((row[j] - row[j - 1]) * (topping - t0)) / (t1 - t0), interpolated: true };
};

export const calculateSteelDeck = (inp: SteelDeckInputs): SteelDeckResult => {
  const section = DECK_SECTIONS[inp.gauge];
  const concrete = CONCRETE_BY_TOPPING[inp.topping];
  const tableSet = inp.connectors ? LOAD_WITH_CONNECTORS : LOAD_NO_CONNECTORS;
  const row = tableSet[inp.gauge]?.[inp.topping];
  const tableName = inp.connectors ? "Tabla N° 3, con conectores" : "Tabla N° 2, sin conectores";

  let error: string | undefined;
  if (!section || !concrete) error = "Combinación de calibre y espesor que el manual no tabula.";
  else if (!row) error = `El manual no tabula ${inp.topping} mm sobre la cresta con conectores (la Tabla N° 3 empieza en 55 mm).`;
  else if (inp.concreteGrade < DECK.concreteMinGrade) error = "El manual exige hormigón H21 como mínimo.";
  else if (!(inp.span > 0)) error = "La separación entre apoyos tiene que ser mayor que cero.";

  const L = inp.span; // m
  const hc = inp.topping / 10; // cm
  const h = (DECK.ribHeight + inp.topping) / 10; // cm
  const systemWeight = (concrete?.weight ?? 0) + (section?.weight ?? 0);
  const loadFactor = inp.pointLoads ? DECK.maxPointLoadFactor : 1;
  const dead = inp.deadLoad * loadFactor;
  const live = inp.liveLoad * loadFactor;
  const superimposed = dead + live;

  // --- 1. Tabla del fabricante (gobierna) ---
  const lookup = row ? lookupLoadTable(row, L) : { value: 0, spanLo: 0, spanHi: 0, qLo: 0, qHi: 0, outOfRange: true, belowRange: false };

  // --- 2. Etapa constructiva (Tabla N° 1) ---
  const unshored = section ? unshoredLength(inp.gauge, inp.topping, inp.spans) : { value: 0, interpolated: false };
  let shoreLines = 0, subSpan = L, subSpanMax = unshored.value;
  if (section && L > unshored.value + 1e-9) {
    // Con k líneas de puntales cada tramo queda dividido en k + 1 y la placa pasa a ser continua sobre los puntales.
    for (let k = 1; shoreLines === 0; k++) {
      const count = Math.min(3, inp.spans * (k + 1)) as SpanCount;
      const lim = unshoredLength(inp.gauge, inp.topping, count).value;
      if (L / (k + 1) <= lim + 1e-9) { shoreLines = k; subSpan = L / (k + 1); subSpanMax = lim; }
    }
  }

  // --- 3. Flexión de la sección compuesta (verificación complementaria) ---
  // Placa como armadura: T = As·Fy aplicada en el baricentro de la chapa (yBot = Ix/Sx- desde la cara inferior, datos del
  // manual); bloque de tensiones de Whitney 0,85·f'c·a en 1 m de ancho. Vale si la chapa fluye entera (SDI C-2017):
  // la fibra superior de la chapa, a hc de la cara superior, tiene que llegar a εy.
  const fcKg = inp.concreteGrade * MPA_TO_KGCM2;
  const FyKg = DECK.Fy * MPA_TO_KGCM2;
  const As = section?.As ?? 0;
  const yBot = section ? section.Ix / section.SxBot : 0;
  const d = h - yBot;
  const T = As * FyKg;
  const a = T / (0.85 * fcKg * 100);
  const beta1 = inp.concreteGrade <= 28 ? 0.85 : Math.max(0.65, 0.85 - (0.05 * (inp.concreteGrade - 28)) / 7);
  const c = a / beta1;
  const epsY = DECK.Fy / ES_MPA;
  const fullYield = c > 0 && (EPS_CU * (hc - c)) / c >= epsY;
  const blockInTopping = a <= hc;
  const phiFlex = 0.9;
  const Mn = (T * (d - a / 2)) / 100; // kgm/m
  const phiMn = phiFlex * Mn;
  const wu = combinacionUltima(systemWeight + dead, live); // kg/m² = kg/m por metro de ancho
  const Mu = (wu * L * L) / 8;

  // --- 4. Corte vertical (complementaria) ---
  // φVc = 0,75·0,17·√f'c·Ac (SDI C-2017 y CIRSOC 201, λ = 1). Ac = área de hormigón por metro de ancho = volumen por m²
  // del manual. No se suma el corte que toman las almas de la chapa (del lado seguro).
  const Ac = (concrete?.volume ?? 0) * 10000; // cm²/m
  const Vc = 0.17 * Math.sqrt(inp.concreteGrade) * MPA_TO_KGCM2 * Ac; // kg/m
  const phiShear = 0.75;
  const phiVn = phiShear * Vc;
  const Vu = (wu * L) / 2;

  // --- 5. Flecha (complementaria) ---
  // Inercia de cálculo del SDI (C-2017, 2.4.B.4): Id = (Iu + Ic)/2, por metro de ancho, en hormigón (n = Es/Ec).
  // Fisurada: Ic = b·ycc³/3 + n·As·(d − ycc)² + n·Isf, con ycc de b·ycc²/2 = n·As·(d − ycc).
  // No fisurada: la losa sobre la cresta, la chapa y el hormigón de los nervios con ancho medio Wr/Cs:
  //   Iu = b·hc³/12 + b·hc·(ycc − hc/2)² + n·Isf + n·As·(d − ycc)² + (Wr/Cs)·b·dd·[dd²/12 + (h − ycc − dd/2)²].
  // Wr/Cs sale del volumen de hormigón del manual: (volumen − hc)/dd (0,51 en todos los espesores).
  // Carga: toda la superpuesta (muerta adicional + sobrecarga) contra L/360, el límite de las tablas.
  const EcMPa = 4700 * Math.sqrt(inp.concreteGrade);
  const Ec = EcMPa * MPA_TO_KGCM2;
  const n = ES_MPA / EcMPa;
  const b = 100;
  const nAs = n * As;
  const ycc = (-nAs + Math.sqrt(nAs * nAs + 2 * b * nAs * d)) / b;
  const Isf = section?.Ix ?? 0;
  const Ic = (b * ycc ** 3) / 3 + nAs * (d - ycc) ** 2 + n * Isf;
  const dd = DECK.ribHeight / 10; // cm
  const ribRatio = concrete ? (concrete.volume * 100 - hc) / dd : 0;
  const ribArea = ribRatio * b * dd;
  const uncracked = (nr: number) => {
    const nA = nr * As;
    const y = (0.5 * b * hc * hc + nA * d + ribArea * (h - dd / 2)) / (b * hc + nA + ribArea);
    const I = (b * hc ** 3) / 12 + b * hc * (y - hc / 2) ** 2 + nr * Isf + nA * (d - y) ** 2
      + ribArea * (dd * dd / 12 + (h - y - dd / 2) ** 2);
    return { y, I };
  };
  const { y: yccU, I: Iu } = uncracked(n);
  const Id = (Iu + Ic) / 2;
  const Lcm = L * 100;
  const delta = (5 * (superimposed / 100) * Lcm ** 4) / (384 * Ec * Id); // carga en kg/cm (por metro de ancho)
  const deltaLimit = Lcm / 360;

  // --- 6. Reacciones de servicio sobre las vigas (tramos simples, como las tablas) ---
  // Con las cargas reales: el 30 % por cargas puntuales es para verificar la losa, no llega a las vigas.
  const wService = systemWeight + inp.deadLoad + inp.liveLoad;

  const checks: VerificationCheck[] = [
    {
      label: `Sobrecarga admisible (${tableName})`,
      value: superimposed,
      limit: lookup.value,
      unit: "kg/m²",
      passed: !lookup.outOfRange && superimposed <= lookup.value + 1e-9,
      info: lookup.outOfRange ? "Luz fuera de la tabla (máx. 5,00 m)" : superimposed > lookup.value ? "Supera la sobrecarga admisible del fabricante" : undefined,
    },
    {
      label: "Flexión compuesta (Mu vs φMn) — complementaria",
      value: Mu,
      limit: phiMn,
      unit: "kgm/m",
      passed: fullYield && Mu <= phiMn,
      info: !fullYield ? "La chapa no fluye entera: fuera del alcance de la fórmula" : Mu > phiMn ? "No verifica" : undefined,
    },
    {
      label: "Corte vertical (Vu vs φVc) — complementaria",
      value: Vu,
      limit: phiVn,
      unit: "kg/m",
      passed: Vu <= phiVn,
      info: Vu > phiVn ? "Sin contar las almas de la chapa: revisar con el fabricante" : undefined,
    },
    {
      label: "Flecha por cargas superpuestas (L/360) — complementaria",
      value: delta,
      limit: deltaLimit,
      unit: "cm",
      passed: delta <= deltaLimit,
    },
  ];

  // --- 7. Voladizo (opcional) ---
  // El manual: en voladizo la placa es solo encofrado perdido; armadura superior según hormigón armado. Compresión en la
  // cara inferior de los nervios y corte en los nervios, los dos con su ancho medio por metro (Wr/Cs).
  let cantilever: SteelDeckResult["cantilever"];
  if (inp.cantilever && inp.cantilever.length > 0 && section && concrete) {
    const design = designCantilever({
      length: inp.cantilever.length,
      edgeLoad: inp.cantilever.edgeLoad,
      wDead: systemWeight + dead,
      wLive: live,
      hTotal: h,
      bComp: ribRatio * 100,
      fcComp: inp.concreteGrade,
      webWidth: ribRatio * 100,
      fcShear: inp.concreteGrade,
    });
    cantilever = { inputs: inp.cantilever, design };
    checks.push(...cantileverChecks(design, h));
  }

  // --- 8. Vibraciones por caminata (opcional, AISC Design Guide 11, 2.ª ed., cap. 4) ---
  // Paño de losa (la placa entre vigas, como las «viguetas» de la guía): E dinámico = 1,35·Ec, inercia no fisurada con
  // n = Es/(1,35·Ec), Δj = 5·w·L⁴/(384·E·I), Bj = 2,0·(Ds/Dj)^¼·L ≤ ⅔ del largo de la viga, Wj = w·Bj·L.
  // Paño de viga (opcional, con su inercia): Δg = 5·w·s·Lg⁴/(384·Es·Ig), s = separación de vigas = L,
  // Bg = 1,8·(Dj/Dg)^¼·Lg ≤ ⅔ del ancho del piso, Dg = Ig/s, Wg = w·Bg·Lg.
  // Modo combinado: fn = 0,18·√(g/(Δj + Δg)), W = (Δj·Wj + Δg·Wg)/(Δj + Δg); ap/g = P0·e^(−0,35·fn)/(β·W), P0 = 0,29 kN.
  // Ds = de³/12 por unidad de ancho con de = hc + dd/2. No se suma el peso propio de la viga (del lado seguro).
  let vibration: VibrationResult | undefined;
  const vb = inp.vibration;
  if (vb && section && concrete) {
    const weight = systemWeight + inp.deadLoad + vb.liveLoad;
    const EcDyn = 1.35 * Ec;
    const nDyn = ES_MPA / (1.35 * EcMPa);
    const IuDyn = uncracked(nDyn).I;
    const de = hc + dd / 2;
    const Ds = de ** 3 / 12;
    const slabDelta = (5 * (weight / 100) * Lcm ** 4) / (384 * EcDyn * IuDyn);
    const slabD = IuDyn / 100;
    const slabB = Math.min(2.0 * (Ds / slabD) ** 0.25 * L, (2 / 3) * vb.beamSpan);
    const slabMode = { delta: slabDelta, fn: 0.18 * Math.sqrt(GRAVITY / slabDelta), D: slabD, B: slabB, W: weight * slabB * L };
    let beamMode: VibrationResult["beam"];
    if (vb.beamInertia > 0 && vb.beamSpan > 0) {
      const Lg = vb.beamSpan * 100;
      const delta = (5 * (weight * L / 100) * Lg ** 4) / (384 * ES_MPA * MPA_TO_KGCM2 * vb.beamInertia);
      const D = vb.beamInertia / Lcm;
      const B = Math.min(1.8 * (slabD / D) ** 0.25 * vb.beamSpan, (2 / 3) * vb.floorWidth);
      beamMode = { delta, fn: 0.18 * Math.sqrt(GRAVITY / delta), D, B, W: weight * B * vb.beamSpan };
    }
    const deltaTotal = slabMode.delta + (beamMode?.delta ?? 0);
    const fn = 0.18 * Math.sqrt(GRAVITY / deltaTotal);
    const W = beamMode ? (slabMode.delta * slabMode.W + beamMode.delta * beamMode.W) / deltaTotal : slabMode.W;
    const ratio = (P0_KG * Math.exp(-0.35 * fn)) / (vb.damping * W);
    const limit = OCCUPANCY_LIMITS[vb.occupancy].limit;
    vibration = { weight, EcDyn, nDyn, IuDyn, de, Ds, slab: slabMode, beam: beamMode, deltaTotal, fn, W, ratio, limit };
    checks.push({
      label: "Vibraciones por caminata (ap/g, AISC DG11)",
      value: ratio * 100,
      limit: limit * 100,
      unit: "% g",
      passed: ratio <= limit && fn >= 3,
      info: fn < 3 ? "Frecuencia menor que 3 Hz: rigidizar" : ratio > limit ? "Aceleración mayor que el límite del uso" : undefined,
    });
  }

  const warnings: string[] = [];
  if (cantilever) warnings.push("Voladizo: apuntalar durante el hormigonado (el manual remite al departamento técnico de Alcor para la longitud sin puntales) y anclar la armadura superior en el tramo interior.");
  if (vibration && vibration.fn > 9) warnings.push(`Vibraciones: fn = ${fmt(vibration.fn, 1)} Hz > 9 Hz, piso de alta frecuencia; según DG11 conviene verificar además la rigidez ante carga puntual.`);
  if (vibration && !vibration.beam) warnings.push("Vibraciones: sin la inercia de la viga se verifica solo el paño de losa; cargarla para el modo combinado losa-viga.");
  if (vibration && vb?.occupancy === "exterior") warnings.push("Vibraciones: en pasarelas la DG11 da una fuerza de paso mayor que los 0,29 kN de los entrepisos que se usan acá, y menos amortiguamiento: confirmar los dos valores en la tabla de la guía.");
  if (row && !inp.connectors && inp.gauge === 20 && L > 2.0 + 1e-9 && L < 2.4 - 1e-9) warnings.push("Tabla N° 2, calibre 20: los valores a 2,20 m quedan un 12 % por encima de la curva que marcan los de 2,00 y 2,40 m en todos los espesores. Puede ser un error del manual: confirmarlo con Alcor antes de usarlo.");
  if (lookup.belowRange) warnings.push("Luz menor que 1,80 m: se toma la sobrecarga admisible de 1,80 m (del lado seguro).");
  if (unshored.interpolated) warnings.push("La Tabla N° 1 no tabula 60 mm sobre la cresta: la longitud sin apuntalar se interpoló entre 55 y 80 mm.");
  if (inp.concreteGrade > DECK.concreteMinGrade) warnings.push(`Las tablas del fabricante son para H21; con H${inp.concreteGrade} se usan igual (del lado seguro). Las verificaciones complementarias usan H${inp.concreteGrade}.`);
  if (inp.spans > 1) warnings.push("Placa continua sobre varios apoyos: disponer armadura superior (negativa) sobre los apoyos según cálculo; las tablas de carga son de tramo simple.");
  if (inp.pointLoads) warnings.push("Cargas puntuales: se amplificó un 30 % la carga superpuesta (manual) y hace falta verificar el punzonamiento del hormigón aparte.");
  if (!inp.connectors) warnings.push("Sin conectores: en zona sísmica o con sobrecargas elevadas el manual recomienda conectores; son obligatorios si las vigas se diseñan como sección compuesta.");
  if (!blockInTopping) warnings.push("El bloque de compresión entra en los nervios: la flexión complementaria es aproximada.");
  if (ycc > hc) warnings.push("La fibra neutra fisurada cae en los nervios: la inercia fisurada es aproximada.");

  return {
    valid: !error,
    error,
    section,
    totalThickness: DECK.ribHeight + inp.topping,
    concrete: concrete ?? { volume: 0, weight: 0 },
    systemWeight,
    loadFactor,
    superimposed,
    table: { ...lookup, name: tableName },
    unshored: { maxLength: unshored.value, interpolated: unshored.interpolated, required: shoreLines > 0, shoreLines, subSpan, subSpanMax },
    flexure: { wu, Mu, combination: nombreCombinacion(systemWeight + dead, live), T, a, c, d, yBot, Mn, phiMn, phi: phiFlex, fullYield, blockInTopping },
    shear: { Ac, Vc, phiVn, Vu, phi: phiShear },
    deflection: { Ec, n, ribRatio, ycc, Ic, yccU, Iu, Id, delta, limit: deltaLimit, naInTopping: ycc <= hc },
    reactions: { interior: wService * L, edge: (wService * L) / 2, service: wService },
    cantilever,
    vibration,
    checks: error ? [] : checks,
    warnings: error ? [] : warnings,
  };
};
