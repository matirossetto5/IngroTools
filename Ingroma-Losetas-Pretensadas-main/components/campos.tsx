import React, { useState } from 'react';
import { ToggleLeft, ToggleRight } from 'lucide-react';
import { Campo, claseEntrada } from '@comun/ui';
import { fmtMax, leerEnRango } from '../utils/format';
import type { Rango } from '../utils/limites';

type Rotulo = { etiqueta: string; unidad?: string; ayuda?: string; nota?: string };

// Número con coma o punto. Avisa el valor solo cuando es válido: mientras se escribe algo incompleto o fuera de rango el
// cálculo conserva el último bueno, y al salir del campo vuelve a mostrarse ese.
export const CampoNumero: React.FC<Rotulo & { valor: number; rango: Rango; onChange: (v: number) => void }> = ({ valor, rango, onChange, nota, ...rotulo }) => {
  const [texto, setTexto] = useState<string>();
  const malo = texto !== undefined && leerEnRango(texto, rango) === undefined;
  const escribir = (t: string) => {
    setTexto(t);
    const x = leerEnRango(t, rango);
    if (x !== undefined) onChange(x);
  };
  return (
    <Campo {...rotulo} nota={malo ? `Tiene que ser un número entre ${fmtMax(rango[0], 4)} y ${fmtMax(rango[1], 4)}.` : nota}>
      <input type="text" inputMode="decimal" aria-invalid={malo} value={texto ?? valor.toLocaleString('es-AR', { maximumFractionDigits: 4, useGrouping: false })}
        className={`${claseEntrada} ${malo ? '!border-red-400 bg-red-50' : ''}`}
        onChange={(e) => escribir(e.target.value)} onBlur={() => setTexto(undefined)} />
    </Campo>
  );
};

export const Interruptor: React.FC<{ etiqueta: string; nota?: string; valor: boolean; onChange: (v: boolean) => void }> = ({ etiqueta, nota, valor, onChange }) => (
  <button type="button" role="switch" aria-checked={valor} onClick={() => onChange(!valor)}
    className="w-full flex items-center justify-between gap-3 px-2.5 py-1.5 text-left bg-slate-50 hover:bg-slate-100 rounded-lg border border-slate-200">
    <span className="text-xs text-slate-700 font-medium">
      {etiqueta}
      {nota && <span className="block text-[11px] text-slate-500 font-normal">{nota}</span>}
    </span>
    {valor ? <ToggleRight size={28} className="flex-none text-blue-600" /> : <ToggleLeft size={28} className="flex-none text-slate-400" />}
  </button>
);

// Elección entre pocas opciones, como fila de botones
export function Opciones<T extends string | number>({ etiqueta, opciones, valor, onChange, columnas = 'grid-cols-3' }: {
  etiqueta: string; opciones: [T, React.ReactNode][]; valor: T; onChange: (v: T) => void; columnas?: string;
}) {
  return (
    <div role="radiogroup" aria-label={etiqueta}>
      <p className="text-xs text-slate-600 mb-0.5">{etiqueta}</p>
      <div className={`grid ${columnas} gap-2`}>
        {opciones.map(([v, texto]) => (
          <button key={v} type="button" role="radio" aria-checked={valor === v} onClick={() => onChange(v)}
            className={`py-1.5 text-xs rounded-lg border ${valor === v ? 'bg-[#1e40af] text-white border-[#1e40af] font-bold' : 'bg-white text-slate-600 border-slate-300 hover:bg-slate-50'}`}>
            {texto}
          </button>
        ))}
      </div>
    </div>
  );
}
