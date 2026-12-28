import React from 'react';
import { Boton, Dos, Grupo, Numero, Texto } from '@comun/ui';
import type { Catalogos, DatosBajantes, Resultado } from '../types';

export const Bajantes: React.FC<{ d: DatosBajantes; onChange: (d: DatosBajantes) => void; cat: Catalogos; canales?: Resultado['porBajada'] }> = ({ d, onChange, cat, canales }) => {
  const f = Number(d.factor.replace(',', '.'));
  const fueraDeNorma = Number.isFinite(f) && f > 0.33;
  const setTramo = (i: number, p: Partial<DatosBajantes['tramos'][number]>) =>
    onChange({ ...d, tramos: d.tramos.map((t, j) => (j === i ? { ...t, ...p } : t)) });
  return (
    <div className="space-y-4">
      <Grupo titulo="Método (flujo anular, Wyly-Eaton)">
        <Dos>
          <Numero etiqueta="Factor de llenado f" valor={d.factor} onChange={(v) => onChange({ ...d, factor: v })} />
          <Numero etiqueta="Rugosidad de pared k" unidad="mm" valor={d.rugosidad} onChange={(v) => onChange({ ...d, rugosidad: v })} />
        </Dos>
        <p className="text-xs text-slate-500">
          f recomendado: {cat.bajantes.recomendados.map(([v, t]) => `${v} (${t})`).join(' · ')}. Diámetros comerciales: {cat.bajantes.comerciales.map(([n]) => n).join(', ')} mm.
        </p>
        {fueraDeNorma && <p className="text-xs text-amber-700">f mayor que 0,33: supera el valor que recomienda EN 12056-3 para bajante recta.</p>}
      </Grupo>
      <Grupo titulo="Tramos (cada tramo = una bajada)">
        {d.tramos.map((t, i) => (
          <div key={i} className="grid grid-cols-[1fr_7rem_auto] gap-2 items-end">
            <Texto etiqueta={i === 0 ? 'Nombre' : ''} valor={t.nombre} onChange={(v) => setTramo(i, { nombre: v })} />
            <Numero etiqueta={i === 0 ? 'Aporte [l/s]' : ''} valor={t.aporteLs} onChange={(v) => setTramo(i, { aporteLs: v })} />
            <Boton aria-label="Quitar tramo" disabled={d.tramos.length === 1} onClick={() => onChange({ ...d, tramos: d.tramos.filter((_, j) => j !== i) })}>✕</Boton>
          </div>
        ))}
        <div className="flex flex-wrap gap-2">
          <Boton onClick={() => onChange({ ...d, tramos: [...d.tramos, { nombre: `Bajada ${d.tramos.length + 1}`, aporteLs: '5' }] })}>+ Agregar tramo</Boton>
          {canales && (
            <Boton title="Reemplaza la lista por las bajadas de la pestaña Canales" onClick={() => onChange({ ...d, tramos: Array.from({ length: canales.cantidad }, (_, i) => ({ nombre: `Bajada ${i + 1}`, aporteLs: canales.ls.toFixed(2) })) })}>
              Traer de Canales ({canales.cantidad} × {canales.ls.toFixed(2)} l/s)
            </Boton>
          )}
        </div>
      </Grupo>
    </div>
  );
};
