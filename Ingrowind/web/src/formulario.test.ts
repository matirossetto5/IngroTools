import { describe, expect, it } from 'vitest';
import { conCiudad, cumple, seccionVisible } from './formulario';
import type { Catalogos } from './types';

const cat = {
  tipologias: [], personalizado: '(Personalizado)', unidades: [],
  ciudades: { Córdoba: { v: { I: 40, II: 43, III: 45, IV: 46 }, v2005: 45 }, Ushuaia: { v: { I: 50, II: 55, III: 57, IV: 58 }, v2005: null } },
} as Catalogos;

describe('formulario', () => {
  it('las condiciones piden todas las claves', () => {
    expect(cumple(undefined, {})).toBe(true);
    expect(cumple({ norma: ['2005'], ciudad: ['(Personalizado)'] }, { norma: '2005', ciudad: '(Personalizado)' })).toBe(true);
    expect(cumple({ norma: ['2005'], ciudad: ['(Personalizado)'] }, { norma: '2005', ciudad: 'Córdoba' })).toBe(false);
    expect(cumple({ elevado: ['1'] }, {})).toBe(false);
  });

  it('secciones por altura (edificio C&R: Parte 1 / Parte 2)', () => {
    const p1 = { titulo: '', abierta: true, campos: [], si_altura: { max: 20 } };
    const p2 = { titulo: '', abierta: true, campos: [], si_altura: { min: 20 } };
    expect(seccionVisible(p1, { altura: '8' })).toBe(true);
    expect(seccionVisible(p2, { altura: '8' })).toBe(false);
    expect(seccionVisible(p2, { altura: '25,5' })).toBe(true);
    expect(seccionVisible(p1, { altura: '' })).toBe(true);
  });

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
