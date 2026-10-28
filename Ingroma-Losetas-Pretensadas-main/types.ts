import type { CantileverDesign, CantileverInputs } from "./utils/cantilever";

export interface CatalogEntry {
  type: string;
  thickness: number; // cm
  series: number;
  seriesLabel?: string; // etiqueta del fabricante si no es numérica (SHAP 30: A, B, C)
  lines: string[]; // líneas de producto SHAP en las que se fabrica ('SHAP 30', 'SHAP 60', 'SHAP 120')
  weight: number; // kg/m2
  madm: number; // kgm/m (Admissible Moment in kgm)
  mortar?: number; // litros por metro de junta (consumo de mortero, ficha SHAP)
  // Solo SHAP 30: Madm con capa de compresión de la ficha, por tramos de luz libre (el primero cuya luz no se supera;
  // sin maxSpan vale para cualquier luz)
  madmTopping?: Array<{ maxSpan?: number; madm: number }>;
  pieceLength?: { min: number; max: number }; // m, longitudes estándar de la serie (SHAP 30)
  // Advanced properties for deflection & shear
  area: number; // cm2/m (Estimated Area)
  inertia: number; // cm4/m (Gross Inertia)
  prestressForce: number; // kg/m (Effective Prestress Force Pe in kg)
  eccentricity: number; // cm (Eccentricity of strands)
  webWidth: number; // cm (bw: Sum of web thicknesses)
}

export interface Geometry {
  span: number; // meters
  // Width is effectively 1m for calculation purposes or the slab width, 
  // but calculations are per meter width as per table units.
  hasTopping: boolean; // Toggle for compression layer
  toppingThickness: number; // meters (capa de compresión)
  isRoughSurface: boolean; // Rugosidad >= 6mm intencional
}

export interface Materials {
  concreteGrade: number; // MPa (e.g. 21, 25, 30) -> Will be converted to kg/cm2 internally if needed
}

export interface Loads {
  deadLoad: number; // kg/m2 (Carga muerta adicional: pisos, instalaciones)
  liveLoad: number; // kg/m2 (Sobrecarga de uso)
}

export interface InputState {
  selection: {
    line: string; // 'SHAP 30' | 'SHAP 60' | 'SHAP 120'
    type: string;
    series: number;
  };
  geometry: Geometry;
  materials: Materials;
  loads: Loads;
  cantilever?: CantileverInputs; // voladizo en un extremo (opcional)
}

export interface VerificationCheck {
  label: string;
  value: number;
  limit: number;
  unit: string;
  passed: boolean;
  type: 'max' | 'min'; // value < limit (max) or value > limit (min)
  info?: string; // Additional info (e.g. "Requiere macizado")
  estimated?: boolean; // depende de propiedades de sección estimadas (no de la ficha del fabricante): no usar solo para decidir
}

export interface DeflectionData {
  camber: number; // Contraflecha (Up)
  instantDead: number; // Peso propio instantaneo
  instantLive: number; // Sobrecarga instantanea
  longTerm: number; // Deformación diferida total
  totalDeflection: number; // Flecha final total
  activeDeflection: number; // Flecha activa (CIRSOC)
  limits: {
    l240: number;
    l480: number;
  }
}

export interface ShearResultPoint {
  x: number;
  Vu: number; // Ultimate Shear in kg
  phiVn: number; // Design Strength in kg
  Vcw: number; // Web-Shear Strength in kg
  Vci: number; // Flexure-Shear Strength in kg
}

// New Interface for detailed report
export interface CalculationDetails {
    loads: {
        w_slab: number; // kg/m
        w_topping: number; // kg/m
        w_dead_add: number; // kg/m
        w_live: number; // kg/m
        w_u: number; // kg/m (Ultima)
    };
    section: {
        I_base: number; // cm4
        I_comp: number; // cm4
        y_bot: number; // cm
        Sb: number; // cm3
        Ag: number; // cm2
        b_eff: number; // cm
        n_ratio: number;
    };
    stress: {
        Pe: number; // kg
        fpc: number; // MPa
        fpe: number; // MPa (Effective prestress at bottom fiber)
    };
    coeffs: {
        lambda: number;
        phi_flexure: number;
        phi_shear: number;
    }
}

export interface CalculationResult {
  slabProperties: CatalogEntry | undefined;
  forces: {
    momentService: number; // kgm
    momentUltimate: number; // kgm
    shearUltimate: number; // kg
    totalLoad: number; // kg/m
  };
  capacity: {
    baseMadm: number; // kgm (Converted from table)
    compositeMn: number; // kgm (Calculated with topping)
    phiMn: number; // kgm
  };
  composite: {
    shoredRequired: boolean; // Requiere puntales?
    horizontalShearPassed: boolean;
    minMeshArea: number; // cm2/m
    suggestedMesh: string;
  };
  deflections: DeflectionData;
  shearData: ShearResultPoint[];
  checks: VerificationCheck[];
  warnings: string[]; // recomendaciones de la ficha SHAP que no se cumplen (no son verificaciones de resistencia)
  cantilever?: { inputs: CantileverInputs; limit?: number; design?: CantileverDesign };
  chartData: Array<{ x: number; moment: number; shear: number }>;
  details?: CalculationDetails; // Added for the report
}
