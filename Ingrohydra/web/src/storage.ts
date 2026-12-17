import { ESTADO_INICIAL, type Estado } from './types';

const CLAVE = 'ingrohydra-web-v1';

// Mezcla lo guardado con los valores por defecto, así un dato que falte (versión vieja, archivo incompleto) vuelve al inicial.
const mezclar = <T,>(base: T, guardado: unknown): T => {
  if (Array.isArray(base)) return (Array.isArray(guardado) && guardado.length ? guardado : base) as T;
  if (base && typeof base === 'object') {
    const g = (guardado && typeof guardado === 'object' ? guardado : {}) as Record<string, unknown>;
    return Object.fromEntries(Object.entries(base).map(([k, v]) => [k, mezclar(v, g[k])])) as T;
  }
  return (typeof guardado === typeof base ? guardado : base) as T;
};

export const normalizarEstado = (guardado: unknown): Estado => mezclar(ESTADO_INICIAL, guardado);

export const leerEstado = (): Estado => {
  try {
    const t = window.localStorage.getItem(CLAVE);
    return normalizarEstado(t ? JSON.parse(t) : null);
  } catch { return ESTADO_INICIAL; }
};

export const guardarEstado = (e: Estado): void => {
  try { window.localStorage.setItem(CLAVE, JSON.stringify(e)); } catch { /* sin almacenamiento: se sigue igual */ }
};
