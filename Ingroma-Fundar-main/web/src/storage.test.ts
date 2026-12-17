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
      tipologia: 'combinada', datos: { combinada: { L: '5', B: 3 } },
      hipotesis: { aislada: [{ tipo: 'D', Rz: '-10', raro: 7 }], vacia: [] },
    });
    expect(e.tipologia).toBe('combinada');
    expect(e.datos.combinada).toEqual({ L: '5' });
    expect(e.hipotesis.aislada).toEqual([{ tipo: 'D', Rz: '-10' }]);
    expect(e.hipotesis.vacia).toBeUndefined();
  });
});
