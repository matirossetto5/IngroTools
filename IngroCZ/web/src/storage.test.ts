import { describe, expect, it } from 'vitest';
import { normalizarEstado } from './storage';
import { ESTADO_INICIAL } from './types';

describe('normalizarEstado', () => {
  it('vuelve a los valores iniciales con basura', () => {
    expect(normalizarEstado(null)).toEqual(ESTADO_INICIAL);
    expect(normalizarEstado('x')).toEqual(ESTADO_INICIAL);
  });
  it('conserva datos e hipótesis válidos y descarta lo que no es texto', () => {
    const e = normalizarEstado({
      tipologia: 'lateral', datos: { lateral: { separacion_porticos_m: '5', n_tillas: 3 } },
      hipotesis: { lateral: [{ tipo: 'D', valor_ton: '0.01', raro: 7 }], vacia: [] },
    });
    expect(e.tipologia).toBe('lateral');
    expect(e.datos.lateral).toEqual({ separacion_porticos_m: '5' });
    expect(e.hipotesis.lateral).toEqual([{ tipo: 'D', valor_ton: '0.01' }]);
    expect(e.hipotesis.vacia).toBeUndefined();
  });
});
