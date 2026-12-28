import type { Valores } from '@comun/tipologias';
import type { Catalogos } from './types';

// Con una ciudad elegida, V sale de la tabla de la Fig. 1.5-1D según la categoría de riesgo; con la norma 2005, de la
// tabla de la 2005 (`FormularioBase._on_ciudad_o_riesgo`). Se recalcula al cambiar ciudad, categoría o norma.
export const conCiudad = (v: Valores, cambio: string, cat: Catalogos): Valores => {
  if (!['ciudad', 'categoria_riesgo', 'norma'].includes(cambio)) return v;
  const c = cat.ciudades[v.ciudad ?? ''];
  if (!c) return v;
  if (v.norma === '2005' && c.v2005 != null) return { ...v, v: c.v2005.toFixed(1) };
  const vel = c.v[v.categoria_riesgo ?? 'II'];
  return vel == null ? v : { ...v, v: vel.toFixed(1) };
};
