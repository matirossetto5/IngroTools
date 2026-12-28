import { describe, expect, it } from 'vitest';
import { mezclar } from './almacen';
import { leerArchivo, nombreArchivo, serializar } from './archivo';
import { direccionMenu } from './Cabecera';
import { anotar, deshacer, nuevoHistorial, rehacer } from './historial';
import { encabezadoObra, IDENT_VACIA } from './obra';
import { conValores, cumple, normalizarTipologias, numero, seccionVisible, valoresDe, type EstadoTipologias } from './tipologias';

describe('mezclar', () => {
  const base = { a: '1', sub: { b: true }, tramos: [{ nombre: 'T1', largo: '10' }] };
  it('completa lo que falta y descarta lo de otro tipo', () => {
    expect(mezclar(base, { a: 5, sub: { b: false } })).toEqual({ a: '1', sub: { b: false }, tramos: base.tramos });
    expect(mezclar(base, null)).toEqual(base);
  });
  it('completa cada elemento de una lista (un tramo dañado no rompe la pantalla)', () => {
    expect(mezclar(base, { tramos: [{ nombre: 'X' }, null, 3] }).tramos).toEqual([{ nombre: 'X', largo: '10' }, base.tramos[0], base.tramos[0]]);
  });
});

describe('archivos de datos', () => {
  const error = (t: string, app = 'ingrohydra') => { const r = leerArchivo(t, app); return 'error' in r ? r.error : null; };
  it('abre lo que guardó la misma herramienta', () => {
    const r = leerArchivo(serializar('ingrohydra', { canales: { n: '0.01' } }), 'ingrohydra');
    expect(r).toMatchObject({ datos: { app: 'ingrohydra', canales: { n: '0.01' } } });
  });
  it('rechaza lo de otra herramienta y dice de cuál es', () => {
    expect(error(serializar('ingrowind', {}))).toContain('Ingrowind');
    expect(error(JSON.stringify({ herramienta: 'Ingrohydra', paginas: {} }))).toContain('escritorio');
    expect(error('{"x":1}')).toContain('no es de Ingrohydra');
    expect(error('no es json')).toContain('dañado');
    expect(error('[]')).toContain('no es de Ingrohydra');
    expect(error(JSON.stringify({ app: 'ingrohydra', version: 9 }))).toContain('más nueva');
  });
  it('propone el nombre de la obra', () => {
    expect(nombreArchivo('Nave Pérez / etapa 2', 'fundar')).toBe('Nave_Pérez_etapa_2.fundar.json');
    expect(nombreArchivo('  ', 'fundar')).toBe('datos.fundar.json');
  });
});

describe('deshacer y rehacer', () => {
  it('junta lo que se tipea seguido en un solo paso', () => {
    let h = nuevoHistorial('');
    h = anotar(h, 'a', 1000); h = anotar(h, 'ab', 1100); h = anotar(h, 'abc', 5000);
    expect(deshacer(h).actual).toBe('ab');
    expect(deshacer(deshacer(h)).actual).toBe('');
    expect(rehacer(deshacer(h)).actual).toBe('abc');
    expect(deshacer(nuevoHistorial('x')).actual).toBe('x');
  });
  it('un cambio nuevo descarta lo que se podía rehacer', () => {
    const h = anotar(deshacer(anotar(nuevoHistorial(1), 2, 1000)), 3, 9000);
    expect(h.futuro).toEqual([]);
    expect(deshacer(h).actual).toBe(1);
  });
});

describe('volver al menú', () => {
  it('solo si la herramienta está dentro del portal', () => {
    expect(direccionMenu('https://ingrotools.web.app/hydra/')).toBe('https://ingrotools.web.app/');
    expect(direccionMenu('https://ingrotools.web.app/hydra/index.html?x=1')).toBe('https://ingrotools.web.app/');
    expect(direccionMenu('https://ingrotools-hydra.web.app/')).toBeNull();
    expect(direccionMenu('http://127.0.0.1:3001/index.html')).toBeNull();
  });
});

describe('datos de la obra', () => {
  it('el encabezado escapa lo que se escribe', () => {
    expect(encabezadoObra(IDENT_VACIA)).toBe('');
    expect(encabezadoObra({ ...IDENT_VACIA, Obra: '<b>A & B' })).toContain('&lt;b&gt;A &amp; B');
  });
});

describe('tipologías', () => {
  const inicial: EstadoTipologias = { tipologia: 'a', ident: IDENT_VACIA, datos: {}, hipotesis: {} };
  const tipo = { id: 'a', titulo: 'A', secciones: [], defectos: { x: '1', y: '2' } };

  it('lo guardado se valida: basura, tipos equivocados e hipótesis vacías', () => {
    expect(normalizarTipologias(inicial, null)).toEqual(inicial);
    expect(normalizarTipologias(inicial, 'x')).toEqual(inicial);
    const e = normalizarTipologias(inicial, {
      tipologia: 'b', ident: { Obra: 'Nave', Comitente: 3 }, datos: { b: { L: '5', B: 3 }, c: null },
      hipotesis: { a: [{ tipo: 'D', Rz: '-10', raro: 7 }], vacia: [] },
    });
    expect(e).toEqual({
      tipologia: 'b', ident: { ...IDENT_VACIA, Obra: 'Nave' }, datos: { b: { L: '5' } }, hipotesis: { a: [{ tipo: 'D', Rz: '-10' }] },
    });
  });
  it('al editar queda guardado todo: un valor inicial que cambie después no altera el archivo', () => {
    const e = conValores(inicial, tipo, { x: '9', y: '2' });
    expect(e.datos.a).toEqual({ x: '9', y: '2' });
    expect(valoresDe(e, { ...tipo, defectos: { x: '1', y: '77', z: '3' } })).toEqual({ x: '9', y: '2', z: '3' });
    expect(conValores(e, tipo, { x: '1', y: '2' }).datos).toEqual({}); // volver a los iniciales no cuenta como cambio
  });
  it('las condiciones piden todas las claves', () => {
    expect(cumple(undefined, {})).toBe(true);
    expect(cumple({ a: ['1', '2'] }, { a: '2' })).toBe(true);
    expect(cumple({ a: ['1'], b: ['2'] }, { a: '1', b: '3' })).toBe(false);
    expect(cumple({ a: ['1'] }, {})).toBe(false);
  });
  it('secciones por condición y por altura', () => {
    const s = { titulo: '', abierta: true, campos: [] };
    expect(seccionVisible(s, {})).toBe(true);
    expect(seccionVisible({ ...s, si: { n: ['3', '4'] } }, { n: '2' })).toBe(false);
    expect(seccionVisible({ ...s, si_altura: { max: 20 } }, { altura: '8' })).toBe(true);
    expect(seccionVisible({ ...s, si_altura: { min: 20 } }, { altura: '8' })).toBe(false);
    expect(seccionVisible({ ...s, si_altura: { min: 20 } }, { altura: '25,5' })).toBe(true);
    expect(seccionVisible({ ...s, si_altura: { max: 20 } }, { altura: '' })).toBe(true);
  });
  it('números con coma o punto', () => {
    expect([numero('1,5'), numero(' 2.5 '), numero(''), numero('a'), numero(undefined)]).toEqual([1.5, 2.5, null, null, null]);
  });
});
