// Alvéolos con los que se dibuja una losa SHAP. La ficha no los acota: se toman los que dan el área de hormigón que sale
// del peso propio.

import type { CatalogEntry } from "../types";

export const slabWidth = (line: string): number => (line === "SHAP 120" ? 1.2 : 0.6); // m

// Ancho a del alvéolo (forma de estadio) de área A y alto c. Vertical, a ≤ c: k·a² − c·a + A = 0 con k = 1 − π/4.
// Si A supera el círculo de diámetro c (losas finas), horizontal: A = c·(a − c) + π·c²/4.
export const voidWidth = (A: number, c: number): number => {
  if (A > (Math.PI * c * c) / 4) return (A - (Math.PI * c * c) / 4) / c + c;
  const k = 1 - Math.PI / 4;
  return (c - Math.sqrt(c * c - 4 * k * A)) / (2 * k);
};

/** Medidas en cm: alto h, ancho b, n alvéolos cada `pitch`, de ancho a y alto c. */
export const shapSectionGeometry = (slab: CatalogEntry, width: number) => {
  const h = slab.thickness;
  const b = width * 100;
  const n = Math.max(3, Math.round(b / 12)); // un alvéolo cada ~12 cm (la ficha dibuja 5 en la SHAP 60)
  const pitch = b / n;
  const voidArea = Math.max(0, (b * h - (slab.area * b) / 100) / n);
  const c = Math.min(Math.max(h - 4, h * 0.55), h * 0.75); // alas de 2 cm o más
  return { h, b, n, pitch, a: Math.min(voidWidth(voidArea, c), pitch - 2.5), c };
};
