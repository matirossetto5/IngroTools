import React from 'react';
import { Boton } from '../ui';
import { descargarTexto, imprimirMemoriaDiferida } from '../memoriaArchivo';
import { Esquemas, svgsParaImprimir } from './Esquemas';
import type { EstadoCalculo } from '../hook';
import type { Hipotesis, Resultado } from '../types';

const Insignia: React.FC<{ ok: boolean }> = ({ ok }) => (
  <span className={`text-[11px] font-bold px-1.5 py-0.5 rounded text-white ${ok ? 'bg-green-700' : 'bg-red-700'}`}>{ok ? 'VERIFICA' : 'NO VERIFICA'}</span>
);

const Informe: React.FC<{ r: Resultado; titulo: string; archivo: string; encabezado: string; figuras: () => Promise<string> }> = ({ r, titulo, archivo, encabezado, figuras }) => (
  <section className="bg-white rounded-xl border border-slate-200 p-4">
    <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
      <h2 className="text-sm font-semibold text-slate-700">Informe de cálculo</h2>
      <div className="flex gap-2">
        <Boton onClick={() => imprimirMemoriaDiferida(titulo, figuras().then((f) => encabezado + (r.informe_html ?? '') + f))}>Imprimir / guardar PDF</Boton>
        <Boton onClick={() => descargarTexto(`${archivo}.txt`, r.informe_txt ?? '')}>Descargar texto</Boton>
      </div>
    </div>
    <div className="overflow-x-auto memoria" dangerouslySetInnerHTML={{ __html: r.informe_html ?? '' }} />
  </section>
);

export const PanelResultado: React.FC<{ calculo: EstadoCalculo; titulo: string; archivo: string; encabezado: string; tipo: string; datos: Record<string, string>; hipotesis: Hipotesis[] }> =
  ({ calculo, titulo, archivo, encabezado, tipo, datos, hipotesis }) => {
    const r = calculo.resultado;
    if (!r) return <p className="text-sm text-slate-500 p-4">{calculo.estado === 'calculando' ? 'Calculando…' : 'Completá los datos.'}</p>;
    if (!r.ok) {
      return (
        <div className={`rounded-xl border text-sm p-3 ${r.incompleto ? 'border-amber-200 bg-amber-50 text-amber-800' : 'border-red-200 bg-red-50 text-red-700'}`}>{r.error}</div>
      );
    }
    return (
      <div className={`space-y-4 min-w-0 ${calculo.estado === 'calculando' ? 'opacity-70' : ''}`}>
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
                <span className="tabular-nums text-slate-500 w-14 text-right">{v.uso.toFixed(0)} %</span>
              </li>
            ))}
          </ul>
        </section>

        {!!r.vistas?.length && <Esquemas tipo={tipo} datos={datos} hipotesis={hipotesis} vistas={r.vistas} activo={calculo.estado === 'listo'} />}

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

        <Informe r={r} titulo={`Informe — ${titulo}`} archivo={archivo} encabezado={encabezado}
          figuras={() => svgsParaImprimir(tipo, datos, hipotesis, r.vistas ?? [])} />
      </div>
    );
  };
