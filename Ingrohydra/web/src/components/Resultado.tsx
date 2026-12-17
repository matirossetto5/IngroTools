import React from 'react';
import { Boton } from '../ui';
import { descargarTexto, imprimirMemoria } from '../memoriaArchivo';
import type { Resultado } from '../types';

export type EstadoCalculo = { estado: 'calculando' | 'listo'; resultado: Resultado | null };

export const Memoria: React.FC<{ titulo: string; archivo: string; html: string; txt: string }> = ({ titulo, archivo, html, txt }) => (
  <section className="bg-white rounded-xl border border-slate-200 p-4">
    <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
      <h2 className="text-sm font-semibold text-slate-700">{titulo}</h2>
      <div className="flex gap-2">
        <Boton onClick={() => imprimirMemoria(titulo, html)}>Imprimir / guardar PDF</Boton>
        <Boton onClick={() => descargarTexto(`${archivo}.txt`, txt)}>Descargar texto</Boton>
      </div>
    </div>
    <div className="overflow-x-auto" dangerouslySetInnerHTML={{ __html: html }} />
  </section>
);

export const PanelResultado: React.FC<{ calculo: EstadoCalculo; titulo: string; archivo: string }> = ({ calculo, titulo, archivo }) => {
  const r = calculo.resultado;
  if (!r) return <p className="text-sm text-slate-500 p-4">{calculo.estado === 'calculando' ? 'Calculando…' : 'Completá los datos.'}</p>;
  return (
    <div className={`space-y-4 ${calculo.estado === 'calculando' ? 'opacity-70' : ''}`}>
      {!r.ok && <div className="rounded-xl border border-red-200 bg-red-50 text-red-700 text-sm p-3">{r.error}</div>}
      {r.ok && r.resumen && (
        <div className="rounded-xl border border-slate-200 bg-white p-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
          <span className={`rounded-md px-2 py-0.5 text-xs font-bold text-white ${r.resumen.verifica ? 'bg-green-700' : 'bg-red-700'}`}>
            {r.resumen.verifica ? 'VERIFICA' : 'NO VERIFICA'}
          </span>
          <span className="text-slate-700">{r.resumen.texto}</span>
        </div>
      )}
      {r.ok && r.derivados && <p className="text-xs text-slate-500 italic">{r.derivados}</p>}
      {r.ok && r.avisos && r.avisos.length > 0 && (
        <ul className="rounded-xl border border-amber-200 bg-amber-50 text-amber-800 text-xs p-3 space-y-1">
          {r.avisos.map((a, i) => <li key={i}>⚠ {a}</li>)}
        </ul>
      )}
      {r.ok && r.filas && (
        <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="bg-slate-100 text-slate-600 text-left"><th className="px-3 py-1.5">Magnitud</th><th className="px-3 py-1.5">Valor</th><th className="px-3 py-1.5">Unidad</th></tr></thead>
            <tbody>{r.filas.map(([a, b, c], i) => (
              <tr key={i} className="border-t border-slate-100"><td className="px-3 py-1">{a}</td><td className="px-3 py-1 font-medium tabular-nums">{b}</td><td className="px-3 py-1 text-slate-500">{c}</td></tr>
            ))}</tbody>
          </table>
        </div>
      )}
      {r.ok && r.tabla && (
        <div className="bg-white rounded-xl border border-slate-200 overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="bg-slate-100 text-slate-600 text-left">{r.tabla.columnas.map((c) => <th key={c} className="px-3 py-1.5 whitespace-nowrap">{c}</th>)}</tr></thead>
            <tbody>{r.tabla.filas.map((f, i) => (
              <tr key={i} className="border-t border-slate-100">{f.map((v, j) => (
                <td key={j} className={`px-3 py-1 tabular-nums whitespace-nowrap ${j === r.tabla!.columnaVerifica ? (v === 'OK' ? 'text-green-700 font-bold' : 'text-red-700 font-bold') : ''}`}>{v}</td>
              ))}</tr>
            ))}</tbody>
          </table>
        </div>
      )}
      {r.ok && r.memoria_html && r.memoria_txt && <Memoria titulo={`Memoria de cálculo — ${titulo}`} archivo={archivo} html={r.memoria_html} txt={r.memoria_txt} />}
    </div>
  );
};
