import { aPng, pedirArchivo, type Formato } from '@comun/exportar';
import type { Identificacion } from '@comun/obra';
import { python } from '@comun/python';
import type { Pestana, Resultado } from './types';

export const calcular = (pestana: Pestana, datos: unknown): Promise<Resultado> => python.json('calcular', pestana, JSON.stringify(datos));

export type MemoriaCompleta = { ok: boolean; error?: string; memoria_html?: string; memoria_txt?: string };
export const memoriaCompleta = (datos: unknown): Promise<MemoriaCompleta> => python.json('memoria', JSON.stringify(datos));

/** Las pestañas que van en una memoria: el nombre de cada una y su resultado. */
export type Parte = { nombre: string; r: Resultado };
export const pedidoMemoria = (identificacion: Identificacion, partes: Parte[]) =>
  ({ identificacion, memorias: partes.map(({ nombre, r }) => [nombre, r.segmentos]) });

/** La memoria en PDF o Word, con los esquemas (que Python recibe ya dibujados). */
export const exportar = async (formato: Formato, identificacion: Identificacion, partes: Parte[]): Promise<Blob> => {
  const figuras: Record<string, [string, string][]> = {};
  for (const { nombre, r } of partes) {
    figuras[nombre] = await Promise.all((r.esquemas ?? []).map(async (e): Promise<[string, string]> => [e.titulo, await aPng({ svg: e.svg })]));
  }
  return pedirArchivo(formato, { ...pedidoMemoria(identificacion, partes), figuras });
};
