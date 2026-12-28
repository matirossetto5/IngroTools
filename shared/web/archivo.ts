// Archivos de datos de las herramientas (JSON con `app` y `version`): nombre, lectura y escritura.
import { descargar } from './memoriaArchivo';
import { objeto, type Objeto } from './almacen';

const NOMBRES: Record<string, string> = {
  ingrohydra: 'Ingrohydra', ingrowind: 'Ingrowind', fundar: 'Fundar', ingrocz: 'IngroCZ', solar: 'Solar', 'INGROMA Entrepisos': 'Entrepisos',
};

export const VERSION_ARCHIVO = 1;

export const nombreArchivo = (obra: string, app: string, extension = `${app}.json`): string => {
  const base = obra.trim().replace(/[^\p{L}\p{N}]+/gu, '_').replace(/^_+|_+$/g, '').slice(0, 60);
  return `${base || 'datos'}.${extension}`;
};

export const serializar = (app: string, estado: object): string =>
  JSON.stringify({ app, version: VERSION_ARCHIVO, ...estado }, null, 2);

// Contenido de un archivo de `app`, o el motivo (para mostrar) por el que no se puede abrir.
export const leerArchivo = (contenido: string, app: string): { datos: Objeto } | { error: string } => {
  const esta = NOMBRES[app] ?? app;
  let crudo: unknown;
  try { crudo = JSON.parse(contenido); } catch { return { error: `El archivo está dañado o no es un archivo de datos de ${esta}.` }; }
  const datos = objeto(crudo);
  if (datos.app !== app) {
    if (typeof datos.app === 'string' && datos.app in NOMBRES) return { error: `Es un archivo de ${NOMBRES[datos.app]}: abrilo desde esa herramienta.` };
    if ('herramienta' in datos && 'paginas' in datos) {
      return { error: 'Es un archivo de la versión de escritorio. Los archivos de escritorio y los de la web tienen formatos distintos: abrilo desde el programa instalado.' };
    }
    return { error: `El archivo no es de ${esta}.` };
  }
  if (typeof datos.version === 'number' && datos.version > VERSION_ARCHIVO) {
    return { error: 'El archivo es de una versión más nueva. Recargá la página para actualizar la herramienta y probá de nuevo.' };
  }
  return { datos };
};

// Archivo del disco elegido por el usuario (Chrome y Edge de escritorio). Donde no existe, «Guardar» es una descarga.
type Destino = { name: string; createWritable: () => Promise<{ write: (t: string) => Promise<void>; close: () => Promise<void> }> };
type Selector = (o: { suggestedName: string; types: { description: string; accept: Record<string, string[]> }[] }) => Promise<Destino>;

export type Guardado = { nombre: string; destino: Destino | null };

const escribir = async (destino: Destino, contenido: string) => {
  const w = await destino.createWritable();
  await w.write(contenido);
  await w.close();
};

/** Guarda el texto; null si el usuario canceló. Con `anterior` vuelve a escribir en el mismo archivo, sin preguntar. */
export const guardarArchivo = async (contenido: string, sugerido: string, anterior: Destino | null): Promise<Guardado | null> => {
  if (anterior) {
    try { await escribir(anterior, contenido); return { nombre: anterior.name, destino: anterior }; } catch { /* se movió o se negó el permiso: se pregunta de nuevo */ }
  }
  const elegir = (window as unknown as { showSaveFilePicker?: Selector }).showSaveFilePicker;
  if (elegir) {
    try {
      const destino = await elegir.call(window, { suggestedName: sugerido, types: [{ description: 'Datos de IngroTools', accept: { 'application/json': ['.json'] } }] });
      await escribir(destino, contenido);
      return { nombre: destino.name, destino };
    } catch (e) {
      if (e instanceof DOMException && e.name === 'AbortError') return null;
      // El navegador lo tiene pero no lo permite acá: se baja como descarga.
    }
  }
  descargar(sugerido, new Blob([contenido], { type: 'application/json' }));
  return { nombre: sugerido, destino: null };
};
export type { Destino };
