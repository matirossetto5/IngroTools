import type { Definicion } from '@comun/documento';
import { conUltimaObra } from '@comun/obra';
import { normalizarTipologias, sinPestana } from '@comun/tipologias';
import { ESTADO_INICIAL, type Estado } from './types';

export const DOCUMENTO: Definicion<Estado> = {
  app: 'ingrocz', clave: 'ingrocz-web-v1', inicial: ESTADO_INICIAL, normalizar: (g) => normalizarTipologias(ESTADO_INICIAL, g),
  obra: (e) => e.ident.Obra, contenido: sinPestana, empezar: conUltimaObra,
};
