import React from 'react';
import { Casilla, Numero, Seleccion, Texto } from '../ui';
import { cumple, seccionVisible } from '../formulario';
import type { Campo, Tipologia } from '../types';

type Props = { tipo: Tipologia; valores: Record<string, string>; onChange: (k: string, v: string) => void };

// Formulario genérico: lo dibuja a partir de la especificación de `web_api.py` (secciones, campos y condiciones).
export const Formulario: React.FC<Props> = ({ tipo, valores, onChange }) => {
  const campo = (c: Campo, i: number) => {
    if (!cumple(c.si, valores)) return null;
    switch (c.tipo) {
      case 'nota':
        return <p key={i} className="text-[11px] text-slate-500 leading-snug">{c.etiqueta}</p>;
      case 'num':
        return <Numero key={c.k} etiqueta={c.etiqueta} unidad={c.unidad} ayuda={c.ayuda} valor={valores[c.k] ?? ''} onChange={(v) => onChange(c.k, v)} />;
      case 'texto':
        return <Texto key={c.k} etiqueta={c.etiqueta} valor={valores[c.k] ?? ''} onChange={(v) => onChange(c.k, v)} />;
      case 'combo':
        return <Seleccion key={c.k} etiqueta={c.etiqueta} unidad={c.unidad} ayuda={c.ayuda} valor={valores[c.k] ?? ''} opciones={c.opciones} onChange={(v) => onChange(c.k, v)} />;
      case 'check':
        return <Casilla key={c.k} etiqueta={c.etiqueta} valor={valores[c.k] === '1'} onChange={(v) => onChange(c.k, v ? '1' : '')} />;
    }
  };

  return (
    <div className="space-y-3">
      {tipo.secciones.filter((s) => seccionVisible(s, valores)).map((s) => (
        <details key={`${tipo.id}-${s.titulo}`} open={s.abierta} className="bg-white rounded-xl border border-slate-200 p-4 group">
          <summary className="text-sm font-semibold text-slate-700 cursor-pointer select-none">{s.titulo}</summary>
          <div className="grid grid-cols-2 gap-x-3 gap-y-2.5 mt-3 [&>p]:col-span-2 [&>label:has(input[type=checkbox])]:col-span-2">{s.campos.map(campo)}</div>
        </details>
      ))}
    </div>
  );
};
