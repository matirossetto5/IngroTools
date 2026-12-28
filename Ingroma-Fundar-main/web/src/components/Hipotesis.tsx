import React from 'react';
import type { Hipotesis } from '@comun/tipologias';
import { Boton } from '@comun/ui';
import type { Tipologia } from '../types';

type Props = {
  tipo: Tipologia;
  tiposAccion: string[];
  filas: Hipotesis[];
  nColumnas: number; // columnas de la base combinada (1 en la zapata aislada)
  onChange: (filas: Hipotesis[]) => void;
};

const entrada = 'w-full min-w-[3.5rem] rounded border border-slate-300 px-1.5 py-1 text-sm tabular-nums text-right bg-white focus:outline-none focus:ring-2 focus:ring-sky-300';

export const filaVacia = (tipo: Tipologia): Hipotesis => {
  const f: Hipotesis = { tipo: 'D', nombre: '' };
  const cols = tipo.por_columna ? Array.from({ length: tipo.n_max }, (_, i) => `_${i + 1}`) : [''];
  for (const s of cols) for (const c of tipo.columnas_hip) f[c + s] = '0';
  return f;
};

// Hipótesis de carga (acciones características) en las reacciones de la columna, en Ton y Ton·m. Rz (−) = compresión.
export const TablaHipotesis: React.FC<Props> = ({ tipo, tiposAccion, filas, nColumnas, onChange }) => {
  const poner = (i: number, k: string, v: string) => onChange(filas.map((f, j) => (j === i ? { ...f, [k]: v } : f)));
  const sufijos = tipo.por_columna ? Array.from({ length: nColumnas }, (_, i) => `_${i + 1}`) : [''];
  return (
    <section className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-sm font-semibold text-slate-700 mr-auto">Hipótesis de carga</h2>
        <Boton onClick={() => onChange([...filas, filaVacia(tipo)])}>+ Hipótesis</Boton>
      </div>
      <p className="text-[11px] text-slate-500 leading-snug">
        Reacciones de la columna en Ton y Ton·m. Rz negativa = compresión. Las combinaciones del CIRSOC 201 se arman solas.
      </p>
      {filas.map((f, i) => (
        <div key={i} className="rounded-lg border border-slate-200 p-2.5 space-y-2">
          <div className="flex gap-2 items-center">
            <select aria-label="Tipo de acción" value={f.tipo ?? 'D'} onChange={(e) => poner(i, 'tipo', e.target.value)}
              className="rounded-lg border border-slate-300 px-2 py-1 text-sm bg-white">
              {tiposAccion.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
            <input aria-label="Nombre de la hipótesis" placeholder="Nombre" value={f.nombre ?? ''} onChange={(e) => poner(i, 'nombre', e.target.value)}
              className="flex-1 min-w-0 rounded-lg border border-slate-300 px-2 py-1 text-sm" />
            <Boton disabled={filas.length <= 1} onClick={() => onChange(filas.filter((_, j) => j !== i))} aria-label="Quitar hipótesis">Quitar</Boton>
          </div>
          <div className="overflow-x-auto">
            <table className="text-xs">
              <thead>
                <tr className="text-slate-500">
                  {tipo.por_columna && <th className="text-left pr-2 font-normal" />}
                  {tipo.columnas_hip.map((c) => <th key={c} className="px-1 font-normal">{c}</th>)}
                </tr>
              </thead>
              <tbody>
                {sufijos.map((s, n) => (
                  <tr key={s}>
                    {tipo.por_columna && <td className="pr-2 text-slate-600 whitespace-nowrap">Col. {n + 1}</td>}
                    {tipo.columnas_hip.map((c) => (
                      <td key={c} className="p-0.5">
                        <input aria-label={`${c}${s}`} inputMode="decimal" className={entrada} value={f[c + s] ?? ''}
                          onChange={(e) => poner(i, c + s, e.target.value)} />
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ))}
    </section>
  );
};
