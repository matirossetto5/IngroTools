import { mezclar } from '@comun/almacen';
import type { Definicion } from '@comun/documento';
import { conUltimaObra } from '@comun/obra';
import { ESTADO_INICIAL, type Estado } from './types';

// Mezcla lo guardado con los valores por defecto, así un dato que falte (versión vieja, archivo incompleto) vuelve al inicial.
export const normalizarEstado = (guardado: unknown): Estado => mezclar(ESTADO_INICIAL, guardado);

export const DOCUMENTO: Definicion<Estado> = {
  app: 'ingrohydra', clave: 'ingrohydra-web-v1', inicial: ESTADO_INICIAL, normalizar: normalizarEstado,
  obra: (e) => e.ident.Obra, empezar: conUltimaObra,
};
