import React, { useRef } from 'react';
import { Esquemas, GraficosCombinacion, SelectorDiagrama, useSeleccionDiagrama } from './Diagramas';
import { Boton } from '../ui';
import { descargarTexto, imprimirMemoria } from '../memoriaArchivo';
import type { EstadoCalculo } from '../hook';
import type { Resultado, Tramo } from '../types';

const Insignia: React.FC<{ ok: boolean }> = ({ ok }) => (
  <span className={`text-[11px] font-bold px-1.5 py-0.5 rounded text-white ${ok ? 'bg-green-700' : 'bg-red-700'}`}>{ok ? 'VERIFICA' : 'NO VERIFICA'}</span>
);

const TarjetaTramo: React.FC<{ t: Tramo }> = ({ t }) => (
  <section className="space-y-3">
    <div className={`rounded-xl border p-4 ${t.verifica ? 'border-green-200 bg-green-50' : 'border-red-200 bg-red-50'}`}>
      <div className="flex items-center gap-2 mb-1">
        <h2 className="text-sm font-semibold text-slate-800 mr-auto">{t.titulo}</h2>
        <Insignia ok={t.verifica} />
      </div>
      <p className="text-xs text-slate-600 mb-2">Gobernante: <b>{t.gobernante}</b> ({t.articulo}) — ratio <b>{t.ratio.toFixed(3)}</b></p>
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
                <td className={`px-2 py-1 font-semibold ${v.verifica ? 'text-green-700' : 'text-red-700'}`}>{v.ratio.toFixed(3)}</td>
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

export const PanelResultado: React.FC<{ calculo: EstadoCalculo; titulo: string; archivo: string; encabezado: string }> =
  ({ calculo, titulo, archivo, encabezado }) => {
    const r: Resultado | null = calculo.resultado;
    const { sel, setSel } = useSeleccionDiagrama(r?.diagramas);
    const figuras = useRef<HTMLDivElement>(null);
    // La memoria impresa lleva los esquemas y los diagramas tal como se ven (combinación y plano elegidos).
    const figurasHtml = () => {
      const svgs = [...(figuras.current?.querySelectorAll('svg') ?? [])].map((s) => `<div style="break-inside:avoid;margin:6px 0">${s.outerHTML}</div>`);
      return svgs.length ? `<h3>Esquemas y diagramas</h3>${svgs.join('')}` : '';
    };
    if (!r) return <p className="text-sm text-slate-500 p-4">{calculo.estado === 'calculando' ? 'Calculando…' : 'Completá los datos.'}</p>;
    if (!r.ok) return <div className="rounded-xl border border-red-200 bg-red-50 text-red-700 text-sm p-3">{r.error}</div>;
    return (
      <div className={`space-y-4 min-w-0 ${calculo.estado === 'calculando' ? 'opacity-70' : ''}`}>
        {r.tramos?.map((t) => <TarjetaTramo key={t.clave} t={t} />)}
        {r.diagramas && (
          <div ref={figuras} className="space-y-4">
            <details open className="bg-white rounded-xl border border-slate-200 p-4">
              <summary className="text-sm font-semibold text-slate-700 cursor-pointer">Esquemas: sección, pendiente y elevación</summary>
              <div className="mt-3"><Esquemas d={r.diagramas} /></div>
            </details>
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
          </div>
        )}
        <section className="bg-white rounded-xl border border-slate-200 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <h2 className="text-sm font-semibold text-slate-700">Memoria de cálculo</h2>
            <div className="flex gap-2">
              <Boton onClick={() => imprimirMemoria(`Memoria — ${titulo}`, encabezado + (r.informe_html ?? '') + figurasHtml())}>Imprimir / guardar PDF</Boton>
              <Boton onClick={() => descargarTexto(`${archivo}.txt`, r.informe_txt ?? '')}>Descargar texto</Boton>
            </div>
          </div>
          <div className="overflow-x-auto memoria" dangerouslySetInnerHTML={{ __html: r.informe_html ?? '' }} />
        </section>
      </div>
    );
  };
