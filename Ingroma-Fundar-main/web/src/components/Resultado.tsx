import React from 'react';
import type { EstadoCalculo } from '@comun/calculo';
import type { Exportar } from '@comun/exportar';
import { ErrorCalculo, Insignia, Memoria, SinResultado, Veredicto } from '@comun/resultado';
import type { Hipotesis } from '@comun/tipologias';
import { Esquemas, svgsParaImprimir } from './Esquemas';
import type { Resultado } from '../types';

// Primera línea: si verifica y qué gobierna, así los esquemas quedan a la vista sin perder el resultado.
const Gobierna: React.FC<{ resumen: NonNullable<Resultado['resumen']>; verifica: boolean }> = ({ resumen, verifica }) => {
  const peor = resumen.reduce((a, b) => ((b.uso ?? Infinity) > (a.uso ?? Infinity) ? b : a));
  return <Veredicto ok={verifica}>Gobierna {peor.nombre} — uso <b>{peor.uso === null ? '∞' : `${peor.uso.toFixed(0)} %`}</b></Veredicto>;
};

export const PanelResultado: React.FC<{ calculo: EstadoCalculo<Resultado>; titulo: string; archivo: string; obra: string; encabezado: string; tipo: string; datos: Record<string, string>; hipotesis: Hipotesis[]; exportar: Exportar }> =
  ({ calculo, titulo, archivo, obra, encabezado, tipo, datos, hipotesis, exportar }) => {
    const r = calculo.resultado;
    if (!r) return <SinResultado calculando={calculo.estado === 'calculando'} />;
    if (!r.ok) return <ErrorCalculo incompleto={r.incompleto}>{r.error}</ErrorCalculo>;
    return (
      <div className={`space-y-4 min-w-0 ${calculo.estado === 'calculando' ? 'opacity-70' : ''}`}>
        {!!r.resumen?.length && <Gobierna resumen={r.resumen} verifica={!!r.verifica} />}
        {!!r.vistas?.length && <Esquemas tipo={tipo} datos={datos} hipotesis={hipotesis} vistas={r.vistas} activo={calculo.estado === 'listo'} />}
        <section className={`rounded-xl border p-4 ${r.verifica ? 'border-green-200 bg-green-50' : 'border-red-200 bg-red-50'}`}>
          <div className="flex items-center gap-2 mb-2">
            <h2 className="text-sm font-semibold text-slate-800 mr-auto">{r.titulo}</h2>
            <Insignia ok={!!r.verifica} />
          </div>
          <ul className="space-y-1">
            {r.resumen?.map((v) => (
              <li key={v.nombre} className="flex items-center gap-2 text-xs">
                <span className={`font-bold w-4 ${v.verifica ? 'text-green-700' : 'text-red-700'}`}>{v.verifica ? '✓' : '✗'}</span>
                <span className="flex-1 min-w-0 text-slate-700">{v.nombre}</span>
                <span className="tabular-nums text-slate-500 w-14 text-right">{v.uso === null ? "—" : `${v.uso.toFixed(0)} %`}</span>
              </li>
            ))}
          </ul>
        </section>

        {!!r.armaduras?.length && (
          <section className="bg-white rounded-xl border border-slate-200 p-4">
            <h2 className="text-sm font-semibold text-slate-700 mb-2">Armaduras adoptadas</h2>
            <ul className="text-xs text-slate-700 space-y-1 list-disc pl-4">{r.armaduras.map((a, i) => <li key={i}>{a}</li>)}</ul>
          </section>
        )}

        {!!r.computo?.length && (
          <details className="bg-white rounded-xl border border-slate-200 p-4">
            <summary className="text-sm font-semibold text-slate-700 cursor-pointer">Cómputo de materiales</summary>
            <div className="mt-3 space-y-3">
              {r.computo.map((g) => (
                <table key={g.rubro} className="w-full text-xs">
                  <thead><tr><th colSpan={2} className="text-left text-slate-500 font-semibold pb-1">{g.rubro}</th></tr></thead>
                  <tbody>
                    {g.items.map((it) => (
                      <tr key={it.nombre} className="border-t border-slate-100">
                        <td className={`py-1 pr-2 ${it.destacado ? 'font-semibold' : ''}`}>{it.nombre}{it.detalle && <span className="text-slate-400"> · {it.detalle}</span>}</td>
                        <td className="py-1 text-right tabular-nums whitespace-nowrap">{it.cantidad} {it.unidad}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ))}
            </div>
          </details>
        )}

        {!!r.combos?.length && (
          <details className="bg-white rounded-xl border border-slate-200 p-4">
            <summary className="text-sm font-semibold text-slate-700 cursor-pointer">Combinaciones de carga (Ton, Ton·m)</summary>
            <div className="overflow-x-auto mt-3">
              <table className="text-xs w-full">
                <thead><tr className="text-slate-500 text-right">
                  <th className="text-left font-normal">Combinación</th><th className="font-normal px-2">N</th><th className="font-normal px-2">Vx</th>
                  <th className="font-normal px-2">Vy</th><th className="font-normal px-2">Mx</th><th className="font-normal px-2">My</th>
                </tr></thead>
                <tbody>
                  {r.combos.map((c) => (
                    <tr key={c.nombre} className="border-t border-slate-100 text-right tabular-nums">
                      <td className="text-left py-1 pr-2">{c.nombre} <span className="text-slate-400">({c.tipo})</span></td>
                      <td className="px-2">{c.N}</td><td className="px-2">{c.Vx}</td><td className="px-2">{c.Vy}</td><td className="px-2">{c.Mx}</td><td className="px-2">{c.My}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        )}

        <Memoria titulo={`Memoria de cálculo — ${titulo}`} obra={obra} archivo={archivo} encabezado={encabezado} html={r.informe_html ?? ''} txt={r.informe_txt ?? ''}
          figuras={() => svgsParaImprimir(tipo, datos, hipotesis, r.vistas ?? [])} exportar={exportar} />
      </div>
    );
  };
