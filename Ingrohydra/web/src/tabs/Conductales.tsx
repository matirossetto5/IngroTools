import React from 'react';
import { Boton, Dos, Grupo, Numero, Texto } from '@comun/ui';
import { buscarLocalidad } from '../localidades';
import { PERSONALIZADO, type Catalogos, type DatosConductales, type TramoConductal } from '../types';

const NUEVO = (n: number): TramoConductal => ({ nombre: `Tramo ${n}`, longitud: '10', ancho: '5', largo: '4', diametro: '', pendiente: '0.010', n: '0.009', cantidad: '1', cotaProyecto: '0.00', cotaInicial: '' });

export const Conductales: React.FC<{ d: DatosConductales; onChange: (d: DatosConductales) => void; cat: Catalogos }> = ({ d, onChange, cat }) => {
  const loc = buscarLocalidad(cat, d.localidad);
  const setTramo = (i: number, p: Partial<TramoConductal>) => onChange({ ...d, tramos: d.tramos.map((t, j) => (j === i ? { ...t, ...p } : t)) });
  const elegirLocalidad = (texto: string) => {
    const l = buscarLocalidad(cat, texto);
    onChange({ ...d, localidad: l?.nombre ?? texto, intensidad: l ? String(l.intensidad) : d.intensidad });
  };
  return (
    <div className="space-y-4">
      <Grupo titulo="Intensidad de diseño">
        <Texto etiqueta="Localidad (escribí para buscar)" valor={d.localidad} lista="localidades-cond" onChange={elegirLocalidad} />
        <datalist id="localidades-cond">{[...cat.localidades.map((l) => l.nombre), PERSONALIZADO].map((n) => <option key={n} value={n} />)}</datalist>
        {loc?.estimada && <p className="text-xs text-amber-700">Valor estimado por analogía regional: verificar contra la curva IDF local.</p>}
        <Numero etiqueta="Intensidad I" unidad="mm/h" valor={d.intensidad} soloLectura={!!loc} onChange={(v) => onChange({ ...d, intensidad: v })} />
      </Grupo>
      <Grupo titulo="Precios por metro de caño (opcional, para el presupuesto)">
        <div className="grid grid-cols-3 gap-2">
          {cat.conductales.diametros.map((x) => (
            <Numero key={x} etiqueta={`Ø${x} mm`} unidad="$/m" valor={d.precios[x] ?? ''} onChange={(v) => onChange({ ...d, precios: { ...d.precios, [x]: v } })} />
          ))}
        </div>
      </Grupo>
      <Grupo titulo="Tramos de la red (aguas arriba → aguas abajo)">
        {d.tramos.map((t, i) => (
          <div key={i} className="rounded-lg border border-slate-200 p-3 space-y-2">
            <div className="flex items-end gap-2">
              <div className="flex-1"><Texto etiqueta="Nombre" valor={t.nombre} onChange={(v) => setTramo(i, { nombre: v })} /></div>
              <Boton aria-label="Quitar tramo" disabled={d.tramos.length === 1} onClick={() => onChange({ ...d, tramos: d.tramos.filter((_, j) => j !== i) })}>✕</Boton>
            </div>
            <Dos>
              <Numero etiqueta="Longitud" unidad="m" valor={t.longitud} onChange={(v) => setTramo(i, { longitud: v })} />
              <Numero etiqueta="Pendiente" unidad="m/m" valor={t.pendiente} onChange={(v) => setTramo(i, { pendiente: v })} />
              <Numero etiqueta="Ancho de influencia" unidad="m" valor={t.ancho} onChange={(v) => setTramo(i, { ancho: v })} />
              <Numero etiqueta="Largo de influencia" unidad="m" valor={t.largo} onChange={(v) => setTramo(i, { largo: v })} />
              <Numero etiqueta="Diámetro" unidad="mm" valor={t.diametro} placeholder="automático" onChange={(v) => setTramo(i, { diametro: v })} nota="Vacío = el menor comercial que verifica." />
              <Numero etiqueta="Manning n" valor={t.n} onChange={(v) => setTramo(i, { n: v })} />
              <Numero etiqueta="Cantidad en paralelo" valor={t.cantidad} onChange={(v) => setTramo(i, { cantidad: v })} />
              <Numero etiqueta="Cota de proyecto Cp" unidad="m" valor={t.cotaProyecto} onChange={(v) => setTramo(i, { cotaProyecto: v })} />
            </Dos>
            <Numero etiqueta="Cota inicial del caño Ci" unidad="m" valor={t.cotaInicial} placeholder={i === 0 ? 'obligatoria en el primer tramo' : 'vacío = sigue la cota final del anterior'}
              onChange={(v) => setTramo(i, { cotaInicial: v })} />
          </div>
        ))}
        <Boton onClick={() => onChange({ ...d, tramos: [...d.tramos, NUEVO(d.tramos.length + 1)] })}>+ Agregar tramo</Boton>
      </Grupo>
    </div>
  );
};
