import { sinTildes } from '@comun/almacen';
import type { Catalogos } from './types';

export const buscarLocalidad = (cat: Catalogos, nombre: string) => {
  const buscado = sinTildes(nombre);
  return cat.localidades.find((l) => sinTildes(l.nombre) === buscado);
};
