// Reglas puras del formulario genérico: qué se ve según las condiciones de la especificación de `web_api.py`.
import type { Condicion, Seccion } from './types';

export const cumple = (c: Condicion | undefined, v: Record<string, string>): boolean =>
  !c || Object.entries(c).every(([k, vals]) => vals.includes(v[k] ?? ''));

export const seccionVisible = (s: Seccion, v: Record<string, string>): boolean => cumple(s.si, v);
