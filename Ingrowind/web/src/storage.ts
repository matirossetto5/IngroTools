import { objeto, texto } from '@comun/almacen';
import type { Definicion } from '@comun/documento';
import { conUltimaObra } from '@comun/obra';
import { normalizarTipologias, sinPestana } from '@comun/tipologias';
import { ESTADO_INICIAL, type Estado } from './types';

export const normalizarEstado = (g: unknown): Estado =>
  ({ ...normalizarTipologias(ESTADO_INICIAL, g), unidad: texto(objeto(g).unidad, ESTADO_INICIAL.unidad) });

export const DOCUMENTO: Definicion<Estado> = {
  app: 'ingrowind', clave: 'ingrowind-web-v1', inicial: ESTADO_INICIAL, normalizar: normalizarEstado,
  obra: (e) => e.ident.Obra, contenido: sinPestana, empezar: conUltimaObra,
};
