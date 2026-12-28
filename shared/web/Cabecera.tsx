import React, { useEffect, useRef } from 'react';
import { Boton } from './ui';
import type { Archivo } from './documento';
import { enEscritorio } from './escritorio';

// Dirección del menú de IngroTools si la herramienta está publicada adentro del portal (/hydra/, /wind/, …); null si está
// sola en la raíz del sitio, donde no hay menú al que volver.
export const direccionMenu = (pagina: string): string | null => {
  const carpeta = new URL('./', pagina);
  return carpeta.pathname === '/' ? null : new URL('../', carpeta).href;
};

const enCampoDeTexto = () => {
  const el = document.activeElement;
  return el instanceof HTMLTextAreaElement || (el instanceof HTMLInputElement && !['checkbox', 'radio', 'button', 'file'].includes(el.type));
};

// Volver al menú sin perder datos sin aviso, el recordatorio al cerrar la pestaña y los atajos de teclado. El título de la
// pestaña lleva «•» mientras hay cambios sin guardar (la ventana de escritorio también lo mira para preguntar al cerrar).
// Devuelve el href del menú (null si no hay) y qué hacer al tocarlo.
export const useSalida = (doc: Archivo, elegirArchivo: () => void) => {
  const sale = useRef(false); // ya contestó la pregunta: que el navegador no vuelva a preguntar
  const ref = useRef(doc);
  ref.current = doc;
  const elegir = useRef(elegirArchivo);
  elegir.current = elegirArchivo;
  const menu = enEscritorio() ? null : direccionMenu(window.location.href);
  const titulo = useRef(document.title);
  useEffect(() => { document.title = `${doc.hayCambios ? '• ' : ''}${titulo.current}`; }, [doc.hayCambios]);
  useEffect(() => {
    const escritorio = enEscritorio();
    const cerrar = (e: BeforeUnloadEvent) => { if (!escritorio && ref.current.hayCambios && !sale.current) e.preventDefault(); };
    const volvio = () => { sale.current = false; }; // página recuperada con «atrás»
    const tecla = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.altKey || document.querySelector('dialog[open]')) return;
      const t = e.key.toLowerCase();
      const d = ref.current;
      if (escritorio && (t === 's' || t === 'o')) return;
      if (t === 's') { e.preventDefault(); void d.guardar(); }
      else if (t === 'o') { e.preventDefault(); elegir.current(); }
      else if (enCampoDeTexto()) return; // adentro de un campo, Ctrl+Z es el del propio campo
      else if (t === 'z' && !e.shiftKey && d.deshacer) { e.preventDefault(); d.deshacer(); }
      else if ((t === 'y' || (t === 'z' && e.shiftKey)) && d.rehacer) { e.preventDefault(); d.rehacer(); }
    };
    window.addEventListener('beforeunload', cerrar);
    window.addEventListener('pageshow', volvio);
    window.addEventListener('keydown', tecla);
    return () => {
      window.removeEventListener('beforeunload', cerrar);
      window.removeEventListener('pageshow', volvio);
      window.removeEventListener('keydown', tecla);
    };
  }, []);
  const volver = async (e: React.MouseEvent) => {
    if (!menu || e.ctrlKey || e.metaKey || e.shiftKey || e.button !== 0) return; // abrir en otra pestaña: esta sigue
    e.preventDefault();
    if (!await ref.current.confirmarSalida()) return;
    sale.current = true;
    window.location.href = menu;
  };
  return { menu, volver };
};

export const BotonMenu: React.FC<{ menu: string | null; volver: (e: React.MouseEvent) => void; className?: string }> = ({ menu, volver, className = '' }) => (
  menu ? <a href={menu} onClick={volver} title="Volver al menú de IngroTools (si hay cambios sin guardar, pregunta antes)"
    className={`rounded-lg px-3 py-1.5 text-sm font-medium whitespace-nowrap ${className}`}>← Menú</a> : null
);

export const EstadoArchivo: React.FC<{ doc: Archivo; className?: string }> = ({ doc, className = '' }) => (
  doc.archivo || doc.hayCambios
    ? <span className={`text-xs truncate ${className}`} title={doc.hayCambios ? 'Hay cambios que no están en un archivo' : 'Todo guardado'}>
        {doc.archivo}{doc.hayCambios && <>{doc.archivo && ' · '}sin guardar</>}
      </span>
    : null
);

export const AvisoArchivo: React.FC<{ doc: Archivo }> = ({ doc }) => (
  doc.aviso && (
    <p role={doc.aviso.error ? 'alert' : 'status'} className={`rounded-xl border text-sm p-3 ${doc.aviso.error
      ? 'border-red-200 bg-red-50 text-red-700' : 'border-green-200 bg-green-50 text-green-800'}`}>{doc.aviso.texto}</p>
  )
);

export const ElegirArchivo = React.forwardRef<HTMLInputElement, { onArchivo: (f: File) => void }>(({ onArchivo }, ref) => (
  <input ref={ref} type="file" accept=".json,application/json" hidden aria-label="Abrir datos"
    onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) onArchivo(f); }} />
));

type Props = {
  nombre: string;
  detalle?: string;
  fondo: string;        // clases de color de la barra de la herramienta
  doc: Archivo;
  children?: React.ReactNode; // controles propios de la herramienta
};

// Barra de arriba, igual en todas las herramientas.
export const Cabecera: React.FC<Props> = ({ nombre, detalle, fondo, doc, children }) => {
  const archivo = useRef<HTMLInputElement>(null);
  const salida = useSalida(doc, () => archivo.current?.click());
  return (
    <header className={`${fondo} text-white`}>
      <div className="max-w-7xl mx-auto px-4 py-3 flex flex-wrap items-center gap-2">
        <BotonMenu {...salida} className="bg-white/15 hover:bg-white/25 text-white" />
        <img src="./icons/icon-192.png" alt="" className="h-8 w-8 rounded bg-white p-0.5" />
        <div className="mr-auto min-w-0">
          <h1 className="text-lg font-semibold leading-tight">{nombre}{detalle && <span className="hidden sm:inline text-white/70 font-normal text-sm"> · {detalle}</span>}</h1>
          <EstadoArchivo doc={doc} className="block text-white/70 max-w-[16rem]" />
        </div>
        {children}
        <Boton variante="barra" aria-label="Deshacer" title="Deshacer (Ctrl+Z)" disabled={!doc.deshacer} onClick={doc.deshacer}>↶</Boton>
        <Boton variante="barra" aria-label="Rehacer" title="Rehacer (Ctrl+Y)" disabled={!doc.rehacer} onClick={doc.rehacer}>↷</Boton>
        {!enEscritorio() && <div className="flex gap-2 grow sm:grow-0 [&>button]:grow">
          <Boton variante="barra" title="Empezar de nuevo con los valores iniciales" onClick={doc.nuevo}>Nuevo</Boton>
          <Boton variante="barra" title="Abrir un archivo de datos (Ctrl+O)" onClick={() => archivo.current?.click()}>Abrir</Boton>
          <Boton variante="barra" title="Guardar los datos en un archivo (Ctrl+S)" onClick={() => void doc.guardar()}>Guardar</Boton>
          <ElegirArchivo ref={archivo} onArchivo={(f) => void doc.abrir(f)} />
        </div>}
      </div>
    </header>
  );
};
