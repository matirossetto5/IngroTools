import { python } from '@comun/python';
import type { Hipotesis, Valores } from '@comun/tipologias';
import type { Resultado } from './types';

export const calcular = (tipo: string, datos: Valores, hipotesis: Hipotesis[]): Promise<Resultado> =>
  python.json('calcular', tipo, JSON.stringify({ datos, hipotesis }));
