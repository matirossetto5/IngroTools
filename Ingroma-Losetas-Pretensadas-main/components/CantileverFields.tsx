import React from 'react';
import { Dos, Grupo } from '@comun/ui';
import { CampoNumero, Interruptor } from './campos';
import type { CantileverInputs } from '../utils/cantilever';
import { RANGO } from '../utils/limites';

interface Props {
  value?: CantileverInputs;
  onChange: (v: CantileverInputs | undefined) => void;
  hint: string;
}

// Voladizo opcional en un extremo: largo desde la cara del apoyo y carga de borde (parapeto, baranda)
const CantileverFields: React.FC<Props> = ({ value, onChange, hint }) => (
  <Grupo titulo="Voladizo">
    <Interruptor etiqueta="Con voladizo en un extremo" valor={!!value} onChange={(on) => onChange(on ? { length: 1.0, edgeLoad: 100 } : undefined)} />
    {value && (
      <>
        <Dos>
          <CampoNumero etiqueta="Largo" unidad="m" ayuda="Desde la cara del apoyo." valor={value.length} rango={RANGO.voladizo} onChange={(length) => onChange({ ...value, length })} />
          <CampoNumero etiqueta="Carga en el borde" unidad="kg/m" ayuda="Permanente: parapeto o baranda." valor={value.edgeLoad} rango={RANGO.carga} onChange={(edgeLoad) => onChange({ ...value, edgeLoad })} />
        </Dos>
        <p className="text-[11px] text-slate-500">{hint}</p>
      </>
    )}
  </Grupo>
);

export default CantileverFields;
