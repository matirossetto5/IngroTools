import { Rango, enRango } from "./limites";

// Números para las memorias de cálculo, con coma decimal (es-AR): 1234,5 · 24.422 · 0,694.
export const fmt = (x: number, decimals = 0): string =>
  Number.isFinite(x)
    ? x.toLocaleString("es-AR", { minimumFractionDigits: decimals, maximumFractionDigits: decimals })
    : "—";

// Con los decimales que hagan falta, hasta `max`: 5 · 17,5
export const fmtMax = (x: number, max = 1): string => (Number.isFinite(x) ? x.toLocaleString("es-AR", { maximumFractionDigits: max }) : "—");

// Valor de una verificación con los decimales que corresponden a su unidad
export const fmtCheck = (x: number, unit: string): string => fmt(x, unit === "% g" ? 3 : unit === "cm" || unit === "m" ? 2 : 0);

// Número escrito en es-AR («1.234,5») o con punto decimal («1234.5»)
export const parseAmount = (text: string): number => {
  let t = text.replace(/[^\d.,-]/g, "");
  if (t.includes(",")) t = t.replace(/\./g, "").replace(",", ".");
  else if (/^\d{1,3}(\.\d{3})+$/.test(t)) t = t.replace(/\./g, ""); // «12.500»: punto de miles
  const x = parseFloat(t);
  return Number.isFinite(x) ? x : NaN;
};

// Número escrito en un campo, si cae en el rango. «1.250» se lee como 1250 o, si no entra en el rango, como 1,25.
export const leerEnRango = (text: string, rango: Rango): number | undefined => {
  const t = text.trim();
  if (!/^\d[\d.,]*$|^[.,]\d+$/.test(t)) return undefined;
  return [parseAmount(t), Number(t.replace(",", "."))].find((x) => enRango(x, rango));
};
