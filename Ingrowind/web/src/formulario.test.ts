import { describe, expect, it } from 'vitest';
import { conCiudad } from './formulario';
import type { Catalogos } from './types';

const cat = {
  tipologias: [], personalizado: '(Personalizado)', unidades: [],
  ciudades: { Córdoba: { v: { I: 40, II: 43, III: 45, IV: 46 }, v2005: 45 }, Ushuaia: { v: { I: 50, II: 55, III: 57, IV: 58 }, v2005: null } },
} as Catalogos;

describe('conCiudad', () => {
  it('la ciudad completa V según categoría y norma', () => {
    const v = { ciudad: 'Córdoba', categoria_riesgo: 'III', norma: '2025', v: '1' };
    expect(conCiudad(v, 'ciudad', cat).v).toBe('45.0');
    expect(conCiudad({ ...v, categoria_riesgo: 'II' }, 'categoria_riesgo', cat).v).toBe('43.0');
    expect(conCiudad({ ...v, norma: '2005' }, 'norma', cat).v).toBe('45.0');
    expect(conCiudad({ ...v, ciudad: 'Ushuaia', norma: '2005' }, 'norma', cat).v).toBe('57.0');
    expect(conCiudad({ ...v, ciudad: '(Personalizado)' }, 'ciudad', cat).v).toBe('1');
    expect(conCiudad(v, 'altura', cat).v).toBe('1');
  });
});
