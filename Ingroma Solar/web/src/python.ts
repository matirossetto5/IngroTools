import { python } from '@comun/python';
import type { Valores } from '@comun/tipologias';
import type { Resultado } from './types';

export const calcular = (tipo: string, datos: Valores, clima: unknown): Promise<Resultado> =>
  python.json('calcular', tipo, JSON.stringify({ datos, clima }));
