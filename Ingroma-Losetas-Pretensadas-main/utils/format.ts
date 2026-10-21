// Números para las memorias de cálculo, con coma decimal (es-AR): 1234,5 · 24.422 · 0,694.
export const fmt = (x: number, decimals = 0): string =>
  Number.isFinite(x)
    ? x.toLocaleString("es-AR", { minimumFractionDigits: decimals, maximumFractionDigits: decimals })
    : "—";
