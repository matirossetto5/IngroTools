// El caso como documento de shared/web: se guarda solo en el dispositivo, avisa si hay cambios sin guardar y se deshace.
import type { Definicion } from '@comun/documento';
import { recordarObra, ultimaObra, type Identificacion } from '@comun/obra';
import { loadStoredPrices } from './costs';
import { CASE_APP, CaseState, EMPTY_CASE, ProjectInfo, normalizeCase } from './projectFile';

export const identificacion = (p: ProjectInfo): Identificacion =>
  ({ Obra: p.obra, Comitente: p.comitente, Ubicación: p.ubicacion, Profesional: p.profesional, Revisión: p.revision });
export const conIdentificacion = (p: ProjectInfo, i: Identificacion): ProjectInfo =>
  ({ ...p, obra: i.Obra, comitente: i.Comitente, ubicacion: i.Ubicación, profesional: i.Profesional, revision: i.Revisión });

const sinPrecios = (e: CaseState) => Object.keys(e.takeoff.prices).length === 0;

// Al arrancar: la última obra cargada en cualquiera de las herramientas y la lista de precios recordada en este equipo.
export const empezar = (e: CaseState): CaseState => {
  let r = e;
  const obra = ultimaObra();
  if (Object.values(e.project).every((v) => !v.trim()) && Object.values(obra).some((v) => v.trim())) {
    r = { ...r, project: conIdentificacion(e.project, obra) };
  }
  const { prices, currency, usdRate } = loadStoredPrices();
  if (sinPrecios(r) && Object.keys(prices).length > 0) {
    r = { ...r, takeoff: { ...r.takeoff, prices, currency: currency ?? r.takeoff.currency, usdRate: usdRate ?? r.takeoff.usdRate } };
  }
  return r;
};

export const DOCUMENTO: Definicion<CaseState> = {
  app: CASE_APP, clave: 'entrepisos-web-v1', extension: 'entrepiso.json', inicial: EMPTY_CASE, normalizar: normalizeCase,
  obra: (e) => e.project.obra, contenido: ({ system: _, ...datos }) => datos, empezar,
  // Un caso sin precios (o de antes de tenerlos) conserva la lista de precios cargada.
  conservar: (nuevo, actual) => (sinPrecios(nuevo)
    ? { ...nuevo, takeoff: { ...nuevo.takeoff, prices: actual.takeoff.prices, currency: actual.takeoff.currency, usdRate: actual.takeoff.usdRate } }
    : nuevo),
};

export const recordarProyecto = (p: ProjectInfo): void => recordarObra(identificacion(p));
