import React, { useState } from 'react';
import { ClipboardList, Tag, AlertTriangle } from 'lucide-react';
import { Boton } from '@comun/ui';
import type { Takeoff, TakeoffSettings } from '../utils/takeoff';
import { costosDe, tablaComputo, tablaCosto } from '../utils/tablas';
import { RANGO } from '../utils/limites';
import { CampoNumero } from './campos';
import PriceListDialog from './PriceListDialog';
import { Tarjeta } from './resultados';
import Tabla from './Tabla';

// Cómputo y costo del panel de resultados, con la superficie, el desperdicio y los precios editables
export const TakeoffCard: React.FC<{ takeoff?: Takeoff; settings: TakeoffSettings; onChange: (s: TakeoffSettings) => void; laborKey: string }> = ({ takeoff, settings, onChange, laborKey }) => {
  const [showPrices, setShowPrices] = useState(false);
  if (!takeoff) return null;
  const costs = costosDe(takeoff, settings, laborKey);
  const cantidades = tablaComputo(takeoff, settings);
  const costo = tablaCosto(costs, settings);
  const set = (s: Partial<TakeoffSettings>) => onChange({ ...settings, ...s });
  return (
    <Tarjeta icono={ClipboardList} titulo="Cómputo de materiales y costo"
      derecha={<Boton onClick={() => setShowPrices(true)} className="flex items-center gap-1.5 !py-1 text-xs"><Tag size={14} /> {costo ? 'Editar precios' : 'Cargar precios'}</Boton>}>
      {showPrices && (
        <PriceListDialog onClose={() => setShowPrices(false)} settings={settings} onChange={set}
          highlight={[...costs.perM2, ...costs.perEdge].flatMap((l) => (l.key ? [l.key] : []))} />
      )}
      <div className="grid grid-cols-3 gap-3 mb-4 max-w-xl items-end">
        <CampoNumero etiqueta="Superficie" unidad="m²" valor={settings.area} rango={RANGO.superficie} onChange={(area) => set({ area })} />
        <CampoNumero etiqueta="Desperdicio" unidad="%" valor={settings.waste} rango={RANGO.desperdicio} onChange={(waste) => set({ waste })} />
        {takeoff.perEdge.length > 0 && <CampoNumero etiqueta="Borde de voladizo" unidad="m" valor={settings.edgeLength} rango={RANGO.borde} onChange={(edgeLength) => set({ edgeLength })} />}
      </div>
      <div className="overflow-x-auto"><Tabla {...cantidades} /></div>
      <p className="text-[11px] text-slate-500 mt-2">{cantidades.nota}</p>

      <h4 className="font-semibold text-slate-800 text-sm mt-6 mb-2">Análisis económico</h4>
      {costo ? (
        <>
          <div className="overflow-x-auto"><Tabla {...costo} /></div>
          {!costs.complete && (
            <p className="text-[11px] text-amber-700 mt-2 flex gap-1.5"><AlertTriangle size={13} className="flex-none mt-0.5" />Faltan precios: {costs.missing.join('; ')}.</p>
          )}
          <p className="text-[11px] text-slate-500 mt-1">{costo.nota}</p>
        </>
      ) : (
        <p className="text-sm text-slate-500">
          Cargá los precios unitarios (a mano o desde una planilla) para ver el costo por m² y el total de la obra.{' '}
          <button type="button" onClick={() => setShowPrices(true)} className="text-blue-600 hover:text-blue-800 font-medium">Cargar precios</button>
        </p>
      )}
    </Tarjeta>
  );
};
