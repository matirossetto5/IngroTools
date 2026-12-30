import React, { useState } from 'react';
import { FileText, Printer } from 'lucide-react';
import { aPng, BotonesExportar, pedirArchivo, type Exportar } from '@comun/exportar';
import { nombreArchivo } from '@comun/memoriaArchivo';
import { Boton } from '@comun/ui';
import type { BloqueNeutro, MemoriaNeutra } from '../utils/memoria';
import Tabla from './Tabla';
import Ventana from './Ventana';

// La memoria en pantalla y en papel, dibujada con los mismos bloques que usa la exportación a PDF y Word del escritorio.

const ESTILOS_IMPRESION = `
@media print {
  @page { size: A4 portrait; margin: 15mm; @bottom-right { content: "Página " counter(page) " de " counter(pages); font-size: 8pt; color: #64748b; } }
  * { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  html, body { height: auto !important; overflow: visible !important; background: white !important; }
  body > *:not(.memoria-impresa) { display: none !important; }
  .memoria-impresa { position: static !important; display: block !important; width: 100% !important; max-width: none !important; max-height: none !important; height: auto !important; margin: 0 !important; overflow: visible !important; box-shadow: none !important; }
  .memoria-impresa::backdrop { display: none; }
  h1, h2, h3, h4 { break-after: avoid; }
  h3, h4, li, tr, figure, .junto { break-inside: avoid; }
  p { orphans: 3; widows: 3; }
}`;

const Bloque: React.FC<{ b: BloqueNeutro }> = ({ b }) => {
  switch (b.tipo) {
    case 'titulo':
    case 'seccion':
      return <h3 className="text-base font-bold border-b border-slate-300 pb-1 mt-7 mb-2 text-slate-800">{b.texto}</h3>;
    case 'sub':
      return <h4 className="font-bold text-slate-800 text-sm mt-4 mb-1">{b.texto}</h4>;
    case 'dato':
      return <p className="font-mono text-xs bg-slate-50 border border-slate-200 rounded px-3 py-1.5 my-1">{b.texto}</p>;
    case 'nota':
      return <p className="text-xs text-slate-500 italic my-2">{b.texto}</p>;
    case 'ok':
    case 'nok':
      return (
        <p className={`text-sm font-bold rounded px-3 py-1.5 my-2 border-l-4 ${b.tipo === 'ok' ? 'text-emerald-800 bg-emerald-50 border-emerald-500' : 'text-red-700 bg-red-50 border-red-500'}`}>{b.texto}</p>
      );
    case 'tabla':
      return <Tabla filas={b.filas!} estilos={b.estilos} />;
    case 'figura':
      return (
        <figure className="my-4 mx-auto max-w-2xl">
          {/* Los SVG los dibuja la propia aplicación (utils/memoria.ts) */}
          {b.svg ? <div dangerouslySetInnerHTML={{ __html: b.svg }} /> : <img src={b.src} alt="" className="max-h-[110mm] mx-auto" />}
          <figcaption className="text-xs text-slate-600 text-center mt-1">{b.texto}</figcaption>
        </figure>
      );
    case 'sep':
      return <hr className="my-4" />;
    default: {
      const lineas = (b.texto ?? '').split('\n');
      return lineas.every((l) => l.startsWith('• '))
        ? <ul className="list-disc pl-5 text-sm space-y-1 my-2">{lineas.map((l) => <li key={l}>{l.slice(2)}</li>)}</ul>
        : <p className="text-sm my-2 whitespace-pre-line">{b.texto}</p>;
    }
  }
};

const Pares: React.FC<{ pares: [string, string][] }> = ({ pares }) => (
  <dl className="grid grid-cols-2 gap-x-8 gap-y-1 text-sm">
    {pares.map(([k, v]) => <div key={k}><dt className="font-bold inline">{k}:</dt> <dd className="inline">{v}</dd></div>)}
  </dl>
);

const Firma: React.FC<{ profesional: string; matricula: string }> = ({ profesional, matricula }) => (
  <div className="junto mt-16 mb-8 flex justify-end">
    <div className="w-72 text-center text-sm">
      <p className="border-t border-slate-800 pt-2">Firma y sello</p>
      {profesional && <p className="font-bold">{profesional}</p>}
      {matricula && <p>Mat. {matricula}</p>}
    </div>
  </div>
);

// En la página publicada: PDF y Word con el mismo motor que el escritorio, que recibe las figuras ya dibujadas. (La ventana de
// escritorio los exporta desde su menú Archivo.)
const exportar = (m: MemoriaNeutra): Exportar => async (formato) => {
  const bloques = await Promise.all(m.bloques.map(async ({ svg, src, ...b }) =>
    (svg ? { ...b, png: await aPng({ svg }) } : src ? { ...b, png: await aPng({ src }) } : b)));
  return pedirArchivo(formato, { ...m, bloques });
};

const MemoriaDialog: React.FC<{ memoria: MemoriaNeutra; onCerrar: () => void }> = ({ memoria: m, onCerrar }) => {
  const p = m.proyecto;
  const obra = ([
    ['Obra', p.obra], ['Comitente', p.comitente], ['Ubicación', p.ubicacion],
    ['Profesional', p.profesional], ['Matrícula', p.matricula], ['Revisión', p.revision],
  ] as [string, string][]).filter(([, v]) => v.trim() !== '');
  // La firma cierra el cálculo: va después de la conclusión, el último veredicto. Lo que sigue son anexos.
  const cierre = m.bloques.map((b) => b.tipo === 'ok' || b.tipo === 'nok').lastIndexOf(true) + 1;
  return (
    <Ventana titulo="Memoria de cálculo" onCerrar={onCerrar} ancho="max-w-4xl" className="memoria-impresa"
      acciones={
        <>
          {import.meta.env.MODE === 'firebase' && <BotonesExportar nombre={nombreArchivo('memoria_entrepiso', p.obra)} exportar={exportar(m)} />}
          <Boton onClick={() => window.print()} className="flex items-center gap-2"><Printer size={16} /> Imprimir o guardar PDF</Boton>
        </>}>
      <style>{ESTILOS_IMPRESION}</style>
      <article className="p-8 print:p-0 text-slate-900">
        <header className="border-b-2 border-slate-800 pb-3 mb-4">
          <h1 className="text-xl font-bold">{m.titulo}</h1>
          <p className="text-sm text-slate-600">{m.subtitulo}</p>
        </header>
        <div className="space-y-4">
          {obra.length > 0 && <Pares pares={obra} />}
          <Pares pares={[...m.datos, ...m.resultados]} />
        </div>
        {m.bloques.slice(0, cierre).map((b, i) => <Bloque key={i} b={b} />)}
        <Firma profesional={p.profesional} matricula={p.matricula} />
        {m.bloques.slice(cierre).map((b, i) => <Bloque key={i} b={b} />)}
        <p className="mt-6 text-xs text-slate-500 text-center">Ayuda de cálculo: la verificación final y la responsabilidad del diseño son del profesional actuante.</p>
      </article>
    </Ventana>
  );
};

/** Botón que arma la memoria al abrirla (dibuja los esquemas: no hace falta en cada cambio de datos). */
export const BotonMemoria: React.FC<{ armar: () => MemoriaNeutra | undefined }> = ({ armar }) => {
  const [memoria, setMemoria] = useState<MemoriaNeutra>();
  return (
    <div className="flex justify-end">
      <Boton variante="primario" onClick={() => setMemoria(armar())} className="flex items-center gap-2"><FileText size={16} /> Memoria de cálculo</Boton>
      {memoria && <MemoriaDialog memoria={memoria} onCerrar={() => setMemoria(undefined)} />}
    </div>
  );
};
