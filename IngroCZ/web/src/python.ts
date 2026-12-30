import { pedirArchivo, type Formato } from '@comun/exportar';
import type { Identificacion } from '@comun/obra';
import { python } from '@comun/python';
import type { Hipotesis, Valores } from '@comun/tipologias';
import type { Resultado } from './types';

export const calcular = (tipo: string, datos: Valores, hipotesis: Hipotesis[]): Promise<Resultado> =>
  python.json('calcular', tipo, JSON.stringify({ datos, hipotesis }));

export const exportar = (formato: Formato, tipo: string, datos: Valores, hipotesis: Hipotesis[], ident: Identificacion): Promise<Blob> =>
  pedirArchivo(formato, { tipo, datos, hipotesis, ident });
