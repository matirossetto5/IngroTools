import React from 'react';
import { Boton, Casilla, Numero, Seleccion } from '../ui';
import { cumple, seccionVisible } from '../formulario';
import type { Campo, Catalogos, Tipologia } from '../types';

type Props = {
  tipo: Tipologia;
  cat: Catalogos;
  valores: Record<string, string>;
  derivados: Record<string, string>;
  onChange: (k: string, v: string) => void;
};

// Formulario genérico: lo dibuja a partir de la especificación de `web_api.py` (secciones, campos y condiciones).
export const Formulario: React.FC<Props> = ({ tipo, cat, valores, derivados, onChange }) => {
  const ciudades = Object.keys(cat.ciudades);
  const campo = (c: Campo, i: number) => {
    if (!cumple(c.si, valores)) return null;
    switch (c.tipo) {
      case 'nota':
        return <p key={i} className="text-[11px] text-slate-500 leading-snug">{c.etiqueta}</p>;
      case 'num': {
        const calculado = !!c.calculado && cumple(c.calculado, valores);
        return (
          <Numero key={c.k} etiqueta={c.etiqueta} soloLectura={calculado}
            valor={calculado ? (derivados[c.k] ?? '') : (valores[c.k] ?? '')} onChange={(v) => onChange(c.k, v)} />
        );
      }
      case 'combo':
        return <Seleccion key={c.k} etiqueta={c.etiqueta} valor={valores[c.k] ?? ''} opciones={c.opciones} onChange={(v) => onChange(c.k, v)} />;
      case 'check':
        return <Casilla key={c.k} etiqueta={c.etiqueta} valor={valores[c.k] === '1'} onChange={(v) => onChange(c.k, v ? '1' : '')} />;
      case 'ciudad':
        return (
          <Seleccion key={c.k} etiqueta={c.etiqueta} valor={valores[c.k] || cat.personalizado}
            opciones={[cat.personalizado, ...ciudades]} onChange={(v) => onChange(c.k, v)} />
        );
      case 'derivado': {
        const texto = derivados[c.k];
        if (!texto) return null;
        const valor = derivados[`${c.k}_valor`];
        return (
          <div key={c.k} className="flex flex-wrap items-center gap-2 rounded-lg bg-sky-50 border border-sky-100 px-2.5 py-1.5 text-xs text-sky-900">
            <span className="mr-auto">{texto}</span>
            {c.boton && valor && <Boton onClick={() => onChange(c.boton!.destino, valor)}>{c.boton.etiqueta}</Boton>}
          </div>
        );
      }
    }
  };

  return (
    <div className="space-y-3">
      {tipo.secciones.filter((s) => seccionVisible(s, valores)).map((s) => (
        <details key={`${tipo.id}-${s.titulo}`} open={s.abierta} className="bg-white rounded-xl border border-slate-200 p-4 group">
          <summary className="text-sm font-semibold text-slate-700 cursor-pointer select-none">{s.titulo}</summary>
          <div className="space-y-2.5 mt-3">{s.campos.map(campo)}</div>
        </details>
      ))}
    </div>
  );
};
