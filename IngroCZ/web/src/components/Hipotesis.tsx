import React from 'react';
import type { Hipotesis } from '@comun/tipologias';
import { Boton } from '@comun/ui';

type Props = { tiposAccion: string[]; filas: Hipotesis[]; onChange: (filas: Hipotesis[]) => void };

const entrada = 'rounded-lg border border-slate-300 px-2 py-1 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-sky-300';

// Hipótesis de carga: tipo de acción, nombre y valor en Ton/m² sobre la cubierta (o Ton/m si es lineal).
// Positivo = hacia la cubierta (gravedad / presión); negativo = alejándose (succión).
export const TablaHipotesis: React.FC<Props> = ({ tiposAccion, filas, onChange }) => {
  const poner = (i: number, k: string, v: string) => onChange(filas.map((f, j) => (j === i ? { ...f, [k]: v } : f)));
  return (
    <section className="bg-white rounded-xl border border-slate-200 p-4 space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-sm font-semibold text-slate-700 mr-auto">Hipótesis de carga</h2>
        <Boton onClick={() => onChange([...filas, { tipo: 'D', nombre: '', valor_ton: '0', es_valor_lineal: '' }])}>+ Hipótesis</Boton>
      </div>
      <p className="text-[11px] text-slate-500 leading-snug">
        Valor en Ton/m² de cubierta (Ton/m si es lineal). Positivo = hacia la cubierta; negativo = succión. Las combinaciones del CIRSOC 101 se arman solas.
      </p>
      {filas.map((f, i) => (
        <div key={i} className="rounded-lg border border-slate-200 p-2.5 grid grid-cols-[auto_1fr_auto] gap-2 items-center">
          <select aria-label="Tipo de acción" value={f.tipo ?? 'D'} onChange={(e) => poner(i, 'tipo', e.target.value)} className={entrada}>
            {tiposAccion.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
          <input aria-label="Nombre de la hipótesis" placeholder="Nombre" value={f.nombre ?? ''} onChange={(e) => poner(i, 'nombre', e.target.value)} className={`${entrada} min-w-0`} />
          <Boton disabled={filas.length <= 1} onClick={() => onChange(filas.filter((_, j) => j !== i))} aria-label="Quitar hipótesis">Quitar</Boton>
          <input aria-label="Valor" inputMode="decimal" value={f.valor_ton ?? ''} onChange={(e) => poner(i, 'valor_ton', e.target.value)}
            className={`${entrada} w-24 text-right tabular-nums`} />
          <label className="text-xs text-slate-600 flex items-center gap-1.5 col-span-2">
            <input type="checkbox" checked={f.es_valor_lineal === '1'} onChange={(e) => poner(i, 'es_valor_lineal', e.target.checked ? '1' : '')} />
            Valor lineal (Ton/m) en vez de por m² de cubierta
          </label>
        </div>
      ))}
    </section>
  );
};
