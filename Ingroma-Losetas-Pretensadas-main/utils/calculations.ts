// Verificación de losas huecas pretensadas SHAP, por metro de ancho, con los datos de la ficha LHP rev. 0.7 y el
// CIRSOC 201-25. Unidades: kg, cm y m (momentos en kgm); tensiones en kg/cm² salvo donde dice MPa.

import { CalculationResult, InputState, ShearSection, VerificationCheck } from "../types";
import { CONCRETE_DENSITY, MN_OVER_MADM, MPA_TO_KGCM2, SHAP_CATALOG, SHAP_TOPPING, SLAB_FC, TENDON_COVER } from "../constants";
import { cantileverChecks, designCantilever, shapCantileverLimit } from "./cantilever";
import { combinacionUltima, nombreCombinacion } from "./combinaciones";
import { fmt } from "./format";

const PHI_FLEXURE = 0.9;
const PHI_SHEAR = 0.75;
const CREEP = 2; // multiplicador de la deformación diferida (24.2.4)
const WORKERS = 100; // kg/m², operarios y equipos al hormigonar la capa
const SUPPORT = 0.05; // m, del apoyo teórico a la cara: la ficha calcula con luz libre + 0,10 m
const PIECE_BEYOND = 0.02; // m, pieza más allá del apoyo teórico, con el apoyo mínimo de 7 cm
const TRANSFER = 0.475; // m, longitud de transferencia: 50·db (22.5.7.1) con cordones de 9,5 mm
const SMOOTH_SHEAR = 0.2, ROUGH_SHEAR = 0.55; // MPa, corte horizontal entre la losa y la capa

const rootFc = Math.sqrt(SLAB_FC) * MPA_TO_KGCM2; // √f'c de la loseta, en kg/cm²
const elasticity = (fc: number) => 4700 * Math.sqrt(fc) * MPA_TO_KGCM2; // kg/cm²

// Mallas de retracción de la serie habitual, de menor a mayor cuantía (cm²/m)
const MESHES: [number, string][] = [
  [1.31, "Q131 (Ø5 c/15)"], [1.88, "Q188 (Ø6 c/15)"], [3.35, "Q335 (Ø8 c/15)"], [5.24, "Q524 (Ø10 c/15)"],
];
const meshFor = (area: number) => MESHES.find(([a]) => area <= a)?.[1] ?? "Especial (>Q524)";

/** `undefined` si la línea no fabrica la loseta elegida. */
export const calculateSlab = (inputs: InputState): CalculationResult | undefined => {
  const { selection, geometry, loads, materials } = inputs;
  const slab = SHAP_CATALOG.find(
    (s) => s.lines.includes(selection.line) && s.type === selection.type && s.series === selection.series);
  if (!slab) return undefined;

  const h = slab.thickness; // cm
  const t = geometry.hasTopping ? geometry.toppingThickness * 100 : 0; // cm
  const H = h + t;
  const shored = geometry.hasTopping && geometry.shored;
  const L = geometry.span + 2 * SUPPORT; // m, luz de cálculo de la ficha
  const Lcm = L * 100;
  const armOf = (x: number) => (x * (L - x)) / 2; // m², momento en x por unidad de carga repartida
  const midArm = (L * L) / 8;

  // --- Cargas (kg/m² = kg/m por metro de ancho) ---
  const self = slab.weight;
  const topping = (t / 100) * CONCRETE_DENSITY;
  const permanent = self + topping + loads.deadLoad;
  const service = permanent + loads.liveLoad;
  const ultimate = combinacionUltima(permanent, loads.liveLoad);
  // La loseta sola carga su peso y el de la capa; si se apuntala, la capa carga a la sección compuesta.
  const onSlab = self + (shored ? 0 : topping);
  const onComposite = service - onSlab;

  const momentService = service * midArm;
  const momentUltimate = ultimate * midArm;

  // --- Sección que resiste: loseta con la capa transformada a su hormigón ---
  const E = elasticity(SLAB_FC);
  const n = t > 0 ? elasticity(materials.concreteGrade) / E : 1;
  const topArea = 100 * n * t;
  const yBot = (slab.area * (h / 2) + topArea * (h + t / 2)) / (slab.area + topArea);
  const I = slab.inertia + slab.area * (yBot - h / 2) ** 2
    + (100 * n * t ** 3) / 12 + topArea * (h + t / 2 - yBot) ** 2;
  const Sb = I / yBot;
  const SbSlab = slab.inertia / (h / 2);
  const d = H - TENDON_COVER;

  // --- Flexión: la fuerza de los cordones en rotura con el brazo de la sección que resiste ---
  // El bloque comprimido entra primero en la capa (con su hormigón) y, si no alcanza, en el ala de la loseta.
  const strength = (fc: number) => 0.85 * fc * MPA_TO_KGCM2 * 100; // kg por cm de alto del bloque
  const inTopping = Math.min(slab.tendonForce, strength(materials.concreteGrade) * t);
  const aTop = t > 0 ? inTopping / strength(materials.concreteGrade) : 0;
  const inSlab = slab.tendonForce - inTopping;
  const aSlab = inSlab / strength(SLAB_FC);
  const Mn = (inTopping * (d - aTop / 2) + inSlab * (d - t - aSlab / 2)) / 100;
  const phiMn = PHI_FLEXURE * Mn;

  // --- Servicio: el Madm de la ficha es de servicio, (peso + sobrecarga)·L²/8 ≤ Madm ---
  // Con capa la ficha solo da el Madm de SHAP 30. En las demás se limita la tracción inferior a la que la loseta sola
  // tiene bajo su Madm: M1/Sb,loseta + M2/Sb,compuesta ≤ Madm/Sb,loseta.
  const madmTopping = geometry.hasTopping
    ? slab.madmTopping?.find((m) => m.maxSpan === undefined || geometry.span <= m.maxSpan)?.madm : undefined;
  const fromSheet = !geometry.hasTopping || madmTopping !== undefined;
  const serviceCheck = {
    value: fromSheet ? momentService : onSlab * midArm + (onComposite * midArm * SbSlab) / Sb,
    limit: madmTopping ?? slab.madm,
    fromSheet,
  };

  // --- Corte vertical (22.5.6.3) ---
  // El pretensado, el peso propio y la capa actúan sobre la loseta sola; el resto, sobre la sección que resiste. Cerca
  // del extremo el pretensado se reduce en proporción a la longitud de transferencia (22.5.7).
  const Pe = slab.prestressForce, e = slab.eccentricity;
  const yc = yBot - h / 2; // baricentro de la sección que resiste, sobre el de la loseta
  const web = slab.webWidth * d;
  const shearAt = (x: number): ShearSection => {
    const arm = armOf(x) * 100; // m·cm: momento en kg·cm por kg/m²
    const transfer = Math.min(1, (x + PIECE_BEYOND) / TRANSFER);
    const P = transfer * Pe;
    const fpc = P * (1 / slab.area - (e * yc) / slab.inertia) + (onSlab * arm * yc) / slab.inertia;
    const Vcw = (0.29 * rootFc + 0.3 * fpc) * web;
    const fpe = P * (1 / slab.area + e / SbSlab);
    const fd = (onSlab * arm) / SbSlab + ((permanent - onSlab) * arm) / Sb;
    const Mcre = Math.max(0, (Sb * (0.5 * rootFc + fpe - fd)) / 100);
    const Vd = permanent * (L / 2 - x);
    // Con carga repartida Vi/Mmax no depende de la carga: (L − 2x)/(x·(L − x))
    const Vci = x > 0 ? Math.max(0.05 * rootFc * web + Vd + ((L - 2 * x) / (x * (L - x))) * Mcre, 0.14 * rootFc * web) : Infinity;
    return { x, transfer, Vu: ultimate * (L / 2 - x), fpc, Vcw, fpe, fd, Vd, Mcre, Vci, phiVn: PHI_SHEAR * Math.min(Vcw, Vci) };
  };
  const critical = shearAt(Math.min(SUPPORT + H / 200, L / 2)); // a h/2 de la cara del apoyo (7.4.3.2)
  let worst = critical;
  for (let i = 1; i <= 200; i++) {
    const s = shearAt(critical.x + (i / 200) * (L / 2 - critical.x));
    if (s.Vu / s.phiVn > worst.Vu / worst.phiVn) worst = s;
  }

  // --- Flechas (cm): el peso propio y la contraflecha con la inercia de la loseta; el resto con la que resiste ---
  const deflection = (q: number, inertia: number) => (5 * (q / 100) * Lcm ** 4) / (384 * E * inertia);
  const camber = (Pe * e * Lcm ** 2) / (8 * E * slab.inertia);
  const instantDead = deflection(onSlab, slab.inertia) + deflection(permanent - onSlab, I);
  const instantLive = deflection(loads.liveLoad, I);
  const longTerm = CREEP * (instantDead - camber);
  const active = Math.abs(longTerm + instantLive) >= Math.abs(longTerm) ? longTerm + instantLive : longTerm;
  const limitActive = Lcm / 480, limitLive = Lcm / 360;

  const checks: VerificationCheck[] = [
    {
      label: "Flexión (Mu vs φMn)",
      value: momentUltimate, limit: phiMn, unit: "kgm",
      passed: momentUltimate <= phiMn,
    },
    {
      label: fromSheet
        ? geometry.hasTopping ? "Servicio (M vs Madm con capa, ficha SHAP 30)" : "Servicio (M vs Madm del catálogo)"
        : "Servicio con capa (M equivalente vs Madm)",
      value: serviceCheck.value, limit: serviceCheck.limit, unit: "kgm",
      passed: serviceCheck.value <= serviceCheck.limit,
      info: serviceCheck.value <= serviceCheck.limit ? undefined
        : fromSheet ? "Supera el Madm del catálogo" : "La tracción inferior supera la que admite la ficha",
      ...(!fromSheet && { estimated: true }),
    },
    {
      label: "Corte vertical (Vu vs φVn)",
      value: worst.Vu, limit: worst.phiVn, unit: "kg",
      passed: worst.Vu <= worst.phiVn,
      info: worst.Vu <= worst.phiVn ? undefined : "Requiere macizado",
      estimated: true,
    },
  ];

  let toppingResult: CalculationResult["topping"];
  if (geometry.hasTopping) {
    // --- Corte horizontal entre la losa y la capa (16.4.4) ---
    const phiVnh = PHI_SHEAR * (geometry.isRoughSurface ? ROUGH_SHEAR : SMOOTH_SHEAR) * MPA_TO_KGCM2 * 100 * d;
    checks.push({
      label: "Corte horizontal losa-capa (Vu vs φVnh)",
      value: critical.Vu, limit: phiVnh, unit: "kg",
      passed: critical.Vu <= phiVnh,
      info: critical.Vu <= phiVnh ? undefined : "Falla la adherencia: superficie rugosa o conectores",
    });

    // --- Etapa constructiva: la loseta sola con la capa fresca y los operarios, última y en servicio (Madm) ---
    const wet = topping + WORKERS;
    // Con un puntal al centro la capa y los operarios cargan dos tramos continuos de L/2 (9/128·q·(L/2)² en cada uno)
    const wetArm = (withShore: boolean) => (withShore ? (9 / 128) * (L / 2) ** 2 : midArm);
    const stage = (withShore: boolean) => {
      const last = { value: 1.2 * self * midArm + 1.6 * wet * wetArm(withShore), limit: PHI_FLEXURE * MN_OVER_MADM * slab.madm };
      const serv = { value: self * midArm + wet * wetArm(withShore), limit: slab.madm };
      return serv.value / serv.limit > last.value / last.limit ? serv : last;
    };
    const shoringRequired = stage(false).value > stage(false).limit;
    const s = stage(shored);
    const ok = s.value <= s.limit;
    checks.push({
      label: "Etapa constructiva (hormigonado de la capa)",
      value: s.value, limit: s.limit, unit: "kgm",
      passed: ok,
      info: ok ? (shored ? "Con una línea de puntales al centro" : "Sin puntales")
        : shored ? "No alcanza con una línea de puntales" : "Requiere una línea de puntales al centro",
    });
    const meshArea = 0.0018 * 100 * t;
    toppingResult = { mesh: meshFor(meshArea), meshArea, shoringRequired, shored, shoreLoad: 1.25 * wet * (L / 2) };
  }

  checks.push(
    {
      label: "Flecha activa (L/480)",
      value: active, limit: limitActive, unit: "cm",
      passed: Math.abs(active) <= limitActive,
      info: active < 0 && -active > limitActive ? "Contraflecha diferida: la losa sigue subiendo" : undefined,
      estimated: true,
    },
    {
      label: "Flecha inmediata por sobrecarga (L/360)",
      value: instantLive, limit: limitLive, unit: "cm",
      passed: instantLive <= limitLive,
      estimated: true,
    });

  // --- Longitud estándar de SHAP 30: la tabla de luces de la ficha toma pieza = luz libre + 0,20 m ---
  const warnings: string[] = [];
  if (slab.pieceLength) {
    const { min, max } = slab.pieceLength;
    const piece = geometry.span + 0.2;
    const fits = piece <= max + 1e-9;
    checks.push({
      label: "Longitud estándar de la serie",
      value: piece, limit: max, unit: "m", passed: fits,
      info: fits ? undefined : "Pieza más larga que la serie: usar otra serie o consultar a SHAP",
    });
    if (piece < min - 1e-9) {
      warnings.push(`La serie ${slab.seriesLabel} se fabrica de ${fmt(min, 2)} a ${fmt(max, 2)} m; la pieza de ${fmt(piece, 2)} m corresponde a una serie menor.`);
    }
  }

  // --- Voladizo (opcional). Ficha SHAP: siempre con capa de 4 a 6 cm armada, largo máximo según línea, espesor y serie ---
  // Armadura superior en la capa; compresión en el ala inferior de la loseta y corte en las almas, sin contar el pretensado.
  let cantilever: CalculationResult["cantilever"];
  const cv = inputs.cantilever;
  if (cv && cv.length > 0) {
    const limit = shapCantileverLimit(slab.type, slab.thickness, slab.series);
    const lengthOk = geometry.hasTopping && limit !== undefined && cv.length <= limit + 1e-9;
    checks.push({
      label: "Voladizo: longitud (ficha SHAP)",
      value: cv.length, limit: limit ?? 0, unit: "m", passed: lengthOk,
      info: !geometry.hasTopping ? "La ficha exige capa de compresión armada en voladizos"
        : limit === undefined ? "La ficha no da límite para esta serie: consultar a SHAP"
        : !lengthOk ? "Supera el voladizo admitido por la ficha" : undefined,
    });
    const design = geometry.hasTopping ? designCantilever({
      length: cv.length, edgeLoad: cv.edgeLoad, wDead: permanent, wLive: loads.liveLoad, hTotal: H,
      bComp: 100, fcComp: SLAB_FC, webWidth: slab.webWidth, fcShear: SLAB_FC,
    }) : undefined;
    if (design) checks.push(...cantileverChecks(design, H));
    cantilever = { inputs: cv, limit, design };
  }

  // --- Recomendaciones de la ficha y avisos ---
  if (geometry.hasTopping) {
    const { minThickness, maxThickness, minConcrete } = SHAP_TOPPING;
    if (t < minThickness * 100 - 1e-9 || t > maxThickness * 100 + 1e-9) {
      warnings.push("La ficha SHAP indica capa de compresión de 4 a 6 cm.");
    }
    if (t > maxThickness * 100 + 1e-9 && !shored) {
      warnings.push("Capa de más de 6 cm: llenar por capas de 5 cm dejando endurecer cada una, o apuntalar la losa (ficha SHAP).");
    }
    if (materials.concreteGrade < minConcrete) {
      warnings.push("La ficha SHAP pide hormigón H20 o superior para la capa de compresión.");
    }
    if (!geometry.isRoughSurface) {
      warnings.push("Corte horizontal con superficie lisa: el CIRSOC 201-25 (16.4.4.2) solo da resistencia sin conectores para superficie limpia e intencionalmente rugosa (≈ 6 mm). Los 0,20 MPa que se usan son un valor habitual para losas extrudadas: asegurar la adherencia con el puente que indica la ficha y confirmarlo con SHAP.");
    }
  } else if ((geometry.span * 100) / h > 40) {
    warnings.push("Luz/espesor > 40 sin capa armada: con pisos rígidos hacer una junta de contracción de 5 a 10 mm sobre el centro de la viga de apoyo (ficha SHAP).");
  }

  const points = (count: number, length: number) => Array.from({ length: count + 1 }, (_, i) => (i / count) * length);
  return {
    slab,
    designSpan: L,
    loads: {
      self, topping, dead: loads.deadLoad, live: loads.liveLoad, permanent, ultimate,
      combination: nombreCombinacion(permanent, loads.liveLoad),
    },
    forces: { momentService, momentUltimate, shearUltimate: (ultimate * L) / 2 },
    section: { n, I, yBot, Sb, SbSlab },
    capacity: { Mn, phiMn, phi: PHI_FLEXURE, a: aTop + aSlab, d },
    service: serviceCheck,
    shear: { critical, worst },
    topping: toppingResult,
    deflections: { camber, instantDead, instantLive, longTerm, active, limitActive, limitLive },
    checks,
    warnings,
    cantilever,
    shearData: points(40, L / 2).map((x) => { const s = shearAt(x); return { x, Vu: s.Vu, phiVn: s.phiVn }; }),
    chartData: points(40, L).map((x) => ({ x, moment: ultimate * armOf(x), shear: ultimate * (L / 2 - x) })),
  };
};
