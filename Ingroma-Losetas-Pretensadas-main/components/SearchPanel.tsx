import React, { useMemo, useState } from 'react';
import { ArrowRight, CheckCircle, Scale, Tag, XCircle } from 'lucide-react';
import { Boton, Grupo } from '@comun/ui';
import { SHAP_GRADES } from '../constants';
import { costTakeoff, moneyView } from '../utils/costs';
import { fmt, fmtMax } from '../utils/format';
import { RANGO } from '../utils/limites';
import { Candidate, SearchInputs, axisSpan, rankByCost, searchAll } from '../utils/optimizer';
import { TakeoffSettings, priceKeys } from '../utils/takeoff';
import PriceListDialog from './PriceListDialog';
import { TRAMOS } from './SteelDeckForm';
import { CampoNumero, Opciones } from './campos';

export const SearchForm: React.FC<{ data: SearchInputs; onChange: (d: SearchInputs) => void }> = ({ data, onChange }) => {
  const set = (d: Partial<SearchInputs>) => onChange({ ...data, ...d });
  return (
    <div className="space-y-4">
      <Grupo titulo="Datos del entrepiso">
        <CampoNumero etiqueta="Luz libre entre apoyos" unidad="m" valor={data.clearSpan} rango={RANGO.luz} onChange={(clearSpan) => set({ clearSpan })} />
        <CampoNumero etiqueta="Ancho de la viga de apoyo" unidad="m" valor={data.supportWidth} rango={RANGO.apoyo} onChange={(supportWidth) => set({ supportWidth })}
          nota={`El steel deck se verifica entre ejes: ${fmt(axisSpan(data), 2)} m.`} />
        <CampoNumero etiqueta="Muerta adicional" unidad="kg/m²" valor={data.deadLoad} rango={RANGO.carga} onChange={(deadLoad) => set({ deadLoad })} />
        <CampoNumero etiqueta="Sobrecarga de uso" unidad="kg/m²" valor={data.liveLoad} rango={RANGO.carga} onChange={(liveLoad) => set({ liveLoad })} />
      </Grupo>
      <Grupo titulo="Losas SHAP con capa">
        <CampoNumero etiqueta="Espesor de la capa" unidad="cm" valor={data.toppingThickness * 100} rango={RANGO.capa} onChange={(cm) => set({ toppingThickness: cm / 100 })} />
        <Opciones etiqueta="Hormigón de la capa" columnas="grid-cols-4" valor={data.toppingGrade} onChange={(toppingGrade) => set({ toppingGrade })} opciones={SHAP_GRADES.map((g) => [g, `H${g}`])} />
      </Grupo>
      <Grupo titulo="Steel deck">
        <Opciones etiqueta="Tramos de cada placa al hormigonar" valor={data.deckSpans} onChange={(deckSpans) => set({ deckSpans })} opciones={TRAMOS} />
      </Grupo>
    </div>
  );
};

// Costo por m² de una opción con la lista de precios (con desperdicio y mano de obra del sistema)
type CostOf = (c: Candidate) => { value: number; complete: boolean } | undefined;

interface ListProps {
  title: string;
  list: Candidate[]; // ya ordenada
  onPick: (c: Candidate) => void;
  costOf: CostOf;
  money: (x: number) => string;
}

const CompareCard: React.FC<ListProps> = ({ title, list, onPick, costOf, money }) => {
  const c = list.find((x) => x.passed);
  const cost = c && costOf(c);
  return (
    <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-5 flex-1">
      <p className="text-xs font-semibold uppercase tracking-wide text-blue-600">{title}</p>
      {c ? (
        <>
          <p className="text-lg font-bold text-slate-800 mt-1">{c.name}</p>
          <dl className="mt-3 space-y-1 text-sm">
            {([
              ...(cost ? [['Costo', `${money(cost.value)}/m²${cost.complete ? '' : ' *'}`]] : []),
              ['Peso propio', `${fmt(c.weight)} kg/m²`],
              ['Espesor total', `${fmt(c.thickness, 1)} cm`],
              ['Relación de uso', `${fmt(c.ratio * 100)} %`],
              ['Gobierna', c.governing],
              ['Hormigón en obra', `${fmt(c.concreteInSitu, 3)} m³/m²`],
              ['Acero en obra', `${fmt(c.steelInSitu, 2)} kg/m²`],
              ['Puntales al hormigonar', c.shoring],
              ['Reacción en viga interior', `${fmt(c.reaction)} kg/m`],
            ] as [string, string][]).map(([k, v]) => (
              <div key={k} className="flex justify-between gap-3"><dt className="text-slate-500">{k}</dt><dd className="text-right">{v}</dd></div>
            ))}
          </dl>
          <Boton variante="primario" onClick={() => onPick(c)} className="mt-4 w-full flex items-center justify-center gap-2">Abrir y ver la memoria <ArrowRight size={14} /></Boton>
        </>
      ) : (
        <p className="text-sm text-red-600 mt-2">Ninguna opción verifica con estos datos.</p>
      )}
    </div>
  );
};

const CandidateTable: React.FC<ListProps & { currency: string; byCost: boolean }> = ({ title, list, onPick, costOf, currency, byCost }) => {
  const [all, setAll] = useState(false);
  const passing = list.filter((c) => c.passed);
  const shown = all ? list : passing.slice(0, 10);
  return (
    <div className="bg-white rounded-xl shadow-sm border border-slate-200 overflow-x-auto">
      <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex justify-between items-center gap-3">
        <h3 className="font-semibold text-slate-800 text-sm">{title}: {passing.length} de {list.length} verifican</h3>
        <button type="button" onClick={() => setAll(!all)} className="text-xs text-blue-600 hover:text-blue-800">{all ? `Ver las 10 más ${byCost ? 'económicas' : 'livianas'}` : 'Ver todas'}</button>
      </div>
      <table className="w-full text-xs">
        <thead>
          <tr className="text-slate-500 text-left">
            <th className="p-2"><span className="sr-only">Estado</span></th><th className="p-2">Opción</th>{byCost && <th className="p-2 text-right">Costo ({currency}/m²)</th>}<th className="p-2 text-right">Peso (kg/m²)</th>
            <th className="p-2 text-right">Espesor (cm)</th><th className="p-2 text-right">Uso</th><th className="p-2">Gobierna o falla</th><th className="p-2">Puntales</th><th className="p-2"><span className="sr-only">Abrir</span></th>
          </tr>
        </thead>
        <tbody>
          {shown.map((c) => {
            const cost = costOf(c);
            return (
              <tr key={c.name} className="border-t border-slate-100 hover:bg-slate-50">
                <td className="p-2">{c.passed ? <CheckCircle size={14} aria-label="Verifica" className="text-emerald-500" /> : <XCircle size={14} aria-label="No verifica" className="text-red-500" />}</td>
                <td className="p-2 font-medium text-slate-700">{c.name}</td>
                {byCost && <td className="p-2 text-right font-mono whitespace-nowrap">{cost ? `${fmt(cost.value)}${cost.complete ? '' : ' *'}` : '—'}</td>}
                <td className="p-2 text-right font-mono">{fmt(c.weight)}</td>
                <td className="p-2 text-right font-mono">{fmt(c.thickness, 1)}</td>
                <td className="p-2 text-right font-mono whitespace-nowrap">{fmt(c.ratio * 100)} %</td>
                <td className="p-2 text-slate-500">{c.passed ? c.governing : c.failed.join(', ')}</td>
                <td className="p-2 whitespace-nowrap">{c.shoring}</td>
                <td className="p-2"><button type="button" onClick={() => onPick(c)} className="text-blue-600 hover:text-blue-800">Abrir</button></td>
              </tr>
            );
          })}
          {shown.length === 0 && <tr><td colSpan={byCost ? 9 : 8} className="p-3 text-slate-500">Ninguna opción verifica: ver todas para saber qué falla.</td></tr>}
        </tbody>
      </table>
    </div>
  );
};

interface Props {
  data: SearchInputs;
  onPick: (c: Candidate) => void; // abre la opción en la pestaña de su sistema
  takeoffSettings: TakeoffSettings; // desperdicio y lista de precios
  onTakeoffSettings: (s: TakeoffSettings) => void;
}

const SearchPanel: React.FC<Props> = ({ data, onPick, takeoffSettings, onTakeoffSettings }) => {
  const [showPrices, setShowPrices] = useState(false);
  const res = useMemo(() => searchAll(data), [data]);
  const { prices, waste } = takeoffSettings;
  const currency = takeoffSettings.showUsd && takeoffSettings.usdRate > 0 ? 'US$' : takeoffSettings.currency;
  const byCost = Object.keys(prices).length > 0;
  const { shap, deck, costOf } = useMemo(() => {
    const cache = new Map<Candidate, ReturnType<CostOf>>();
    const costOf: CostOf = (c) => {
      if (!cache.has(c)) {
        const k = c.takeoff && costTakeoff(c.takeoff, waste, prices, c.system === 'losetas' ? priceKeys.laborShap : priceKeys.laborDeck);
        // Sin precio de la losa o de la placa (el primer ítem) no se muestra un costo: sería engañosamente bajo
        cache.set(c, k && k.perM2[0]?.price !== undefined ? { value: k.costPerM2, complete: k.complete } : undefined);
      }
      return cache.get(c);
    };
    return byCost ? { shap: rankByCost(res.shap, costOf), deck: rankByCost(res.deck, costOf), costOf } : { ...res, costOf };
  }, [res, prices, waste, byCost]);
  const comun = { onPick, costOf, money: (x: number) => moneyView(x, takeoffSettings) };
  return (
    <div className="space-y-6">
      {showPrices && <PriceListDialog onClose={() => setShowPrices(false)} settings={takeoffSettings} onChange={(s) => onTakeoffSettings({ ...takeoffSettings, ...s })} />}
      <div className="flex items-center gap-2 text-slate-700">
        <Scale size={18} />
        <h2 className="font-semibold mr-auto">La opción {byCost ? 'más económica' : 'más liviana'} de cada sistema que verifica todo</h2>
        <Boton onClick={() => setShowPrices(true)} className="flex items-center gap-1.5 !py-1 text-xs"><Tag size={14} /> {byCost ? 'Editar precios' : 'Cargar precios'}</Boton>
      </div>
      <div className="flex flex-col md:flex-row gap-4">
        <CompareCard title="Losa hueca SHAP" list={shap} {...comun} />
        <CompareCard title="Steel deck Alcor 75" list={deck} {...comun} />
      </div>
      <p className="text-xs text-slate-500">
        {byCost
          ? `Ordenadas por costo por m², con ${fmtMax(waste)} % de desperdicio y mano de obra. El asterisco indica que falta el precio de algún ítem; sin precio de la losa o de la placa no se muestra el costo. Las incompletas van después, por peso. `
          : 'Ordenadas por peso propio, que da idea del costo y de la carga sobre la estructura; con precios cargados se ordenan por costo. '}
        Las SHAP se verifican con la luz libre + 0,10 m, como su ficha, y el steel deck entre ejes de apoyo. Las reacciones son de servicio, en una viga interior con tramos simples entre ejes.
      </p>
      <CandidateTable title="Losas huecas SHAP" list={shap} currency={currency} byCost={byCost} {...comun} />
      <CandidateTable title="Steel deck Alcor 75" list={deck} currency={currency} byCost={byCost} {...comun} />
    </div>
  );
};

export default SearchPanel;
