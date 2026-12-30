import React from 'react';
import { BotonesExportar, type Exportar } from './exportar';
import { descargarTexto, imprimirMemoria, nombreArchivo } from './memoriaArchivo';
import { Boton } from './ui';

// Piezas del panel de resultados que se repiten en todas las herramientas.
export const Insignia: React.FC<{ ok: boolean }> = ({ ok }) => (
  <span className={`text-[11px] font-bold px-1.5 py-0.5 rounded text-white whitespace-nowrap ${ok ? 'bg-green-700' : 'bg-red-700'}`}>{ok ? 'VERIFICA' : 'NO VERIFICA'}</span>
);

// Primera línea del resultado: si verifica y qué gobierna. Después van los esquemas y recién ahí el detalle.
export const Veredicto: React.FC<{ ok: boolean; children: React.ReactNode }> = ({ ok, children }) => (
  <div className="rounded-xl border border-slate-200 bg-white p-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
    <Insignia ok={ok} />
    <span className="text-slate-700">{children}</span>
  </div>
);

export const ErrorCalculo: React.FC<{ children: React.ReactNode; incompleto?: boolean }> = ({ children, incompleto }) => (
  <div role="alert" className={`rounded-xl border text-sm p-3 ${incompleto ? 'border-amber-200 bg-amber-50 text-amber-800' : 'border-red-200 bg-red-50 text-red-700'}`}>{children}</div>
);

export const Avisos: React.FC<{ avisos?: string[] }> = ({ avisos }) => (avisos?.length ? (
  <ul className="rounded-xl border border-amber-200 bg-amber-50 text-amber-800 text-xs p-3 space-y-1">
    {avisos.map((a, i) => <li key={i}>⚠ {a}</li>)}
  </ul>
) : null);

export const SinResultado: React.FC<{ calculando: boolean }> = ({ calculando }) => (
  <p className="text-sm text-slate-500 p-4">{calculando ? 'Calculando…' : 'Completá los datos.'}</p>
);

type PropsMemoria = {
  titulo: string;
  obra?: string;       // va en el nombre que se propone para el PDF y el texto
  archivo: string;
  html: string;
  txt: string;
  encabezado?: string; // HTML con los datos de la obra
  figuras?: () => string | Promise<string>; // esquemas: solo en la versión impresa
  exportar?: Exportar; // arma el PDF y el Word
};

export const Memoria: React.FC<PropsMemoria> = ({ titulo, obra = '', archivo, html, txt, encabezado = '', figuras, exportar }) => {
  const sufijo = obra.trim();
  const imprimir = () => {
    const f = figuras?.() ?? '';
    void imprimirMemoria(sufijo ? `${titulo} — ${sufijo}` : titulo, typeof f === 'string' ? encabezado + html + f : f.then((x) => encabezado + html + x));
  };
  const nombre = nombreArchivo(archivo, obra);
  return (
    <section className="bg-white rounded-xl border border-slate-200 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
        <h2 className="text-sm font-semibold text-slate-700">{titulo}</h2>
        <div className="flex flex-wrap gap-2">
          {exportar && <BotonesExportar nombre={nombre} exportar={exportar} />}
          <Boton onClick={imprimir}>{exportar ? 'Imprimir' : 'Imprimir / guardar PDF'}</Boton>
          <Boton onClick={() => descargarTexto(`${nombre}.txt`, txt)}>Descargar texto</Boton>
        </div>
      </div>
      <div className="overflow-x-auto" dangerouslySetInnerHTML={{ __html: html }} />
    </section>
  );
};
