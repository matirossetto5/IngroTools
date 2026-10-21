import React, { useState } from 'react';
import { ClipboardList, Tag, AlertTriangle } from 'lucide-react';
import { Takeoff, TakeoffItem, TakeoffSettings, totalQty, totalUnit, withWaste } from '../utils/takeoff';
import { CostSummary, costTakeoff, moneyView, totalCost } from '../utils/costs';
import { fmt } from '../utils/format';
import PriceListDialog from './PriceListDialog';

// Hormigón y mortero (m³) y acero (kg) por m², con el desperdicio aplicado
const inSitu = (items: TakeoffItem[], waste: number) => ({
  concrete: items.reduce((s, it) => s + (it.unit === 'm³/m²' ? withWaste(it, waste) : it.unit === 'l/m²' ? withWaste(it, waste) / 1000 : 0), 0),
  steel: items.reduce((s, it) => s + (it.unit === 'kg/m²' ? withWaste(it, waste) : 0), 0),
});

const Table = ({ takeoff, settings }: { takeoff: Takeoff; settings: TakeoffSettings }) => {
  const { waste, area, edgeLength } = settings;
  const showWaste = waste > 0;
  const showTotal = area > 0;
  const cols = 3 + (showWaste ? 1 : 0) + (showTotal ? 1 : 0);
  const rows = (items: TakeoffItem[], measure: number, showMeasure: boolean) => items.map((it, i) => (
    <tr key={i} className="border-t border-slate-100">
      <td className="py-1.5 px-2">
        {it.item}
        {it.note && <div className="text-[11px] text-slate-400">{it.note}</div>}
      </td>
      <td className="py-1.5 px-2 text-right font-mono whitespace-nowrap">{fmt(it.qty, it.decimals)}</td>
      {showWaste && <td className="py-1.5 px-2 text-right font-mono whitespace-nowrap">{it.waste ? fmt(withWaste(it, waste), it.decimals) : '—'}</td>}
      <td className="py-1.5 px-2 whitespace-nowrap">{it.unit}</td>
      {showTotal && (
        <td className="py-1.5 px-2 text-right font-mono whitespace-nowrap">
          {showMeasure ? `${fmt(totalQty(it, waste, measure), totalUnit(it.unit) === 'u' ? 0 : it.decimals > 2 ? 2 : 1)} ${totalUnit(it.unit)}` : '—'}
        </td>
      )}
    </tr>
  ));
  const sum = inSitu(takeoff.perM2, waste);
  // Acero total de obra: el de los m² más las barras del voladizo por los metros de borde cargados
  const edgeSteel = takeoff.perEdge.reduce((acc, it) => acc + (it.unit === 'kg/m' ? totalQty(it, waste, edgeLength) : 0), 0);
  return (
    <table className="w-full text-sm border-collapse">
      <thead>
        <tr className="bg-slate-100 text-left">
          <th className="py-1 px-2">Por m² de entrepiso</th>
          <th className="py-1 px-2 text-right">Neto</th>
          {showWaste && <th className="py-1 px-2 text-right">Con {fmt(waste, waste % 1 ? 1 : 0)} %</th>}
          <th className="py-1 px-2">Unidad</th>
          {showTotal && <th className="py-1 px-2 text-right">Total ({fmt(area, area % 1 ? 1 : 0)} m²)</th>}
        </tr>
      </thead>
      <tbody>
        {rows(takeoff.perM2, area, true)}
        {takeoff.perEdge.length > 0 && (
          <>
            <tr className="bg-slate-100 text-left">
              <th className="py-1 px-2" colSpan={cols}>
                Por metro de borde de voladizo{showTotal && edgeLength > 0 ? ` (total: ${fmt(edgeLength, edgeLength % 1 ? 1 : 0)} m de borde)` : ''}
              </th>
            </tr>
            {rows(takeoff.perEdge, edgeLength, edgeLength > 0)}
          </>
        )}
        <tr className="border-t-2 border-slate-300 font-bold">
          <td className="py-1.5 px-2">En obra: hormigón y mortero / acero</td>
          <td className="py-1.5 px-2 text-right font-mono whitespace-nowrap" colSpan={cols - 1 - (showTotal ? 1 : 0)}>
            {fmt(sum.concrete, 3)} m³/m² · {fmt(sum.steel, 2)} kg/m²
          </td>
          {showTotal && (
            <td className="py-1.5 px-2 text-right font-mono whitespace-nowrap">
              {fmt(sum.concrete * area, 2)} m³ · {fmt(sum.steel * area + edgeSteel, 0)} kg{edgeSteel > 0 ? ' (con voladizo)' : ''}
            </td>
          )}
        </tr>
      </tbody>
    </table>
  );
};

const note = (s: TakeoffSettings) =>
  `${s.waste > 0 ? `Desperdicio del ${fmt(s.waste, s.waste % 1 ? 1 : 0)} % sobre hormigón, mortero, mallas, adherente, fijaciones, tornillos, conectores y barras (no sobre las piezas hechas a medida ni los puntales). ` : 'Cantidades netas, sin desperdicios. '}Mallas sin solapes. No incluye armadura negativa sobre apoyos, encadenados ni vigas.`;

// Análisis económico: cantidad con desperdicio en la unidad del precio, precio unitario, costo por m² y total de obra
const CostTable = ({ costs, settings }: { costs: CostSummary; settings: TakeoffSettings }) => {
  const { area, edgeLength } = settings;
  const showTotal = area > 0;
  const total = totalCost(costs, area, edgeLength);
  const share = (c: number) => (costs.costPerM2 > 0 ? `${fmt((100 * c) / costs.costPerM2, 0)} %` : '');
  const rows = (lines: CostSummary['perM2'], measure: number) => lines.filter(l => l.key !== undefined).map((l, i) => (
    <tr key={i} className="border-t border-slate-100">
      <td className="py-1.5 px-2">{l.item}</td>
      <td className="py-1.5 px-2 text-right font-mono whitespace-nowrap">{fmt(l.qty, l.qty < 1 ? 3 : 2)} {l.unit}</td>
      <td className="py-1.5 px-2 text-right font-mono whitespace-nowrap">
        {l.price === undefined ? <span className="text-amber-600">sin precio</span> : `${moneyView(l.price, settings)}/${l.unit}`}
      </td>
      <td className="py-1.5 px-2 text-right font-mono whitespace-nowrap">{l.price === undefined ? '—' : moneyView(l.cost, settings)}</td>
      <td className="py-1.5 px-2 text-right font-mono whitespace-nowrap text-slate-500">{lines === costs.perM2 && l.price !== undefined ? share(l.cost) : ''}</td>
      {showTotal && <td className="py-1.5 px-2 text-right font-mono whitespace-nowrap">{l.price === undefined || measure === 0 ? '—' : moneyView(l.cost * measure, settings)}</td>}
    </tr>
  ));
  const cols = showTotal ? 6 : 5;
  return (
    <table className="w-full text-sm border-collapse">
      <thead>
        <tr className="bg-slate-100 text-left">
          <th className="py-1 px-2">Por m² de entrepiso</th>
          <th className="py-1 px-2 text-right">Cantidad</th>
          <th className="py-1 px-2 text-right">Precio unitario</th>
          <th className="py-1 px-2 text-right">Costo / m²</th>
          <th className="py-1 px-2 text-right">%</th>
          {showTotal && <th className="py-1 px-2 text-right">Total ({fmt(area, area % 1 ? 1 : 0)} m²)</th>}
        </tr>
      </thead>
      <tbody>
        {rows(costs.perM2, area)}
        {costs.perEdge.length > 0 && (
          <>
            <tr className="bg-slate-100 text-left">
              <th className="py-1 px-2" colSpan={cols}>
                Por metro de borde de voladizo{showTotal && edgeLength > 0 ? ` (${fmt(edgeLength, edgeLength % 1 ? 1 : 0)} m de borde)` : ''}
              </th>
            </tr>
            {rows(costs.perEdge, edgeLength)}
          </>
        )}
        <tr className="border-t-2 border-slate-300 font-bold">
          <td className="py-1.5 px-2" colSpan={3}>Costo del entrepiso{costs.complete ? '' : ' (parcial: faltan precios)'}</td>
          <td className="py-1.5 px-2 text-right font-mono whitespace-nowrap">{moneyView(costs.costPerM2, settings)}/m²</td>
          <td />
          {showTotal && <td className="py-1.5 px-2 text-right font-mono whitespace-nowrap">{moneyView(total, settings)}</td>}
        </tr>
        {costs.perEdge.length > 0 && costs.costPerEdge > 0 && (
          <tr className="font-bold">
            <td className="py-1 px-2" colSpan={3}>Voladizo, por metro de borde</td>
            <td className="py-1 px-2 text-right font-mono whitespace-nowrap">{moneyView(costs.costPerEdge, settings)}/m</td>
            <td colSpan={cols - 4} />
          </tr>
        )}
      </tbody>
    </table>
  );
};

const costNote = (c: CostSummary, s: TakeoffSettings) =>
  `Precios de la lista cargada por el usuario, aplicados a las cantidades con ${s.waste > 0 ? `el ${fmt(s.waste, s.waste % 1 ? 1 : 0)} % de desperdicio` : 'desperdicio nulo'}. ` +
  (c.complete ? '' : `Sin precio (no suman): ${c.missing.join('; ')}. `) +
  'No incluye vigas, encadenados, armadura negativa sobre apoyos, transporte ni izaje salvo que estén en los precios.';

const field = "w-full p-1.5 text-sm border border-slate-300 rounded focus:ring-2 focus:ring-blue-500 outline-none text-right";

// Tarjeta del panel de resultados, con la superficie, el desperdicio y los precios editables
export const TakeoffCard: React.FC<{ takeoff?: Takeoff; settings: TakeoffSettings; onChange: (s: TakeoffSettings) => void; laborKey: string }> = ({ takeoff, settings, onChange, laborKey }) => {
  const [showPrices, setShowPrices] = useState(false);
  if (!takeoff) return null;
  const costs = costTakeoff(takeoff, settings.waste, settings.prices, laborKey);
  const priced = costs.perM2.some(l => l.price !== undefined) || costs.perEdge.some(l => l.price !== undefined);
  const caseKeys = [...costs.perM2, ...costs.perEdge].flatMap(l => (l.key ? [l.key] : []));
  const num = (k: 'area' | 'waste' | 'edgeLength', label: string, step: number) => (
    <label className="text-xs text-slate-500">
      {label}
      <input type="number" min={0} step={step} value={settings[k]}
        onChange={(e) => onChange({ ...settings, [k]: Math.max(0, parseFloat(e.target.value) || 0) })} className={field} />
    </label>
  );
  return (
    <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-200">
      <PriceListDialog
        isOpen={showPrices} onClose={() => setShowPrices(false)}
        prices={settings.prices} currency={settings.currency} highlight={caseKeys}
        usdRate={settings.usdRate} showUsd={settings.showUsd}
        onChange={(prices, currency, usd) => onChange({ ...settings, prices, currency, ...(usd ?? {}) })}
      />
      <div className="flex items-center gap-2 mb-4 border-b pb-2">
        <ClipboardList size={18} className="text-slate-600" />
        <h3 className="font-semibold text-slate-800">Cómputo de materiales y costo</h3>
        <button onClick={() => setShowPrices(true)}
          className="ml-auto flex items-center gap-1.5 px-3 py-1 text-xs font-medium rounded-lg border border-slate-300 text-slate-700 hover:bg-slate-100">
          <Tag size={14} /> {priced ? 'Editar precios' : 'Cargar precios'}
        </button>
      </div>
      <div className="grid grid-cols-3 gap-3 mb-4 max-w-xl">
        {num('area', 'Superficie del entrepiso (m²)', 10)}
        {num('waste', 'Desperdicio (%)', 1)}
        {takeoff.perEdge.length > 0 && num('edgeLength', 'Borde de voladizo (m)', 1)}
      </div>
      <Table takeoff={takeoff} settings={settings} />
      <p className="text-[11px] text-slate-500 mt-2">{note(settings)}</p>

      <h4 className="font-semibold text-slate-800 text-sm mt-6 mb-2">Análisis económico</h4>
      {priced ? (
        <>
          <CostTable costs={costs} settings={settings} />
          {!costs.complete && (
            <p className="text-[11px] text-amber-700 mt-2 flex gap-1.5"><AlertTriangle size={13} className="flex-none mt-0.5" />
              Faltan precios: {costs.missing.join('; ')}.</p>
          )}
          <p className="text-[11px] text-slate-500 mt-1">{costNote(costs, settings)}</p>
        </>
      ) : (
        <p className="text-sm text-slate-500">
          Cargue los precios unitarios (a mano o desde una planilla) para ver el costo por m² y el total de la obra.{' '}
          <button onClick={() => setShowPrices(true)} className="text-blue-600 hover:text-blue-800 font-medium">Cargar precios</button>
        </p>
      )}
    </div>
  );
};

// Sección de la memoria
export const TakeoffReportSection: React.FC<{ title: string; takeoff?: Takeoff; settings: TakeoffSettings; laborKey: string }> = ({ title, takeoff, settings, laborKey }) => {
  if (!takeoff) return null;
  const costs = costTakeoff(takeoff, settings.waste, settings.prices, laborKey);
  const priced = costs.perM2.some(l => l.price !== undefined) || costs.perEdge.some(l => l.price !== undefined);
  return (
    <>
      <section className="page-break-avoid">
        <h3 className="text-lg font-bold border-b border-slate-300 mb-3 text-slate-800 uppercase text-sm">{title}</h3>
        <Table takeoff={takeoff} settings={settings} />
        <p className="text-xs text-slate-500 italic mt-2">* {note(settings)}</p>
      </section>
      {priced && (
        <section className="page-break-avoid">
          <h4 className="font-bold text-slate-800 text-sm mb-2">Análisis económico</h4>
          <CostTable costs={costs} settings={settings} />
          <p className="text-xs text-slate-500 italic mt-2">* {costNote(costs, settings)}</p>
        </section>
      )}
    </>
  );
};
