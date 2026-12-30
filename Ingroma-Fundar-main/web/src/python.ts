import { pedirArchivo, type Formato } from '@comun/exportar';
import type { Identificacion } from '@comun/obra';
import { python } from '@comun/python';
import type { Hipotesis, Valores } from '@comun/tipologias';
import type { Resultado } from './types';

export const calcular = (tipo: string, datos: Valores, hipotesis: Hipotesis[]): Promise<Resultado> =>
  python.json('calcular', tipo, JSON.stringify({ datos, hipotesis }));

// Al cambiar la cantidad de columnas de la base combinada, completa las columnas nuevas (como el escritorio).
export const ajustar = (tipo: string, datos: Valores, nAnterior: string): Promise<Valores> =>
  python.json('ajustar', tipo, JSON.stringify(datos), nAnterior);

// SVG de una vista de esquemas (la primera vez el worker carga matplotlib). En la vista 3D se puede girar el modelo.
export const pedirEsquema = async (tipo: string, datos: Valores, hipotesis: Hipotesis[], vista: string, giro?: { elev: number; azim: number }): Promise<string> => {
  const r = await python.json<{ ok: boolean; error?: string; svg: string }>('esquema', tipo, JSON.stringify({ datos, hipotesis }), vista, JSON.stringify(giro ?? {}));
  if (!r.ok) throw new Error(r.error);
  return r.svg;
};

export const exportar = (formato: Formato, tipo: string, datos: Valores, hipotesis: Hipotesis[], ident: Identificacion): Promise<Blob> =>
  pedirArchivo(formato, { tipo, datos, hipotesis, ident });
