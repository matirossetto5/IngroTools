import React from 'react';
import { cumple, Formulario as FormularioComun, type Tipologia, type Valores } from '@comun/tipologias';
import { Boton, Numero, Seleccion } from '@comun/ui';
import type { Campo, Catalogos } from '../types';

type Props = { tipo: Tipologia<Campo>; cat: Catalogos; valores: Valores; derivados: Valores; onChange: (k: string, v: string) => void };

// El formulario común más lo propio del viento: la ciudad (completa V) y los valores que calcula Python.
export const Formulario: React.FC<Props> = ({ tipo, cat, valores, derivados, onChange }) => {
  const propio = (c: Campo): React.ReactNode | undefined => {
    switch (c.tipo) {
      case 'num':
        if (!c.calculado || !cumple(c.calculado, valores)) return undefined;
        return <Numero key={c.k} etiqueta={c.etiqueta} soloLectura valor={derivados[c.k] ?? ''} onChange={(v) => onChange(c.k, v)} />;
      case 'ciudad':
        return (
          <Seleccion key={c.k} etiqueta={c.etiqueta} valor={valores[c.k] || cat.personalizado}
            opciones={[cat.personalizado, ...Object.keys(cat.ciudades)]} onChange={(v) => onChange(c.k, v)} />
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
    return undefined;
  };
  return <FormularioComun tipo={tipo} valores={valores} onChange={onChange} columnas={1} propio={propio} />;
};
