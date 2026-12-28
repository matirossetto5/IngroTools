import { mezclar } from '@comun/almacen';
import type { Definicion } from '@comun/documento';
import { conUltimaObra } from '@comun/obra';
import { ESTADO_INICIAL, type Estado } from './types';

// Los nombres de las tablas ganaron las tildes que les faltaban: los datos guardados antes traen los viejos.
const RENOMBRES: Record<string, string> = Object.fromEntries([
  'Tierra común', 'Arroyos de montaña', 'Tubería estirada', 'Alcohol etílico', 'Concordia (Entre Ríos)', 'Paraná (Entre Ríos)',
  'Córdoba (Córdoba)', 'Río Cuarto (Córdoba)', 'Bahía Blanca (Buenos Aires)', 'San Miguel de Tucumán (Tucumán)', 'Neuquén (Neuquén)',
  'Viedma (Río Negro)', 'San Carlos de Bariloche (Río Negro)', 'Río Gallegos (Santa Cruz)',
].map((nombre) => [nombre.normalize('NFD').replace(/\p{M}/gu, ''), nombre]));
const actual = (nombre: string): string => RENOMBRES[nombre] ?? nombre;

// Mezcla lo guardado con los valores por defecto, así un dato que falte (versión vieja, archivo incompleto) vuelve al inicial.
export const normalizarEstado = (guardado: unknown): Estado => {
  const e = mezclar(ESTADO_INICIAL, guardado);
  return {
    ...e,
    canales: { ...e.canales, material: actual(e.canales.material), aporte: { ...e.canales.aporte, localidad: actual(e.canales.aporte.localidad) } },
    conductales: { ...e.conductales, localidad: actual(e.conductales.localidad) },
    presion: { ...e.presion, fluido: actual(e.presion.fluido), material: actual(e.presion.material) },
  };
};

export const DOCUMENTO: Definicion<Estado> = {
  app: 'ingrohydra', clave: 'ingrohydra-web-v1', inicial: ESTADO_INICIAL, normalizar: normalizarEstado,
  obra: (e) => e.ident.Obra, empezar: conUltimaObra,
};
