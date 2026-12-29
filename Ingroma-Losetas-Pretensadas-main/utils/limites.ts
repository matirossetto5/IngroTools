// Rangos que admite cada dato: los usan los campos de los formularios y la lectura de casos guardados.

export type Rango = readonly [number, number];

const CARGA: Rango = [0, 5000]; // kg/m² o kg/m

export const RANGO = {
  luz: [0.5, 20], // m
  capa: [2, 15], // cm
  carga: CARGA,
  voladizo: [0.1, 5], // m
  separacion: [0.3, 10], // m, entre ejes de apoyos del steel deck
  apoyo: [0, 2], // m, ancho de la viga de apoyo
  sobrecargaPresente: [0, 1000], // kg/m², vibraciones
  luzViga: [1, 40], // m
  anchoPiso: [1, 500], // m
  inercia: [0, 1e7], // cm⁴
  superficie: [0, 1e6], // m²
  borde: [0, 1e5], // m
  desperdicio: [0, 100], // %
} satisfies Record<string, Rango>;

export const enRango = (x: number, [min, max]: Rango): boolean => Number.isFinite(x) && x >= min && x <= max;
