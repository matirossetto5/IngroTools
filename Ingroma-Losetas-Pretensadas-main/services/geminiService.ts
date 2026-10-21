import { GoogleGenAI } from "@google/genai";
import { CalculationResult, InputState } from "../types";
import { designation } from "../constants";
import { SteelDeckInputs, SteelDeckResult } from "../utils/steelDeck";

export const analyzeStructureWithAI = async (
  inputs: InputState,
  results: CalculationResult,
  userQuery?: string
): Promise<string> => {
  // La clave la inyecta el lanzador de escritorio (run_local.py) en runtime;
  // nunca queda dentro del bundle compilado.
  const apiKey: string | undefined = (window as any).__INGRO_ENV__?.GEMINI_API_KEY;
  if (!apiKey) {
    return "Error: API Key no configurada.";
  }
  
  // Guard for safety if no slab selected
  if (!results.slabProperties) return "No hay loseta seleccionada.";

  const ai = new GoogleGenAI({ apiKey });
  
  const toppingInfo = inputs.geometry.hasTopping 
    ? `${inputs.geometry.toppingThickness * 100} cm (Hormigón H${inputs.materials?.concreteGrade || 25})`
    : "NO CONSIDERA (Sin capa de compresión)";

  const context = `
    Actúa como un ingeniero civil experto. Estás verificando losas huecas pretensadas SHAP (ficha técnica LHP rev. 0.7).
    
    **Datos de la Loseta:**
    - Designación: ${designation(inputs.selection.line, results.slabProperties)}
    - Serie de Refuerzo: ${results.slabProperties.seriesLabel ?? results.slabProperties.series}
    - Altura Base: ${results.slabProperties.thickness} cm
    - Capa de Compresión: ${toppingInfo}
    - Luz de Cálculo: ${inputs.geometry.span} m
    
    **Cargas:**
    - Muerta Adicional: ${inputs.loads.deadLoad} kg/m2
    - Peso Capa Compresión: ${(inputs.geometry.hasTopping ? inputs.geometry.toppingThickness * 2400 : 0).toFixed(0)} kg/m2
    - Viva: ${inputs.loads.liveLoad} kg/m2

    **Resultados:**
    - Momento Último: ${results.forces.momentUltimate.toFixed(0)} kgm
    - Capacidad (Base Tabla): ${results.capacity.baseMadm.toFixed(0)} kgm
    - Capacidad Nominal ${inputs.geometry.hasTopping ? "Compuesta" : "Individual"}: ${results.capacity.compositeMn.toFixed(0)} kgm (φMn = ${results.capacity.phiMn.toFixed(0)} kgm, φ = 0,9)
    - Flecha Activa: ${results.deflections.activeDeflection.toFixed(2)} cm (Límite L/480: ${results.deflections.limits.l480.toFixed(2)} cm)
    
    **Estado:** ${results.checks.every(c => c.passed) ? "APROBADO" : "FALLA"}

    **Consulta:** ${userQuery || "Analiza si la loseta seleccionada es adecuada."}
  `;

  return askGemini(ai, context);
};

const askGemini = async (ai: GoogleGenAI, context: string): Promise<string> => {
  try {
    const response = await ai.models.generateContent({
      model: 'gemini-3-flash-preview',
      contents: context,
    });
    return response.text || "No response.";
  } catch (error) {
    console.error("Gemini API Error:", error);
    return "Error de conexión con IA.";
  }
};

export const analyzeSteelDeckWithAI = async (
  inputs: SteelDeckInputs,
  results: SteelDeckResult,
  userQuery?: string
): Promise<string> => {
  const apiKey: string | undefined = (window as any).__INGRO_ENV__?.GEMINI_API_KEY;
  if (!apiKey) {
    return "Error: API Key no configurada.";
  }
  if (!results.valid) return results.error ?? "Datos inválidos.";

  const ai = new GoogleGenAI({ apiKey });
  const checks = results.checks
    .map(c => `    - ${c.label}: ${c.value.toFixed(c.unit === 'cm' || c.unit === '% g' ? 3 : 0)} / ${c.limit.toFixed(c.unit === 'cm' || c.unit === '% g' ? 3 : 0)} ${c.unit} → ${c.passed ? 'VERIFICA' : 'NO VERIFICA'}`)
    .join("\n");

  const context = `
    Actúa como un ingeniero civil experto. Estás verificando una losa con placa colaborante (steel deck) Alcor 75,
    según el manual técnico del fabricante (tablas SDI C-2011, H21) y verificaciones complementarias SDI C-2017 / CIRSOC 201.

    **Datos:**
    - Calibre ${inputs.gauge} (chapa ${results.section.t} mm), ${inputs.topping} mm de hormigón sobre la cresta (losa de ${results.totalThickness} mm), H${inputs.concreteGrade}
    - Conectores de corte: ${inputs.connectors ? "sí, Ø 3/4\" por valle" : "no"}
    - Separación entre apoyos: ${inputs.span} m entre ejes; tramos continuos al hormigonar: ${inputs.spans}
    - Peso propio del sistema: ${results.systemWeight.toFixed(1)} kg/m2
    - Muerta adicional: ${inputs.deadLoad} kg/m2; sobrecarga de uso: ${inputs.liveLoad} kg/m2${inputs.pointLoads ? " (con cargas puntuales: +30 %)" : ""}

    **Resultados:**
${checks}
    - Apuntalamiento: ${results.unshored.required ? `${results.unshored.shoreLines} línea(s) de puntales por tramo` : "no requiere"}
    - Advertencias: ${results.warnings.join(" ") || "ninguna"}

    **Consulta:** ${userQuery || "Analiza si la losa es adecuada y si conviene otro calibre, espesor o el uso de conectores."}
  `;

  return askGemini(ai, context);
};