import { describe, expect, it } from 'vitest';
import { CAMARA_INICIAL, base, dentro, encuadre, limitar, pasoGrilla, ve, type Escena } from './visor3d';
import { limpiarSvg } from './components/Vistas';

const escena = (puntos: [number, number, number][]): Escena => ({
  caras: [{ poligono: puntos, color: [200, 200, 200], normal: [0, 0, 1], titulo: '', detalle: '', cuerpo: null, capa: 0, borde: true }],
  flechas: [], cotas: [], lineas: [], viento: null, leyenda: null, titulo: '', subtitulo: '', aviso: '', huella: [], vista: null,
});

describe('cámara (igual que reportes/escena_3d.py)', () => {
  it('base ortonormal y planta mirando desde arriba', () => {
    const [d, a, h] = base({ ...CAMARA_INICIAL, giro: -90, inclinacion: 90 });
    expect(h[2]).toBeCloseTo(1);
    expect(Math.hypot(...d)).toBeCloseTo(1);
    expect(d[0] * a[0] + d[1] * a[1] + d[2] * a[2]).toBeCloseTo(0);
    expect(ve({ ...CAMARA_INICIAL, inclinacion: 90 }, [0, 0, 1])).toBe(true);
    expect(ve({ ...CAMARA_INICIAL, inclinacion: 90 }, [0, 0, -1])).toBe(false);
  });

  it('limita inclinación, zoom y normaliza el giro', () => {
    const c = limitar({ ...CAMARA_INICIAL, giro: 270, inclinacion: 120, zoom: 50 });
    expect(c.giro).toBe(-90);
    expect(c.inclinacion).toBe(90);
    expect(c.zoom).toBe(8);
    expect(limitar({ ...CAMARA_INICIAL, giro: -190 }).giro).toBe(170);
  });

  it('encuadre centra lo dibujado y respeta el margen', () => {
    const e = escena([[0, 0, 0], [40, 0, 0], [40, 20, 0], [0, 20, 0]]);
    const p = encuadre(e, { ...CAMARA_INICIAL, giro: -90, inclinacion: 90 }, 800, 600);
    const pts = e.caras[0].poligono.map(p);
    const xs = pts.map((q) => q[0]), ys = pts.map((q) => q[1]);
    expect((Math.min(...xs) + Math.max(...xs)) / 2).toBeCloseTo(400);
    expect((Math.min(...ys) + Math.max(...ys)) / 2).toBeCloseTo(300);
    expect(Math.max(...xs) - Math.min(...xs)).toBeCloseTo(800 * 0.88);
  });
});

describe('utilidades del visor', () => {
  it('paso de grilla redondo', () => {
    expect(pasoGrilla(60)).toBe(5);
    expect(pasoGrilla(11)).toBe(1);
    expect(pasoGrilla(200)).toBe(20);
  });
  it('punto en polígono', () => {
    const cuadrado: [number, number][] = [[0, 0], [10, 0], [10, 10], [0, 10]];
    expect(dentro(5, 5, cuadrado)).toBe(true);
    expect(dentro(15, 5, cuadrado)).toBe(false);
  });
  it('el SVG de matplotlib queda escalable y sin prólogo', () => {
    const s = limpiarSvg('<?xml version="1.0"?>\n<!DOCTYPE svg>\n<svg xmlns="x" width="720pt" height="468pt" viewBox="0 0 720 468"><g/></svg>');
    expect(s.startsWith('<svg')).toBe(true);
    expect(s).not.toMatch(/width=|height=/);
    expect(s).toContain('viewBox="0 0 720 468"');
  });
});
