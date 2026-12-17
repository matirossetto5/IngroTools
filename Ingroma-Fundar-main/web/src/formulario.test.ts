import { describe, expect, it } from 'vitest';
import { cumple, seccionVisible } from './formulario';

describe('formulario', () => {
  it('las condiciones piden todas las claves', () => {
    expect(cumple(undefined, {})).toBe(true);
    expect(cumple({ ecc_lado: ['+x', '-x'] }, { ecc_lado: '+x' })).toBe(true);
    expect(cumple({ ecc_lado: ['+x', '-x'] }, { ecc_lado: 'centrada' })).toBe(false);
    expect(cumple({ a: ['1'], b: ['2'] }, { a: '1', b: '3' })).toBe(false);
    expect(cumple({ incluir_sup: ['1'] }, {})).toBe(false);
  });

  it('las columnas de la base combinada se ven según la cantidad', () => {
    const col3 = { titulo: 'Columna 3', abierta: true, campos: [], si: { n_columnas: ['3', '4', '5', '6', '7', '8'] } };
    expect(seccionVisible(col3, { n_columnas: '2' })).toBe(false);
    expect(seccionVisible(col3, { n_columnas: '3' })).toBe(true);
  });
});
