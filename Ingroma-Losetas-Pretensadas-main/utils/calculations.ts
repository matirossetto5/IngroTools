import { InputState, CalculationResult, VerificationCheck, DeflectionData, ShearResultPoint, CalculationDetails } from "../types";
import { SHAP_CATALOG, SHAP_TOPPING, CONCRETE_DENSITY, GRAVITY } from "../constants";
import { designCantilever, shapCantileverLimit } from "./cantilever";

// UTILITIES FOR UNIT CONVERSION
// We process internally in SI (Newtons, Meters, Pascals) to match CIRSOC formulas
// We return in MKS (kg, kgm) as requested
const KG_TO_N = GRAVITY; 
const N_TO_KG = 1 / GRAVITY;

export const calculateSlab = (inputs: InputState): CalculationResult => {
  const { selection, geometry, loads, materials } = inputs;

  const slab = SHAP_CATALOG.find(
    s => s.lines.includes(selection.line) && s.type === selection.type && s.series === selection.series
  );

  if (!slab) {
    return {
       slabProperties: undefined,
       forces: { momentService: 0, momentUltimate: 0, shearUltimate: 0, totalLoad: 0 },
       capacity: { baseMadm: 0, compositeMn: 0, phiMn: 0 },
       deflections: {
         camber: 0, instantDead: 0, instantLive: 0, longTerm: 0, totalDeflection: 0, activeDeflection: 0,
         limits: { l240: 0, l480: 0 }
       },
       composite: { shoredRequired: false, horizontalShearPassed: false, minMeshArea: 0, suggestedMesh: '' },
       shearData: [],
       checks: [],
       warnings: [],
       chartData: []
    };
  }

  // --- 1. LOAD PREPARATION (Convert to N/m) ---
  const L_clear_m = geometry.span; // User inputs Clear Span (Luz Libre)
  
  // SHAP Formula uses (L + 0.10) for Moment Calculation
  const L_design_m = L_clear_m + 0.10;

  const effectiveToppingThickness_m = geometry.hasTopping ? geometry.toppingThickness : 0;

  // Weights in kg/m2 (or kg/m since width=1) -> Convert to N/m
  const w_slab_self_Nm = slab.weight * KG_TO_N; 
  const w_topping_Nm = (effectiveToppingThickness_m * CONCRETE_DENSITY) * KG_TO_N;
  const w_dead_add_Nm = loads.deadLoad * KG_TO_N;
  const w_live_Nm = loads.liveLoad * KG_TO_N;

  const w_dead_total_Nm = w_slab_self_Nm + w_topping_Nm + w_dead_add_Nm;
  const w_total_service_Nm = w_dead_total_Nm + w_live_Nm;
  
  // Ultimate Loads
  const w_dead_factored_Nm = 1.2 * w_dead_total_Nm;
  const w_live_factored_Nm = 1.6 * w_live_Nm;
  const w_total_ultimate_Nm = w_dead_factored_Nm + w_live_factored_Nm;

  // --- 2. GLOBAL FORCES (SI Units: Nm, N) ---
  // Using L_design for Moment as per catalog spec (L+0.10)
  const M_service_Nm = (w_total_service_Nm * L_design_m * L_design_m) / 8;
  const M_ultimate_Nm = (w_total_ultimate_Nm * L_design_m * L_design_m) / 8;
  
  // Shear usually uses clear span or support face, keeping L_clear for shear conservative
  // but standard practice often uses L_design too. We will use L_design to be consistent with the moment curve length.
  const V_ultimate_N = (w_total_ultimate_Nm * L_design_m) / 2;

  // --- 3. CAPACITY (SI Units) ---
  // Catalog Madm is in kgm. Convert to Nm for consistent math.
  const M_adm_base_Nm = slab.madm * KG_TO_N;
  const Mn_base_est_Nm = M_adm_base_Nm * 1.6;

  let Mn_calc_Nm = 0;
  
  // Material Props
  const f_c_slab_MPa = 30; // Precast strength
  const E_c_slab_MPa = 4700 * Math.sqrt(f_c_slab_MPa);
  const E_c_slab_Pa = E_c_slab_MPa * 1000000;
  
  // Geometry
  const I_base_m4 = slab.inertia / 100000000; // cm4 -> m4
  let I_comp_m4 = I_base_m4;
  let y_bot_composite_m = (slab.thickness / 100) / 2;

  let d_composite_m = (slab.thickness/100) - 0.025; // Default for non-composite
  
  // Variables for report
  let b_eff_topping_m = 0;
  let n_ratio = 1;

  if (geometry.hasTopping && effectiveToppingThickness_m > 0) {
      // COMPOSITE SECTION
      const fc_topping_MPa = materials?.concreteGrade || 25;
      const E_c_topping_MPa = 4700 * Math.sqrt(fc_topping_MPa);
      n_ratio = E_c_topping_MPa / E_c_slab_MPa;
      
      b_eff_topping_m = 1.0 * n_ratio; 
      
      const A_slab_m2 = slab.area / 10000; 
      const y_slab_m = (slab.thickness / 100) / 2; 
      
      const A_top_trans_m2 = b_eff_topping_m * effectiveToppingThickness_m;
      const y_top_m = (slab.thickness / 100) + (effectiveToppingThickness_m / 2);
      
      y_bot_composite_m = (A_slab_m2 * y_slab_m + A_top_trans_m2 * y_top_m) / (A_slab_m2 + A_top_trans_m2);

      const I_slab_part = I_base_m4 + A_slab_m2 * Math.pow(y_bot_composite_m - y_slab_m, 2);
      const I_top_local = (b_eff_topping_m * Math.pow(effectiveToppingThickness_m, 3)) / 12;
      const I_top_part = I_top_local + A_top_trans_m2 * Math.pow(y_top_m - y_bot_composite_m, 2);
      
      I_comp_m4 = I_slab_part + I_top_part;

      // MOMENT CAPACITY (Approximation logic in SI)
      const h_slab_m = slab.thickness / 100;
      const d_base_m = h_slab_m - 0.025;
      const z_base_m = 0.85 * d_base_m;
      const T_steel_N = Mn_base_est_Nm / z_base_m; // Force in N

      const fc_Pa = fc_topping_MPa * 1000000; 
      const b_width_m = 1.0; 
      const a_block_m = T_steel_N / (0.85 * fc_Pa * b_width_m);
      
      const h_total_m = h_slab_m + effectiveToppingThickness_m;
      d_composite_m = h_total_m - 0.03; 
      const z_composite_m = d_composite_m - (a_block_m / 2);

      Mn_calc_Nm = T_steel_N * z_composite_m;
  } else {
      Mn_calc_Nm = Mn_base_est_Nm;
  }
  
  // CIRSOC 201: φ = 0,9 en flexión (sección controlada por tracción). Hasta 2026-10-21 se usaba φ = 1,0.
  const PHI_FLEXURE = 0.9;
  const phiMn_final_Nm = PHI_FLEXURE * Mn_calc_Nm;

  // --- 4. DEFLECTIONS (SI Units -> m) ---
  const L_def = L_design_m;

  const P_e_N = slab.prestressForce * KG_TO_N; // kg -> N
  const e_m = slab.eccentricity / 100;

  // delta = (5 w L^4) / (384 E I)  -- Consistent units: N/m, m, Pa, m4
  const delta_fp_m = (P_e_N * e_m * Math.pow(L_def, 2)) / (8 * E_c_slab_Pa * I_base_m4);
  const delta_pp_m = (5 * w_slab_self_Nm * Math.pow(L_def, 4)) / (384 * E_c_slab_Pa * I_base_m4);
  const delta_top_m = (5 * w_topping_Nm * Math.pow(L_def, 4)) / (384 * E_c_slab_Pa * I_base_m4);
  const delta_dead_add_m = (5 * w_dead_add_Nm * Math.pow(L_def, 4)) / (384 * E_c_slab_Pa * I_comp_m4);
  const delta_live_m = (5 * w_live_Nm * Math.pow(L_def, 4)) / (384 * E_c_slab_Pa * I_comp_m4);
  
  const lambda = 2.0;
  const delta_total_final_m = 
      (-delta_fp_m * (1 + lambda)) + 
      (delta_pp_m * (1 + lambda)) + 
      (delta_top_m * (1 + lambda)) + 
      (delta_dead_add_m * (1 + lambda)) + 
      delta_live_m;

  const delta_sustained_gravity_m = delta_pp_m + delta_top_m + delta_dead_add_m;
  const delta_active_m = delta_live_m + lambda * (delta_sustained_gravity_m - delta_fp_m);

  // --- 5. SHEAR VERIFICATION (SI Units -> N) ---
  const shearData: ShearResultPoint[] = [];
  const bw_m = slab.webWidth / 100;
  const h_total_m = (slab.thickness / 100) + effectiveToppingThickness_m;
  const dp_m = h_total_m - 0.03;

  // Vcw
  const Ag_m2 = slab.area / 10000;
  const fpc_Pa = P_e_N / Ag_m2; 
  const fpc_MPa = fpc_Pa / 1000000;
  const sqrt_fc = Math.sqrt(f_c_slab_MPa);

  const Vcw_MN = (0.29 * sqrt_fc + 0.3 * fpc_MPa) * bw_m * dp_m;
  const Vcw_N = Vcw_MN * 1000000;

  const x_critical_m = h_total_m / 2;
  let critical_Vu_N = 0;
  let critical_phiVn_N = 0;

  const points = 40; 
  const L_calc_shear = L_design_m / 2; // ONLY HALF SPAN
  
  // For report variables (captured at center usually, but Mcre depends on x)
  const Sb_m3 = I_comp_m4 / y_bot_composite_m;
  const fpe_Pa = (P_e_N / Ag_m2) + (P_e_N * e_m) / Sb_m3;

  for (let i = 0; i <= points; i++) {
     const x = (i / points) * L_calc_shear; // 0 to L/2
     
     // Shear demand at x
     const Vu_x_N = w_total_ultimate_Nm * (L_design_m/2 - x);
     const Mu_x_Nm = (w_total_ultimate_Nm * x / 2) * (L_design_m - x);
     const Vd_x_N = w_dead_total_Nm * (L_design_m/2 - x);

     // Use ABS values for resistance calculations inputs, but Vu_x_N preserves sign
     const abs_Vu_x_N = Math.abs(Vu_x_N);
     const abs_Vd_x_N = Math.abs(Vd_x_N);
     
     // Mcre Calculation
     const fpe_MPa_x = fpe_Pa / 1000000;
     
     const Mdead_x_Nm = (w_dead_total_Nm * x / 2) * (L_design_m - x);
     const fd_Pa = Mdead_x_Nm / Sb_m3;
     const fd_MPa = fd_Pa / 1000000;
     
     const Mcre_MNm = (Sb_m3) * (0.5 * sqrt_fc + fpe_MPa_x - fd_MPa);
     const Mcre_Nm = Math.max(0, Mcre_MNm * 1000000);

     let term_load_N = 0;
     if (Mu_x_Nm > 0.1) {
         term_load_N = (abs_Vu_x_N * Mcre_Nm) / Mu_x_Nm;
     } else {
         term_load_N = 10000000; 
     }

     const term_concrete_N = 0.05 * sqrt_fc * 1000000 * bw_m * dp_m;
     const Vci_raw_N = term_concrete_N + abs_Vd_x_N + term_load_N;
     
     const Vci_min_N = 0.14 * sqrt_fc * 1000000 * bw_m * dp_m;
     const Vci_N = Math.max(Vci_raw_N, Vci_min_N);

     const Vn_N = Math.min(Vcw_N, Vci_N);
     const phiVn_N = 0.75 * Vn_N;

     shearData.push({
         x: Number(x.toFixed(2)),
         Vu: Number((Vu_x_N * N_TO_KG).toFixed(2)), 
         phiVn: Number((phiVn_N * N_TO_KG).toFixed(2)), 
         Vcw: Number((0.75 * Vcw_N * N_TO_KG).toFixed(2)),
         Vci: Number((0.75 * Vci_N * N_TO_KG).toFixed(2))
     });

     // Check critical section (approx h/2 from left support)
     if (Math.abs(x - x_critical_m) < (L_calc_shear/points)) {
         critical_Vu_N = abs_Vu_x_N; // Keep checking Magnitude for safety verification
         critical_phiVn_N = phiVn_N;
     }
     // Fallback if loop step skips exact match
     if (i === 1 && critical_Vu_N === 0) { 
        critical_Vu_N = abs_Vu_x_N;
        critical_phiVn_N = phiVn_N;
     }
  }

  // Ensure critical check logic is populated if loop missed
  if (critical_Vu_N === 0) {
      const x_crit = x_critical_m;
      critical_Vu_N = Math.abs(w_total_ultimate_Nm * (L_design_m/2 - x_crit));
      critical_phiVn_N = 0.75 * Vcw_N; 
  }

  // --- 6. NEW VERIFICATIONS (Composite & Construction) ---
  
  // A. Construction Check
  const w_workers_Nm = 100 * KG_TO_N;
  const w_const_Nm = 1.2 * w_slab_self_Nm + 1.6 * w_topping_Nm + 1.6 * w_workers_Nm;
  const M_const_Nm = (w_const_Nm * L_design_m * L_design_m) / 8;
  const phiMn_base_Nm = PHI_FLEXURE * Mn_base_est_Nm; 
  const shoredRequired = M_const_Nm > phiMn_base_Nm;

  // B. Horizontal Shear
  let horizontalShearPassed = true;
  let phiVnh_kg = 0;
  
  if (geometry.hasTopping) {
      const unitStrength_MPa = geometry.isRoughSurface ? 0.55 : 0.20;
      const bv_m = 1.0; 
      const Vnh_N = unitStrength_MPa * 1000000 * bv_m * d_composite_m;
      const phiVnh_N = 0.75 * Vnh_N;
      phiVnh_kg = phiVnh_N * N_TO_KG;
      horizontalShearPassed = phiVnh_N >= critical_Vu_N;
  }

  // C. Shrinkage Mesh
  let minMeshArea = 0;
  let suggestedMesh = '';
  if (geometry.hasTopping) {
      const h_top_cm = effectiveToppingThickness_m * 100;
      minMeshArea = 0.0018 * 100 * h_top_cm; // cm2/m
      
      // Updated Mesh Logic
      if (minMeshArea <= 1.31) suggestedMesh = 'Q131 (Ø5 c/15)';
      else if (minMeshArea <= 1.88) suggestedMesh = 'Q188 (Ø6 c/15)';
      else if (minMeshArea <= 3.35) suggestedMesh = 'Q335 (Ø8 c/15)';
      else if (minMeshArea <= 5.24) suggestedMesh = 'Q524 (Ø10 c/15)';
      else suggestedMesh = 'Especial (>Q524)';
  }

  // --- 7. FORMAT RESULTS ---

  const M_ultimate_kgm = M_ultimate_Nm * N_TO_KG; 
  const phiMn_final_kgm = phiMn_final_Nm * N_TO_KG;
  const critical_Vu_kg = critical_Vu_N * N_TO_KG;
  const critical_phiVn_kg = critical_phiVn_N * N_TO_KG;

  // Los momentos admisibles de la ficha SHAP son de servicio: (peso + sobrecarga)·L²/8 <= Madm, sin mayorar.
  // Con capa de compresión la ficha solo da el Madm compuesto de SHAP 30; para SHAP 60/120 queda N/A.
  const madmToppingKgm = geometry.hasTopping
    ? slab.madmTopping?.find((t) => t.maxSpan === undefined || L_clear_m <= t.maxSpan)?.madm
    : undefined;
  const serviceLimitKgm = geometry.hasTopping ? madmToppingKgm : slab.madm;
  const M_service_kgm = M_service_Nm * N_TO_KG;
  const serviceCheck: VerificationCheck = serviceLimitKgm === undefined
    ? {
        label: "Servicio (M vs Madm del catálogo)",
        value: M_service_kgm,
        limit: M_adm_base_Nm * N_TO_KG,
        unit: "kgm",
        passed: true,
        type: 'max',
        info: "N/A (con capa)"
      }
    : {
        label: geometry.hasTopping ? "Servicio (M vs Madm con capa, ficha SHAP 30)" : "Servicio (M vs Madm del catálogo)",
        value: M_service_kgm,
        limit: serviceLimitKgm,
        unit: "kgm",
        passed: M_service_kgm <= serviceLimitKgm,
        type: 'max',
        info: M_service_kgm > serviceLimitKgm ? "Supera el Madm del catálogo" : undefined
      };

  // SHAP 30 se fabrica en longitudes estándar por serie. La tabla de luces de la ficha toma pieza = luz libre + 0,20 m
  // (sus luces máximas topan en 3,30, 4,30 y 5,30 m para piezas de 3,50, 4,40 y 5,50 m).
  const pieceLength_m = L_clear_m + 0.20;
  const pieceLengthCheck: VerificationCheck | undefined = slab.pieceLength && {
    label: "Longitud estándar de la serie",
    value: pieceLength_m,
    limit: slab.pieceLength.max,
    unit: "m",
    passed: pieceLength_m <= slab.pieceLength.max + 1e-9,
    type: 'max',
    info: pieceLength_m > slab.pieceLength.max + 1e-9 ? "Pieza más larga que la serie: usar otra serie o consultar a SHAP" : undefined
  };

  const warnings: string[] = [];
  if (slab.pieceLength && pieceLength_m < slab.pieceLength.min - 1e-9) {
    warnings.push(`La serie ${slab.seriesLabel} se fabrica de ${slab.pieceLength.min.toFixed(2)} a ${slab.pieceLength.max.toFixed(2)} m; la pieza de ${pieceLength_m.toFixed(2)} m corresponde a una serie menor.`);
  }
  if (geometry.hasTopping) {
    if (effectiveToppingThickness_m < SHAP_TOPPING.minThickness - 1e-9 || effectiveToppingThickness_m > SHAP_TOPPING.maxThickness + 1e-9) {
      warnings.push("La ficha SHAP indica capa de compresión de 4 a 6 cm.");
    }
    if (effectiveToppingThickness_m > SHAP_TOPPING.maxThickness + 1e-9) {
      warnings.push("Capa de más de 6 cm: llenar por capas de 5 cm dejando endurecer cada una, o apuntalar la losa (ficha SHAP).");
    }
    if ((materials?.concreteGrade ?? 25) < SHAP_TOPPING.minConcrete) {
      warnings.push("La ficha SHAP pide hormigón H20 o superior para la capa de compresión.");
    }
  } else if ((L_clear_m * 100) / slab.thickness > 40) {
    warnings.push("Luz/espesor > 40 sin capa armada: con pisos rígidos hacer una junta de contracción de 5 a 10 mm sobre el centro de la viga de apoyo (ficha SHAP).");
  }

  const checks: VerificationCheck[] = [
    {
      label: "Flexión (Mu vs φMn)",
      value: M_ultimate_kgm,
      limit: phiMn_final_kgm,
      unit: "kgm",
      passed: phiMn_final_kgm >= M_ultimate_kgm,
      type: 'max'
    },
    {
      label: "Corte Vertical (Vu vs φVn)",
      value: critical_Vu_kg,
      limit: critical_phiVn_kg,
      unit: "kg",
      passed: critical_phiVn_kg >= critical_Vu_kg,
      type: 'max',
      estimated: true,
      info: critical_phiVn_kg < critical_Vu_kg ? "Requiere macizado" : undefined
    },
    {
      label: "Corte Horizontal (Rasante)",
      value: critical_Vu_kg, 
      limit: phiVnh_kg,
      unit: "kg",
      passed: !geometry.hasTopping || horizontalShearPassed,
      type: 'max',
      info: (!geometry.hasTopping) ? "N/A" : (!horizontalShearPassed ? "Falla adherencia" : undefined)
    },
    {
      label: "Etapa Constructiva",
      value: M_const_Nm * N_TO_KG,
      limit: phiMn_base_Nm * N_TO_KG,
      unit: "kgm",
      passed: !geometry.hasTopping || !shoredRequired,
      type: 'max',
      info: geometry.hasTopping && shoredRequired ? "REQUIERE PUNTALES" : "Autoportante"
    },
    {
      label: "Flecha Activa",
      value: delta_active_m * 100, // Display SIGNED value
      limit: (L_def * 100) / 480,
      unit: "cm",
      passed: Math.abs(delta_active_m) <= L_def / 480, // Check magnitude vs limit
      type: 'max',
      estimated: true
    },
    serviceCheck
  ];
  if (pieceLengthCheck) checks.push(pieceLengthCheck);

  // --- Voladizo (opcional). Ficha SHAP: siempre con capa de 4 a 6 cm armada, largo máximo según línea, espesor y serie.
  // Armadura superior en la capa: momento negativo en el empotramiento, compresión en el ala inferior de la loseta
  // (H30, 1 m de ancho); corte resistido solo por el hormigón de las almas (sin contar el pretensado, del lado seguro).
  let cantilever: CalculationResult['cantilever'];
  const cv = inputs.cantilever;
  if (cv && cv.length > 0) {
    const limit = shapCantileverLimit(slab.type, slab.thickness, slab.series);
    const lengthOk = geometry.hasTopping && limit !== undefined && cv.length <= limit + 1e-9;
    checks.push({
      label: "Voladizo: longitud (ficha SHAP)",
      value: cv.length,
      limit: limit ?? 0,
      unit: "m",
      passed: lengthOk,
      type: 'max',
      info: !geometry.hasTopping ? "La ficha exige capa de compresión armada en voladizos"
        : limit === undefined ? "La ficha no da límite para esta serie: consultar a SHAP"
        : !lengthOk ? "Supera el voladizo admitido por la ficha" : undefined
    });
    let design;
    if (geometry.hasTopping) {
      const h_cm = slab.thickness + effectiveToppingThickness_m * 100;
      design = designCantilever({
        length: cv.length,
        edgeLoad: cv.edgeLoad,
        wDead: slab.weight + effectiveToppingThickness_m * CONCRETE_DENSITY + loads.deadLoad,
        wLive: loads.liveLoad,
        hTotal: h_cm,
        bComp: 100,
        fcComp: f_c_slab_MPa,
        shearArea: slab.webWidth * (h_cm - 3),
        fcShear: f_c_slab_MPa,
      });
      checks.push({
        label: "Voladizo: flexión negativa (Mu vs φMn)",
        value: design.Mu,
        limit: design.phiMn,
        unit: "kgm",
        passed: design.sectionOk && design.Mu <= design.phiMn,
        type: 'max',
        info: design.sectionOk ? undefined : "La sección no alcanza: aumentar el espesor"
      });
      checks.push({
        label: "Voladizo: corte en el empotramiento (Vu vs φVc)",
        value: design.Vu,
        limit: design.phiVc,
        unit: "kg",
        passed: design.Vu <= design.phiVc,
        type: 'max'
      });
    }
    cantilever = { inputs: cv, limit, design };
  }

  const chartData = [];
  const segments = 40;
  for (let i = 0; i <= segments; i++) {
    const x = (i / segments) * L_design_m;
    const mx_Nm = (w_total_ultimate_Nm * x / 2) * (L_design_m - x);
    const vx_N = w_total_ultimate_Nm * (L_design_m / 2 - x);
    chartData.push({ 
      x: Number(x.toFixed(2)), 
      moment: Number((mx_Nm * N_TO_KG).toFixed(2)), 
      shear: Number((vx_N * N_TO_KG).toFixed(2)) // Return SIGNED value for chart
    });
  }

  const details: CalculationDetails = {
      loads: {
          w_slab: w_slab_self_Nm * N_TO_KG,
          w_topping: w_topping_Nm * N_TO_KG,
          w_dead_add: w_dead_add_Nm * N_TO_KG,
          w_live: w_live_Nm * N_TO_KG,
          w_u: w_total_ultimate_Nm * N_TO_KG
      },
      section: {
          I_base: I_base_m4 * 100000000, 
          I_comp: I_comp_m4 * 100000000, 
          y_bot: y_bot_composite_m * 100, 
          Sb: Sb_m3 * 1000000, 
          Ag: Ag_m2 * 10000, 
          b_eff: (geometry.hasTopping ? 100 * n_ratio : 100), 
          n_ratio: n_ratio
      },
      stress: {
          Pe: P_e_N * N_TO_KG,
          fpc: fpc_MPa,
          fpe: fpe_Pa / 1000000
      },
      coeffs: {
          lambda,
          phi_flexure: PHI_FLEXURE, 
          phi_shear: 0.75
      }
  };

  return {
    slabProperties: slab,
    forces: {
      momentService: M_service_Nm * N_TO_KG,
      momentUltimate: M_ultimate_kgm,
      shearUltimate: V_ultimate_N * N_TO_KG,
      totalLoad: w_total_ultimate_Nm * N_TO_KG
    },
    capacity: {
      baseMadm: M_adm_base_Nm * N_TO_KG,
      compositeMn: Mn_calc_Nm * N_TO_KG,
      phiMn: phiMn_final_kgm
    },
    deflections: {
      camber: delta_fp_m * 100,
      instantDead: (delta_pp_m + delta_top_m + delta_dead_add_m) * 100,
      instantLive: delta_live_m * 100,
      longTerm: (lambda * (delta_sustained_gravity_m - delta_fp_m)) * 100,
      totalDeflection: delta_total_final_m * 100,
      activeDeflection: delta_active_m * 100,
      limits: {
        l240: (L_def * 100) / 240,
        l480: (L_def * 100) / 480
      }
    },
    composite: {
        shoredRequired,
        horizontalShearPassed,
        minMeshArea,
        suggestedMesh
    },
    shearData,
    checks,
    warnings,
    cantilever,
    chartData,
    details
  };
};