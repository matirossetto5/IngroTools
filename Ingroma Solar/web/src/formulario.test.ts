import { describe, expect, it } from 'vitest';
import { cumple, seccionVisible } from './formulario';

describe('formulario', () => {
  it('las condiciones piden todas las claves', () => {
    expect(cumple(undefined, {})).toBe(true);
    expect(cumple({ tipo: ['C'] }, { tipo: 'C' })).toBe(true);
    expect(cumple({ tipo: ['C'], condicion_apoyo: ['continua'] }, { tipo: 'C', condicion_apoyo: 'simple' })).toBe(false);
    expect(cumple({ apoyo_incluir: ['1'] }, {})).toBe(false);
  });
  it('una sección sin condición siempre se ve', () => {
    expect(seccionVisible({ titulo: 'x', abierta: true, campos: [] }, {})).toBe(true);
  });
});
