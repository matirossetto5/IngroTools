import { ESTADO_INICIAL, type Estado } from './types';

const CLAVE = 'ingrocz-web-v1';

const texto = (x: unknown, defecto: string): string => (typeof x === 'string' ? x : defecto);
const soloTextos = (d: unknown): Record<string, string> =>
  Object.fromEntries(Object.entries((d && typeof d === 'object' ? d : {}) as Record<string, unknown>)
    .filter(([, v]) => typeof v === 'string') as [string, string][]);

// Lo guardado se valida campo por campo: un archivo viejo o incompleto vuelve a los valores iniciales en lo que falte.
export const normalizarEstado = (g: unknown): Estado => {
  const o = (g && typeof g === 'object' ? g : {}) as Record<string, unknown>;
  const ident = (o.ident && typeof o.ident === 'object' ? o.ident : {}) as Record<string, unknown>;
  const datos: Estado['datos'] = {};
  if (o.datos && typeof o.datos === 'object') {
    for (const [tipo, d] of Object.entries(o.datos as Record<string, unknown>)) datos[tipo] = soloTextos(d);
  }
  const hipotesis: Estado['hipotesis'] = {};
  if (o.hipotesis && typeof o.hipotesis === 'object') {
    for (const [tipo, filas] of Object.entries(o.hipotesis as Record<string, unknown>)) {
      if (Array.isArray(filas) && filas.length) hipotesis[tipo] = filas.map(soloTextos);
    }
  }
  return {
    tipologia: texto(o.tipologia, ESTADO_INICIAL.tipologia),
    ident: Object.fromEntries(Object.entries(ESTADO_INICIAL.ident).map(([k, v]) => [k, texto(ident[k], v)])) as Estado['ident'],
    datos,
    hipotesis,
  };
};

export const leerEstado = (): Estado => {
  try {
    const t = window.localStorage.getItem(CLAVE);
    return normalizarEstado(t ? JSON.parse(t) : null);
  } catch { return ESTADO_INICIAL; }
};

export const guardarEstado = (e: Estado): void => {
  try { window.localStorage.setItem(CLAVE, JSON.stringify(e)); } catch { /* sin almacenamiento: se sigue igual */ }
};
