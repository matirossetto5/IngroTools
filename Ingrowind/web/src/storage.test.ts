import { describe, expect, it } from 'vitest';
import { normalizarEstado } from './storage';
import { ESTADO_INICIAL } from './types';

describe('normalizarEstado', () => {
  it('sin nada guardado vuelve al inicial', () => {
    expect(normalizarEstado(null)).toEqual(ESTADO_INICIAL);
    expect(normalizarEstado('basura')).toEqual(ESTADO_INICIAL);
  });

  it('conserva lo válido y descarta lo que no es texto', () => {
    const e = normalizarEstado({
      tipologia: 'cartel', unidad: 'kg/m²', ident: { Obra: 'Nave 1', Comitente: 3 },
      datos: { cartel: { ancho: '15', alto: 4, diagonal: '1' }, silos: null },
    });
    expect(e.tipologia).toBe('cartel');
    expect(e.unidad).toBe('kg/m²');
    expect(e.ident.Obra).toBe('Nave 1');
    expect(e.ident.Comitente).toBe('');
    expect(e.datos).toEqual({ cartel: { ancho: '15', diagonal: '1' } });
  });
});
