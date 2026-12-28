import { describe, expect, it } from 'vitest';
import { normalizarEstado } from './storage';
import { ESTADO_INICIAL } from './types';

describe('normalizarEstado', () => {
  it('sin datos devuelve los valores por defecto', () => {
    expect(normalizarEstado(null)).toEqual(ESTADO_INICIAL);
    expect(normalizarEstado('basura')).toEqual(ESTADO_INICIAL);
  });
  it('conserva lo guardado y completa lo que falta', () => {
    const e = normalizarEstado({ canales: { pendiente: '0.01', rectangular: { base: '0.6' } }, bajantes: { tramos: [{ nombre: 'X', aporteLs: '9' }] } });
    expect(e.canales.pendiente).toBe('0.01');
    expect(e.canales.rectangular.base).toBe('0.6');
    expect(e.canales.rectangular.altura).toBe(ESTADO_INICIAL.canales.rectangular.altura);
    expect(e.bajantes.tramos).toEqual([{ nombre: 'X', aporteLs: '9' }]);
    expect(e.presion).toEqual(ESTADO_INICIAL.presion);
  });
  it('descarta valores de tipo equivocado', () => {
    const e = normalizarEstado({ canales: { pendiente: 5, rectangular: { mismaAltura: 'si' } } });
    expect(e.canales.pendiente).toBe(ESTADO_INICIAL.canales.pendiente);
    expect(e.canales.rectangular.mismaAltura).toBe(true);
  });
  it('lleva a su nombre actual los datos guardados sin tildes y conserva los precios', () => {
    const e = normalizarEstado({ canales: { material: 'Tierra comun', aporte: { localidad: 'Cordoba (Cordoba)' } }, conductales: { precios: { 160: '1200', 200: 5 } } });
    expect(e.canales.material).toBe('Tierra común');
    expect(e.canales.aporte.localidad).toBe('Córdoba (Córdoba)');
    expect(e.conductales.precios).toEqual({ 160: '1200' });
  });
});
