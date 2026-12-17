import { ESTADO_INICIAL, type Estado } from './types';

const CLAVE = 'ingrowind-web-v1';

const texto = (x: unknown, defecto: string): string => (typeof x === 'string' ? x : defecto);

// Lo guardado se valida campo por campo: un archivo viejo o incompleto vuelve a los valores iniciales en lo que falte.
// Los datos de cada tipología son textos (como en el escritorio); los defectos los pone Python al calcular.
export const normalizarEstado = (g: unknown): Estado => {
  const o = (g && typeof g === 'object' ? g : {}) as Record<string, unknown>;
  const ident = (o.ident && typeof o.ident === 'object' ? o.ident : {}) as Record<string, unknown>;
  const datos: Estado['datos'] = {};
  if (o.datos && typeof o.datos === 'object') {
    for (const [tipo, d] of Object.entries(o.datos as Record<string, unknown>)) {
      if (!d || typeof d !== 'object') continue;
      datos[tipo] = Object.fromEntries(Object.entries(d as Record<string, unknown>)
        .filter(([, v]) => typeof v === 'string') as [string, string][]);
    }
  }
  return {
    tipologia: texto(o.tipologia, ESTADO_INICIAL.tipologia),
    unidad: texto(o.unidad, ESTADO_INICIAL.unidad),
    ident: Object.fromEntries(Object.entries(ESTADO_INICIAL.ident).map(([k, v]) => [k, texto(ident[k], v)])) as Estado['ident'],
    datos,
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
