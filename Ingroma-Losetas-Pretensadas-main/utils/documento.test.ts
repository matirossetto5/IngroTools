import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { leerArchivo, serializar } from '@comun/archivo';
import { conIdentificacion, DOCUMENTO, empezar, identificacion, recordarProyecto } from './documento';
import { storePrices } from './costs';
import { EMPTY_CASE, EMPTY_PROJECT } from './projectFile';

// localStorage mínimo: las pruebas corren sin navegador
const guardado = new Map<string, string>();
const localStorage = { getItem: (k: string) => guardado.get(k) ?? null, setItem: (k: string, v: string) => { guardado.set(k, v); }, removeItem: (k: string) => { guardado.delete(k); } };
beforeEach(() => { guardado.clear(); vi.stubGlobal('localStorage', localStorage); vi.stubGlobal('window', { localStorage }); });
afterEach(() => vi.unstubAllGlobals());

const conPrecios = { ...EMPTY_CASE, takeoff: { ...EMPTY_CASE.takeoff, prices: { a: 10 }, currency: 'US$', usdRate: 1400 } };

describe('caso de Entrepisos', () => {
  it('se abre lo que se guardó, también los archivos de versiones anteriores (con savedAt)', () => {
    const texto = serializar(DOCUMENTO.app, { ...conPrecios, savedAt: '2026-01-01' });
    const r = leerArchivo(texto, DOCUMENTO.app);
    expect('datos' in r && DOCUMENTO.normalizar(r.datos)).toEqual(conPrecios);
  });

  it('abrir un caso sin precios conserva la lista cargada; con precios, vale la del caso', () => {
    expect(DOCUMENTO.conservar!(EMPTY_CASE, conPrecios).takeoff).toEqual(conPrecios.takeoff);
    expect(DOCUMENTO.conservar!(conPrecios, EMPTY_CASE)).toBe(conPrecios);
  });

  it('al arrancar trae la última obra y los precios recordados, sin pisar lo cargado', () => {
    expect(empezar(EMPTY_CASE)).toBe(EMPTY_CASE);
    const proyecto = { ...EMPTY_PROJECT, obra: 'Nave 1', profesional: 'X', matricula: '123', revision: 'B' };
    recordarProyecto(proyecto);
    storePrices({ a: 10 }, 'US$', 1400);
    const e = empezar(EMPTY_CASE);
    expect(e.project).toEqual({ ...proyecto, matricula: '' }); // la matrícula no la comparten las otras herramientas
    expect(e.takeoff).toEqual(conPrecios.takeoff);
    const cargado = { ...conPrecios, project: { ...EMPTY_PROJECT, obra: 'Otra' } };
    expect(empezar(cargado)).toBe(cargado);
  });

  it('los datos de la obra van y vuelven sin perder la matrícula', () => {
    const p = { ...EMPTY_PROJECT, obra: 'Nave', matricula: '9' };
    expect(conIdentificacion(p, { ...identificacion(p), Comitente: 'C' })).toEqual({ ...p, comitente: 'C' });
  });
});
