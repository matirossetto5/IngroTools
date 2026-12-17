// Reglas puras del formulario genérico: qué se ve, qué se calcula y cómo la ciudad completa V (igual que el escritorio).
import type { Catalogos, Condicion, Seccion } from './types';

export const cumple = (c: Condicion | undefined, v: Record<string, string>): boolean =>
  !c || Object.entries(c).every(([k, vals]) => vals.includes(v[k] ?? ''));

const num = (t: string | undefined): number | null => {
  const x = Number(String(t ?? '').trim().replace(',', '.'));
  return String(t ?? '').trim() === '' || Number.isNaN(x) ? null : x;
};

export const seccionVisible = (s: Seccion, v: Record<string, string>): boolean => {
  if (!cumple(s.si, v)) return false;
  if (!s.si_altura) return true;
  const h = num(v.altura);
  if (s.si_altura.max !== undefined) return h === null || h <= s.si_altura.max;
  if (s.si_altura.min !== undefined) return h !== null && h > s.si_altura.min;
  return true;
};

// Con una ciudad elegida, V sale de la tabla de la Fig. 1.5-1D según la categoría de riesgo; con la norma 2005, de la
// tabla de la 2005 (`FormularioBase._on_ciudad_o_riesgo`). Se recalcula al cambiar ciudad, categoría o norma.
export const conCiudad = (v: Record<string, string>, cambio: string, cat: Catalogos): Record<string, string> => {
  if (!['ciudad', 'categoria_riesgo', 'norma'].includes(cambio)) return v;
  const c = cat.ciudades[v.ciudad ?? ''];
  if (!c) return v;
  if (v.norma === '2005' && c.v2005 != null) return { ...v, v: c.v2005.toFixed(1) };
  const vel = c.v[v.categoria_riesgo ?? 'II'];
  return vel == null ? v : { ...v, v: vel.toFixed(1) };
};
