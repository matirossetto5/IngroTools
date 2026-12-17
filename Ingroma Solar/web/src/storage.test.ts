import { describe, expect, it } from 'vitest';
import { normalizarEstado } from './storage';
import { ESTADO_INICIAL } from './types';

describe('normalizarEstado', () => {
  it('vuelve a los valores iniciales con basura', () => {
    expect(normalizarEstado(null)).toEqual(ESTADO_INICIAL);
    expect(normalizarEstado('x')).toEqual(ESTADO_INICIAL);
  });
  it('conserva los datos de texto y descarta lo que no lo es', () => {
    const e = normalizarEstado({ tipologia: 'rapida', datos: { rapida: { consumo_anual: '6000', raro: 7 } } });
    expect(e.datos.rapida).toEqual({ consumo_anual: '6000' });
  });
});
