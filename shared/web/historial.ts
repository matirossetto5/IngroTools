// Deshacer y rehacer: pilas de estados anteriores y posteriores. Lo que se tipea seguido cuenta como un solo paso.
const MAXIMO = 100;
const PAUSA_MS = 700;

export type Historial<E> = { actual: E; pasado: E[]; futuro: E[]; ultimo: number };

export const nuevoHistorial = <E,>(actual: E): Historial<E> => ({ actual, pasado: [], futuro: [], ultimo: 0 });

export const anotar = <E,>(h: Historial<E>, nuevo: E, ahora: number): Historial<E> => {
  if (nuevo === h.actual) return h;
  const seguido = h.pasado.length > 0 && ahora - h.ultimo < PAUSA_MS;
  return { actual: nuevo, pasado: seguido ? h.pasado : [...h.pasado, h.actual].slice(-MAXIMO), futuro: [], ultimo: ahora };
};

export const deshacer = <E,>(h: Historial<E>): Historial<E> => (h.pasado.length
  ? { actual: h.pasado[h.pasado.length - 1], pasado: h.pasado.slice(0, -1), futuro: [h.actual, ...h.futuro], ultimo: 0 } : h);

export const rehacer = <E,>(h: Historial<E>): Historial<E> => (h.futuro.length
  ? { actual: h.futuro[0], pasado: [...h.pasado, h.actual], futuro: h.futuro.slice(1), ultimo: 0 } : h);
