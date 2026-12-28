import type { Definicion } from '@comun/documento';
import { normalizarTipologias, sinPestana } from '@comun/tipologias';
import { ESTADO_INICIAL, type Estado } from './types';

export const DOCUMENTO: Definicion<Estado> = {
  app: 'solar', clave: 'solar-web-v1', inicial: ESTADO_INICIAL, normalizar: (g) => normalizarTipologias(ESTADO_INICIAL, g),
  obra: (e) => e.datos.rapida?.cliente || e.datos.rapida?.lugar || '', contenido: sinPestana,
};
