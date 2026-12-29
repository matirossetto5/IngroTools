// Combinaciones de carga con permanentes y sobrecarga de uso (CIRSOC 101-2025, 2.3.2): 1,4·D y 1,2·D + 1,6·L.
export const combinacionUltima = (D: number, L: number): number => Math.max(1.4 * D, 1.2 * D + 1.6 * L);
export const nombreCombinacion = (D: number, L: number): string =>
  (1.4 * D > 1.2 * D + 1.6 * L ? "1,4·D" : "1,2·D + 1,6·L");
