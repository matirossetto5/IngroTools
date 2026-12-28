// Los datos cargados en una herramienta, como un documento: se guardan solos en el dispositivo a cada cambio, y además se
// pueden guardar en un archivo. «Cambios sin guardar» compara los datos de ahora con los del último archivo guardado o
// abierto (o con los iniciales, si nunca se guardó): tocar algo y volverlo a dejar como estaba no cuenta.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { guardarLocal, leerLocal, objeto, type Objeto } from './almacen';
import { guardarArchivo, leerArchivo, nombreArchivo, serializar, type Destino } from './archivo';
import { anotar, deshacer, nuevoHistorial, rehacer, type Historial } from './historial';
import { preguntar } from './Dialogo';

export type Definicion<E extends object> = {
  app: string;                          // identificador que llevan los archivos
  clave: string;                        // clave de localStorage de los datos
  inicial: E;
  normalizar: (guardado: unknown) => E; // completa y limpia lo leído
  obra: (e: E) => string;               // nombre de la obra, para proponer el nombre del archivo
  contenido?: (e: E) => unknown;        // lo que cuenta como dato (por defecto todo; p. ej. sin la pestaña elegida)
  extension?: string;                   // terminación del archivo (por defecto «<app>.json»)
  empezar?: (e: E) => E;                // retoque al arrancar (p. ej. traer los datos de la obra)
  conservar?: (nuevo: E, actual: E) => E; // lo que se mantiene de los datos de ahora al abrir otro archivo o empezar de nuevo
};

// Lo que necesita la barra de arriba, sin importar qué datos son.
export type Archivo = {
  archivo: string;                      // nombre del archivo guardado o abierto («» si no hay)
  hayCambios: boolean;
  aviso: { texto: string; error: boolean } | null;
  guardar: () => Promise<boolean>;      // false si se canceló
  abrir: (f: File) => Promise<void>;
  abrirTexto: (contenido: string, nombre: string) => string | null; // null = abierto; si no, el motivo
  marcarGuardado: (nombre: string) => void;
  serializado: () => string;
  nuevo: () => Promise<void>;
  confirmarSalida: (texto?: string) => Promise<boolean>; // pregunta si hay cambios; true = se puede seguir
  deshacer?: () => void;                // undefined si no hay nada para deshacer / rehacer
  rehacer?: () => void;
};

export type Documento<E> = Archivo & { estado: E; cambiar: (nuevo: E | ((e: E) => E)) => void };

// Texto que identifica los datos, sin que importe el orden en que se armaron los objetos.
const ordenado = (_: string, v: unknown) => (v && typeof v === 'object' && !Array.isArray(v)
  ? Object.fromEntries(Object.entries(v).sort(([a], [b]) => (a < b ? -1 : 1))) : v);
const huella = <E extends object>(def: Definicion<E>, e: E) => JSON.stringify(def.contenido ? def.contenido(e) : e, ordenado);

export const useDocumento = <E extends object>(def: Definicion<E>): Documento<E> => {
  const claveRef = `${def.clave}-archivo`;
  const [h, setH] = useState<Historial<E>>(() => nuevoHistorial(def.normalizar(leerLocal(def.clave))));
  const [ref, setRef] = useState<{ archivo: string; huella: string }>(() => {
    const g: Objeto = objeto(leerLocal(claveRef));
    return typeof g.huella === 'string' && typeof g.archivo === 'string'
      ? { archivo: g.archivo, huella: g.huella } : { archivo: '', huella: huella(def, def.inicial) };
  });
  const [aviso, setAviso] = useState<Archivo['aviso']>(null);
  const destino = useRef<Destino | null>(null);
  const estado = h.actual;
  const ultimo = useRef(estado);
  ultimo.current = estado;

  useEffect(() => guardarLocal(def.clave, estado), [def, estado]);
  useEffect(() => guardarLocal(claveRef, ref), [claveRef, ref]);
  useEffect(() => {
    if (!aviso || aviso.error) return;
    const t = setTimeout(() => setAviso(null), 5000);
    return () => clearTimeout(t);
  }, [aviso]);
  // Al arrancar sin nada cargado, el retoque inicial no cuenta como cambio.
  useEffect(() => {
    if (!def.empezar) return;
    const sinTocar = huella(def, ultimo.current) === ref.huella;
    const e = def.empezar(ultimo.current);
    if (e === ultimo.current) return;
    setH((x) => ({ ...x, actual: e }));
    if (sinTocar) setRef((r) => ({ ...r, huella: huella(def, e) }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const cambiar = useCallback((nuevo: E | ((e: E) => E)) =>
    setH((x) => anotar(x, typeof nuevo === 'function' ? (nuevo as (e: E) => E)(x.actual) : nuevo, Date.now())), []);
  const hayCambios = useMemo(() => huella(def, estado) !== ref.huella, [def, estado, ref.huella]);

  const serializado = () => serializar(def.app, ultimo.current);
  const marcarGuardado = (nombre: string) => setRef({ archivo: nombre, huella: huella(def, ultimo.current) });

  const guardar = async () => {
    const guardada = huella(def, ultimo.current); // si se sigue editando mientras se guarda, eso queda como cambio
    const r = await guardarArchivo(serializado(), ref.archivo || nombreArchivo(def.obra(ultimo.current), def.app, def.extension), destino.current);
    if (!r) return false;
    destino.current = r.destino;
    setRef({ archivo: r.nombre, huella: guardada });
    setAviso({ texto: r.destino ? `Guardado en «${r.nombre}».` : `Se descargó «${r.nombre}».`, error: false });
    return true;
  };

  const confirmarSalida = async (texto = 'Los datos quedan en este dispositivo, pero todavía no están guardados en un archivo.') => {
    if (huella(def, ultimo.current) === ref.huella) return true;
    const r = await preguntar({
      titulo: 'Hay cambios sin guardar', texto,
      botones: [{ valor: 'guardar', texto: 'Guardar', principal: true }, { valor: 'seguir', texto: 'No guardar' }, { valor: null, texto: 'Cancelar' }],
    });
    return r === 'guardar' ? guardar() : r === 'seguir';
  };

  const reemplazar = (datos: E, archivo: string) => {
    const e = def.conservar ? def.conservar(datos, ultimo.current) : datos;
    setH((x) => ({ ...anotar(x, e, Infinity), ultimo: 0 })); // siempre un paso aparte: «Deshacer» recupera lo reemplazado
    destino.current = null;
    setRef({ archivo, huella: huella(def, e) });
  };

  const abrirTexto = (contenido: string, nombre: string): string | null => {
    const r = leerArchivo(contenido, def.app);
    if ('error' in r) return r.error;
    reemplazar(def.normalizar(r.datos), nombre);
    return null;
  };

  const abrir = async (f: File) => {
    // Primero se lee: no tiene sentido preguntar por los cambios si el archivo no sirve.
    const contenido = await f.text().catch(() => '');
    const previo = leerArchivo(contenido, def.app);
    if ('error' in previo) { setAviso({ texto: previo.error, error: true }); return; }
    if (!await confirmarSalida('Al abrir el archivo se reemplazan los datos cargados.')) return;
    abrirTexto(contenido, f.name);
    setAviso({ texto: `Se abrió «${f.name}».`, error: false });
  };

  const nuevo = async () => {
    if (await confirmarSalida('Al empezar de nuevo se borran los datos cargados.')) reemplazar(def.inicial, '');
  };

  return {
    estado, cambiar, archivo: ref.archivo, hayCambios, aviso, guardar, abrir, abrirTexto, marcarGuardado, serializado, nuevo, confirmarSalida,
    deshacer: h.pasado.length ? () => setH(deshacer) : undefined,
    rehacer: h.futuro.length ? () => setH(rehacer) : undefined,
  };
};
