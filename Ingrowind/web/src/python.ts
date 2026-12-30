import { python } from '@comun/python';
import type { Valores } from '@comun/tipologias';
import type { Resultado } from './types';
import type { Escena } from '@comun/camara3d';

export const calcular = (tipo: string, datos: Valores): Promise<Resultado> => python.json('calcular', tipo, JSON.stringify(datos));

export const pedirEscena = (tipo: string, datos: Valores, caso: string, opciones: Valores): Promise<Escena> =>
  python.json('escena', tipo, JSON.stringify(datos), caso, JSON.stringify(opciones));

// Devuelve el SVG del esquema. El primero tarda más: el worker carga matplotlib (unos 9 MB, una sola vez).
export const pedirEsquema = (tipo: string, datos: Valores, caso: string, opciones: Valores): Promise<string> =>
  python.llamar('esquema', tipo, JSON.stringify(datos), caso, JSON.stringify(opciones));
