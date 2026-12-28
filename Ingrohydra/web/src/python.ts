import { python } from '@comun/python';
import type { Pestana, Resultado } from './types';

export const calcular = (pestana: Pestana, datos: unknown): Promise<Resultado> => python.json('calcular', pestana, JSON.stringify(datos));

export type MemoriaCompleta = { ok: boolean; error?: string; memoria_html?: string; memoria_txt?: string };
export const memoriaCompleta = (datos: unknown): Promise<MemoriaCompleta> => python.json('memoria', JSON.stringify(datos));
