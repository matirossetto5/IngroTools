import { GoogleGenAI } from "@google/genai";
import { CalculationResult, InputState } from "../types";
import { designation } from "../constants";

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
    - Capacidad Nominal ${inputs.geometry.hasTopping ? "Compuesta" : "Individual"}: ${results.capacity.compositeMn.toFixed(0)} kgm
    - Flecha Activa: ${results.deflections.activeDeflection.toFixed(2)} cm (Límite L/480: ${results.deflections.limits.l480.toFixed(2)} cm)
    
    **Estado:** ${results.checks.every(c => c.passed) ? "APROBADO" : "FALLA"}

    **Consulta:** ${userQuery || "Analiza si la loseta seleccionada es adecuada."}
  `;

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