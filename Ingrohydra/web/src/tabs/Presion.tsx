import React from 'react';
import { Dos, Grupo, Numero, Seleccion, Texto } from '@comun/ui';
import type { Catalogos, DatosPresion } from '../types';

export const Presion: React.FC<{ d: DatosPresion; onChange: (d: DatosPresion) => void; cat: Catalogos }> = ({ d, onChange, cat }) => {
  const set = (p: Partial<DatosPresion>) => onChange({ ...d, ...p });
  const rug = cat.rugosidades.find((r) => r.nombre === d.material);
  const inverso = d.modo === 'caudal';
  return (
    <div className="space-y-4">
      <Grupo titulo="Fluido y material">
        <Seleccion etiqueta="Fluido" valor={d.fluido} opciones={cat.fluidos} onChange={(v) => set({ fluido: v })} />
        <Seleccion etiqueta="Material" valor={d.material} opciones={cat.rugosidades.map((r) => r.nombre)} onChange={(v) => set({ material: v })} />
        {rug && <p className="text-xs text-slate-500">Rugosidad e: {rug.texto}</p>}
      </Grupo>
      <Grupo titulo="Tramo">
        <Seleccion etiqueta="Calcular" valor={d.modo} opciones={[['perdida', 'Pérdida de carga'], ['caudal', 'Caudal para una carga disponible']]} onChange={(v) => set({ modo: v as DatosPresion['modo'] })} />
        <Dos>
          {inverso
            ? <Numero etiqueta="Carga disponible" unidad="m" valor={d.cargaDisponible} onChange={(v) => set({ cargaDisponible: v })} />
            : <Numero etiqueta="Caudal Q" unidad="l/s" valor={d.caudalLs} onChange={(v) => set({ caudalLs: v })} />}
          <Numero etiqueta="Longitud L" unidad="m" valor={d.longitud} onChange={(v) => set({ longitud: v })} />
          <Numero etiqueta="Σ K (accesorios)" valor={d.sumaK} onChange={(v) => set({ sumaK: v })} />
          <Numero etiqueta="Velocidad máxima" unidad="m/s" valor={d.velocidadMax} onChange={(v) => set({ velocidadMax: v })} />
        </Dos>
        <Texto etiqueta={inverso ? 'Diámetro interno [mm]' : 'Diámetro interno [mm] («auto» = el menor que cumpla)'} valor={d.diametro} lista="diametros-presion" onChange={(v) => set({ diametro: v })} />
        <datalist id="diametros-presion"><option value="auto" />{cat.presion.diametros.map((x) => <option key={x} value={String(x)} />)}</datalist>
        <Numero etiqueta="Pérdida máxima" unidad="m (vacío = sin límite)" valor={d.perdidaMax} onChange={(v) => set({ perdidaMax: v })} />
      </Grupo>
    </div>
  );
};
