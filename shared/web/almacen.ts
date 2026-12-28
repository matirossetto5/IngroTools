// Guardado en el navegador (localStorage) y limpieza de lo que se lee: un dato viejo, incompleto o de otro tipo vuelve al
// valor inicial, nunca rompe la pantalla.
export type Objeto = Record<string, unknown>;

export const objeto = (x: unknown): Objeto => (x && typeof x === 'object' && !Array.isArray(x) ? x as Objeto : {});
export const texto = (x: unknown, defecto: string): string => (typeof x === 'string' ? x : defecto);
export const soloTextos = (x: unknown): Record<string, string> =>
  Object.fromEntries(Object.entries(objeto(x)).filter((e): e is [string, string] => typeof e[1] === 'string'));

// Para comparar nombres escritos a mano: «cordoba» es «Córdoba».
export const sinTildes = (t: string): string => t.normalize('NFD').replace(/\p{M}/gu, '').trim().toLowerCase();

// Mezcla lo guardado con los valores por defecto. En las listas, cada elemento se completa con el primero de la lista inicial;
// un objeto inicial vacío es un diccionario de textos y se toma entero.
export const mezclar = <T,>(base: T, guardado: unknown): T => {
  if (Array.isArray(base)) {
    if (!Array.isArray(guardado) || !guardado.length) return base;
    return (base.length ? guardado.map((g) => mezclar(base[0], g)) : guardado) as T;
  }
  if (base && typeof base === 'object') {
    const g = objeto(guardado);
    if (!Object.keys(base).length) return soloTextos(guardado) as T;
    return Object.fromEntries(Object.entries(base).map(([k, v]) => [k, mezclar(v, g[k])])) as T;
  }
  return (typeof guardado === typeof base ? guardado : base) as T;
};

export const leerLocal = (clave: string): unknown => {
  try {
    const t = window.localStorage.getItem(clave);
    return t ? JSON.parse(t) : null;
  } catch { return null; }
};

export const guardarLocal = (clave: string, valor: unknown): void => {
  try { window.localStorage.setItem(clave, JSON.stringify(valor)); } catch { /* sin almacenamiento: se sigue igual */ }
};

export const borrarLocal = (clave: string): void => {
  try { window.localStorage.removeItem(clave); } catch { /* ídem */ }
};
