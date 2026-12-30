import React, { useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import { X } from 'lucide-react';

interface Props {
  titulo: React.ReactNode;
  onCerrar: () => void;
  ancho?: string; // clase de ancho máximo
  acciones?: React.ReactNode; // botones a la izquierda del de cerrar
  pie?: React.ReactNode;
  className?: string;
  children: React.ReactNode;
}

// Ventana modal con encabezado fijo y contenido con desplazamiento. Se cierra con Esc, con la cruz o con un clic afuera.
const Ventana: React.FC<Props> = ({ titulo, onCerrar, ancho = 'max-w-2xl', acciones, pie, className = '', children }) => {
  const caja = useRef<HTMLDialogElement>(null);
  useEffect(() => { caja.current?.showModal(); }, []);
  return createPortal(
    <dialog ref={caja} aria-labelledby="ventana-titulo" onCancel={(e) => { e.preventDefault(); onCerrar(); }}
      onClick={(e) => { if (e.target === caja.current) onCerrar(); }}
      className={`m-auto p-0 w-[calc(100vw-2rem)] ${ancho} max-h-[92vh] rounded-xl shadow-2xl backdrop:bg-slate-900/50 ${className}`}>
      <div className="flex flex-col max-h-[92vh] print:block print:max-h-none">
        <div className="flex-none flex flex-wrap items-center gap-3 px-4 py-3 border-b border-slate-200 bg-slate-50 print:hidden">
          <h2 id="ventana-titulo" className="font-bold text-slate-800 mr-auto">{titulo}</h2>
          {acciones}
          <button type="button" onClick={onCerrar} aria-label="Cerrar" className="p-1 hover:bg-slate-200 rounded-full"><X size={20} className="text-slate-500" /></button>
        </div>
        <div className="overflow-auto print:overflow-visible">{children}</div>
        {pie && <div className="flex-none px-4 py-3 border-t border-slate-200 bg-slate-50 print:hidden">{pie}</div>}
      </div>
    </dialog>, document.body);
};

export default Ventana;
