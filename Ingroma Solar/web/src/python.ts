import { aPng, pedirArchivo, type Formato } from '@comun/exportar';
import { python } from '@comun/python';
import type { Valores } from '@comun/tipologias';
import type { Oferta, Resultado } from './types';

export const calcular = (tipo: string, datos: Valores, clima: unknown): Promise<Resultado> =>
  python.json('calcular', tipo, JSON.stringify({ datos, clima }));

/** La propuesta de una opción en PDF o Word, con sus gráficos (que Python recibe ya dibujados). */
export const exportar = async (formato: Formato, datos: Valores, clima: unknown, oferta: Oferta): Promise<Blob> => {
  const figuras = await Promise.all((oferta.graficos ?? []).map(async (g) => [g.titulo, await aPng(g)]));
  return pedirArchivo(formato, { datos, clima, oferta: oferta.nombre, figuras });
};
