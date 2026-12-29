import React from 'react';
import { CornerDownRight } from 'lucide-react';
import { CantileverDesign, CantileverInputs, barsLabel } from '../utils/cantilever';
import { fmt } from '../utils/format';
import { Detalle, Tarjeta } from './resultados';

// Tarjeta del panel de resultados. `note`: por qué no hay cálculo.
export const CantileverCard: React.FC<{ inputs: CantileverInputs; design?: CantileverDesign; note?: string }> = ({ inputs, design: d, note }) => (
  <Tarjeta icono={CornerDownRight} titulo={`Voladizo de ${fmt(inputs.length, 2)} m`}>
    {d ? (
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <Detalle titulo="Momento negativo Mu" valor={`${fmt(d.Mu)} kgm/m`} nota={`Vu = ${fmt(d.Vu)} kg/m`} />
        <Detalle titulo="Armadura superior (ADN 420)" valor={d.sectionOk ? barsLabel(d.bars) : 'Sección insuficiente'}
          nota={d.sectionOk ? `Requerida ${fmt(d.AsReq, 2)} · mínima ${fmt(d.AsMin, 2)} · colocada ${fmt(d.bars?.area ?? 0, 2)} cm²/m` : 'Aumentar el espesor de la losa'} />
        <Detalle titulo="Anclaje" valor={<span className="text-sm font-normal">Prolongar la armadura dentro del tramo interior al menos el largo del voladizo más la longitud de anclaje.</span>} />
      </div>
    ) : (
      <p className="text-sm text-red-600">{note}</p>
    )}
  </Tarjeta>
);
