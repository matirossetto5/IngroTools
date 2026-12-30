import React, { useRef } from 'react';
import type { EstadoCalculo } from '@comun/calculo';
import type { Exportar } from '@comun/exportar';
import { ErrorCalculo, Insignia, Memoria, SinResultado } from '@comun/resultado';
import { Esquemas, GraficosCombinacion, SelectorDiagrama, useSeleccionDiagrama } from './Diagramas';
import type { Resultado, Tramo } from '../types';

const ratio = (r: number | null) => (r === null ? '∞' : r.toFixed(3));

const TarjetaTramo: React.FC<{ t: Tramo }> = ({ t }) => (
  <section className="space-y-3">
    <div className={`rounded-xl border p-4 ${t.verifica ? 'border-green-200 bg-green-50' : 'border-red-200 bg-red-50'}`}>
      <div className="flex items-center gap-2 mb-1">
        <h2 className="text-sm font-semibold text-slate-800 mr-auto">{t.titulo}</h2>
        <Insignia ok={t.verifica} />
      </div>
      <p className="text-xs text-slate-600 mb-2">Gobernante: <b>{t.gobernante}</b> ({t.articulo}) — ratio <b>{ratio(t.ratio)}</b></p>
      {t.advertencias.map((a, i) => <p key={i} className="text-xs text-amber-800 bg-amber-50 border border-amber-200 rounded p-2 mb-1">⚠ {a}</p>)}
      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead><tr className="text-slate-500 text-right">
            <th className="text-left font-normal">Verificación</th><th className="font-normal px-2">Demanda</th>
            <th className="font-normal px-2">Capacidad</th><th className="font-normal px-2">Ratio</th><th className="w-5" />
          </tr></thead>
          <tbody>
            {t.verificaciones.map((v) => (
              <tr key={v.nombre} className="border-t border-black/5 text-right tabular-nums align-top">
                <td className="text-left py-1 pr-2 text-slate-700">{v.nombre}<div className="text-[10px] text-slate-400">{v.articulo}</div></td>
                <td className="px-2 py-1">{v.demanda}</td><td className="px-2 py-1">{v.capacidad}</td>
                <td className={`px-2 py-1 font-semibold ${v.verifica ? 'text-green-700' : 'text-red-700'}`}>{ratio(v.ratio)}</td>
                <td className={`py-1 font-bold ${v.verifica ? 'text-green-700' : 'text-red-700'}`}>{v.verifica ? '✓' : '✗'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
    <details className="bg-white rounded-xl border border-slate-200 p-4">
      <summary className="text-sm font-semibold text-slate-700 cursor-pointer">Solicitaciones gobernantes y sección</summary>
      <dl className="mt-3 grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-1 text-xs">
        {[...t.solicitaciones, ...t.propiedades].map((s) => (
          <div key={s.nombre} className="flex justify-between gap-3 border-b border-slate-100 py-1">
            <dt className="text-slate-500">{s.nombre}</dt><dd className="text-right tabular-nums text-slate-800">{s.valor}</dd>
          </div>
        ))}
      </dl>
    </details>
  </section>
);

// Primera línea: si verifica y qué gobierna, así los esquemas quedan a la vista sin perder el resultado.
const Resumen: React.FC<{ tramos: Tramo[] }> = ({ tramos }) => {
  const peor = tramos.reduce((a, b) => ((b.ratio ?? Infinity) > (a.ratio ?? Infinity) ? b : a));
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
      <Insignia ok={tramos.every((t) => t.verifica)} />
      <span className="text-slate-700">Gobierna {peor.gobernante}{tramos.length > 1 ? ` (${peor.titulo})` : ''} — ratio <b>{ratio(peor.ratio)}</b></span>
    </div>
  );
};

export const PanelResultado: React.FC<{ calculo: EstadoCalculo<Resultado>; titulo: string; archivo: string; obra: string; encabezado: string; exportar: Exportar }> =
  ({ calculo, titulo, archivo, obra, encabezado, exportar }) => {
    const r = calculo.resultado;
    const { sel, setSel } = useSeleccionDiagrama(r?.diagramas);
    const figuras = useRef<HTMLDivElement>(null);
    // La memoria impresa lleva los esquemas y los diagramas tal como se ven (combinación y plano elegidos).
    const figurasHtml = () => {
      const svgs = [...(figuras.current?.querySelectorAll('svg') ?? [])].map((s) => `<div style="break-inside:avoid;margin:6px 0">${s.outerHTML}</div>`);
      return svgs.length ? `<h3>Esquemas y diagramas</h3>${svgs.join('')}` : '';
    };
    if (!r) return <SinResultado calculando={calculo.estado === 'calculando'} />;
    if (!r.ok) return <ErrorCalculo>{r.error}</ErrorCalculo>;
    return (
      <div className={`space-y-4 min-w-0 ${calculo.estado === 'calculando' ? 'opacity-70' : ''}`}>
        <div ref={figuras} className="space-y-4">
          {!!r.tramos?.length && <Resumen tramos={r.tramos} />}
          {r.diagramas && (
            <details open className="bg-white rounded-xl border border-slate-200 p-4">
              <summary className="text-sm font-semibold text-slate-700 cursor-pointer">Esquemas: sección, pendiente y elevación</summary>
              <div className="mt-3"><Esquemas d={r.diagramas} /></div>
            </details>
          )}
          {r.tramos?.map((t) => <TarjetaTramo key={t.clave} t={t} />)}
          {r.diagramas && (
            <details open className="bg-white rounded-xl border border-slate-200 p-4">
              <summary className="text-sm font-semibold text-slate-700 cursor-pointer">Diagramas: carga, momento, corte y deformada</summary>
              <div className="mt-3 space-y-3">
                <SelectorDiagrama d={r.diagramas} sel={sel} onChange={setSel}
                  titulos={Object.fromEntries((r.tramos ?? []).map((t) => [t.clave, t.titulo]))} />
                <GraficosCombinacion d={r.diagramas} sel={sel} />
                <p className="text-[11px] text-slate-500">★ punto donde el motor toma el momento / corte de cálculo del tramo elegido
                  (solo en la combinación que lo genera). Achurado: parte de la correa fuera del tramo verificado.</p>
              </div>
            </details>
          )}
        </div>
        <Memoria titulo={`Memoria de cálculo — ${titulo}`} obra={obra} archivo={archivo} encabezado={encabezado}
          html={r.informe_html ?? ''} txt={r.informe_txt ?? ''} figuras={figurasHtml} exportar={exportar} />
      </div>
    );
  };
