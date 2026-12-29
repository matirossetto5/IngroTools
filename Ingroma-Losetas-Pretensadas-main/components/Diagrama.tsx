import React from 'react';
import { Area, AreaChart, CartesianGrid, Legend, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { fmt, fmtMax } from '../utils/format';

interface Props {
  datos: Record<string, number>[]; // con `x` en metros
  series: { clave: string; nombre: string; color: string }[];
  unidad: string;
  capacidad?: { valor: number; nombre: string };
  invertido?: boolean; // momento positivo hacia abajo
}

// Diagrama a lo largo de la losa, con los números en formato argentino
const Diagrama: React.FC<Props> = ({ datos, series, unidad, capacidad, invertido }) => {
  const negativos = datos.some((p) => series.some((s) => p[s.clave] < -1e-6));
  return (
    <div className="h-72 w-full">
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={datos} margin={{ top: 4, right: 12, bottom: 16, left: 12 }}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
          <XAxis dataKey="x" type="number" domain={[0, 'dataMax']} tickFormatter={(v) => fmtMax(v, 2)} tick={{ fontSize: 12 }}
            label={{ value: 'Distancia al apoyo teórico (m)', position: 'insideBottom', offset: -10, fontSize: 12 }} />
          <YAxis reversed={invertido} tickFormatter={(v) => fmt(v)} tick={{ fontSize: 12 }} width={64}
            domain={[negativos ? 'auto' : 0, 'auto']}
            label={{ value: unidad, angle: -90, position: 'insideLeft', fontSize: 12 }} />
          <Tooltip labelFormatter={(x) => `x = ${fmt(Number(x), 2)} m`} formatter={(v) => `${fmt(Number(v))} ${unidad}`} />
          {series.length > 1 && <Legend verticalAlign="top" height={28} iconType="circle" />}
          <ReferenceLine y={0} stroke="#94a3b8" />
          {capacidad && <ReferenceLine y={capacidad.valor} stroke="#dc2626" strokeDasharray="4 3" ifOverflow="extendDomain"
            label={{ value: `${capacidad.nombre} = ${fmt(capacidad.valor)}`, fill: '#dc2626', fontSize: 11, position: 'insideTopRight' }} />}
          {series.map((s) => (
            <Area key={s.clave} type="linear" dataKey={s.clave} name={s.nombre} stroke={s.color} fill={s.color} fillOpacity={0.15} strokeWidth={2} isAnimationActive={false} />
          ))}
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
};

export default Diagrama;
