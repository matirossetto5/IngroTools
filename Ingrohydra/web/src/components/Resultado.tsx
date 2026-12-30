import React from 'react';
import type { EstadoCalculo } from '@comun/calculo';
import type { Exportar } from '@comun/exportar';
import { Avisos, ErrorCalculo, Insignia, Memoria, SinResultado } from '@comun/resultado';
import type { Esquema, Resultado } from '../types';

// Los esquemas en la memoria impresa (cada uno sin cortarse entre páginas).
export const esquemasHtml = (esquemas: Esquema[] = []): string => esquemas.map((e) =>
  `<figure style="break-inside:avoid;margin:10px 0"><div style="max-width:100%">${e.svg}</div><figcaption style="font-size:11px;color:#555;text-align:center">${e.titulo}</figcaption></figure>`).join('');

// Los mismos esquemas del escritorio (sección, captación, perfil, bajantes, líneas de energía), en SVG.
const Esquemas: React.FC<{ esquemas: Esquema[] }> = ({ esquemas }) => (
  <details open className="bg-white rounded-xl border border-slate-200 p-4">
    <summary className="text-sm font-semibold text-slate-700 cursor-pointer">Esquema{esquemas.length > 1 ? 's' : ''}</summary>
    <div className={`grid gap-4 mt-3 ${esquemas.length > 1 ? '2xl:grid-cols-2' : ''}`}>
      {esquemas.map((e) => (
        <figure key={e.titulo} className="min-w-0 rounded-lg border border-slate-200 overflow-hidden [&_svg]:w-full [&_svg]:h-auto"
          aria-label={e.titulo} dangerouslySetInnerHTML={{ __html: e.svg }} />
      ))}
    </div>
  </details>
);

export const PanelResultado: React.FC<{ calculo: EstadoCalculo<Resultado>; titulo: string; archivo: string; obra: string; exportar: Exportar }> = ({ calculo, titulo, archivo, obra, exportar }) => {
  const r = calculo.resultado;
  if (!r) return <SinResultado calculando={calculo.estado === 'calculando'} />;
  return (
    <div className={`space-y-4 min-w-0 ${calculo.estado === 'calculando' ? 'opacity-70' : ''}`}>
      {!r.ok && <ErrorCalculo>{r.error}</ErrorCalculo>}
      {r.ok && r.resumen && (
        <div className="rounded-xl border border-slate-200 bg-white p-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
          <Insignia ok={r.resumen.verifica} />
          <span className="text-slate-700">{r.resumen.texto}</span>
        </div>
      )}
      {r.ok && r.derivados && <p className="text-xs text-slate-500 italic">{r.derivados}</p>}
      {r.ok && <Avisos avisos={r.avisos} />}
      {r.ok && !!r.esquemas?.length && <Esquemas esquemas={r.esquemas} />}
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
      {r.ok && r.memoria_html && r.memoria_txt && (
        <Memoria titulo={`Memoria de cálculo — ${titulo}`} obra={obra} archivo={archivo} html={r.memoria_html} txt={r.memoria_txt} figuras={() => esquemasHtml(r.esquemas)} exportar={exportar} />
      )}
    </div>
  );
};
