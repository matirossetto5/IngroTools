import React, { useMemo, useState } from 'react';
import { Search, Scale, ArrowRight, CheckCircle, XCircle, Tag } from 'lucide-react';
import { Candidate, SearchInputs, axisSpan, rankByCost, searchAll } from '../utils/optimizer';
import { TakeoffSettings, priceKeys } from '../utils/takeoff';
import { costTakeoff, moneyView } from '../utils/costs';
import PriceListDialog from './PriceListDialog';
import { SpanCount } from '../steelDeck/alcor75';
import { fmt } from '../utils/format';

interface Props {
  data: SearchInputs;
  onChange: (d: SearchInputs) => void;
  onPick: (c: Candidate) => void; // abre la opción en la pestaña de su sistema
  takeoffSettings: TakeoffSettings; // desperdicio y lista de precios
  onTakeoffSettings: (s: TakeoffSettings) => void;
}

// Costo por m² de una opción con la lista de precios (con desperdicio y mano de obra del sistema)
type CostOf = (c: Candidate) => { value: number; complete: boolean } | undefined;

const inputClass = "w-full p-2 text-sm border border-slate-300 rounded focus:ring-2 focus:ring-blue-500 outline-none";

export const SearchForm: React.FC<{ data: SearchInputs; onChange: (d: SearchInputs) => void }> = ({ data, onChange }) => {
  const set = <K extends keyof SearchInputs>(k: K, v: SearchInputs[K]) => onChange({ ...data, [k]: v });
  const num = (k: keyof SearchInputs, label: string, step: number, help?: string) => (
    <div className="mb-3">
      <label className="block text-xs font-medium text-slate-500 mb-1">{label}</label>
      <input type="number" value={data[k] as number} step={step} min={0}
        onChange={(e) => set(k, parseFloat(e.target.value) as any)} className={inputClass} />
      {help && <p className="text-[10px] text-slate-400 italic mt-1">{help}</p>}
    </div>
  );
  return (
    <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-100">
      <div className="flex items-center gap-2 mb-4 text-slate-700 font-semibold border-b pb-2">
        <Search size={18} />
        <h3>Datos del entrepiso</h3>
      </div>
      {num('clearSpan', 'Luz libre entre apoyos (m)', 0.05)}
      {num('supportWidth', 'Ancho de la viga de apoyo (m)', 0.05, `Steel deck se verifica entre ejes: ${fmt(axisSpan(data), 2)} m.`)}
      {num('deadLoad', 'Muerta adicional (kg/m²)', 10)}
      {num('liveLoad', 'Sobrecarga de uso (kg/m²)', 10)}
      {num('toppingThickness', 'Capa de compresión SHAP (m)', 0.01, 'Para las opciones «con capa».')}
      <label className="block text-xs font-medium text-slate-500 mb-1">Tramos de placa al hormigonar (steel deck)</label>
      <div className="grid grid-cols-3 gap-2">
        {([1, 2, 3] as SpanCount[]).map(n => (
          <button key={n} onClick={() => set('deckSpans', n)}
            className={`py-1.5 text-xs rounded border ${data.deckSpans === n ? 'bg-slate-700 text-white border-slate-700 font-bold' : 'bg-white text-slate-600 border-slate-200'}`}>
            {n === 1 ? 'Simple' : n === 2 ? 'Doble' : 'Triple+'}
          </button>
        ))}
      </div>
    </div>
  );
};

const CompareCard = ({ title, c, onPick, costOf, money }: { title: string, c?: Candidate, onPick: (c: Candidate) => void, costOf: CostOf, money: (x: number) => string }) => (
  <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-5 flex-1">
    <p className="text-xs font-semibold uppercase tracking-wide text-blue-600">{title}</p>
    {c ? (
      <>
        <p className="text-lg font-bold text-slate-800 mt-1">{c.name}</p>
        <dl className="mt-3 space-y-1 text-sm">
          {costOf(c) && (
            <div className="flex justify-between font-semibold">
              <dt className="text-slate-700">Costo</dt>
              <dd className="font-mono">{money(costOf(c)!.value)}/m²{costOf(c)!.complete ? '' : ' *'}</dd>
            </div>
          )}
          <div className="flex justify-between"><dt className="text-slate-500">Peso propio</dt><dd className="font-mono">{fmt(c.weight)} kg/m²</dd></div>
          <div className="flex justify-between"><dt className="text-slate-500">Espesor total</dt><dd className="font-mono">{fmt(c.thickness, 1)} cm</dd></div>
          <div className="flex justify-between"><dt className="text-slate-500">Relación de uso</dt><dd className="font-mono">{fmt(c.ratio * 100, 1)} %</dd></div>
          <div className="flex justify-between"><dt className="text-slate-500">Gobierna</dt><dd className="text-right text-xs">{c.governing}</dd></div>
          <div className="flex justify-between"><dt className="text-slate-500">Hormigón en obra</dt><dd className="font-mono">{fmt(c.concreteInSitu, 3)} m³/m²</dd></div>
          <div className="flex justify-between"><dt className="text-slate-500">Acero en obra</dt><dd className="font-mono">{fmt(c.steelInSitu, 2)} kg/m²</dd></div>
          <div className="flex justify-between"><dt className="text-slate-500">Puntales al hormigonar</dt><dd>{c.shoring}</dd></div>
          <div className="flex justify-between"><dt className="text-slate-500">Reacción viga interior</dt><dd className="font-mono">{fmt(c.reaction)} kg/m</dd></div>
        </dl>
        <button onClick={() => onPick(c)} className="mt-4 w-full flex items-center justify-center gap-2 px-3 py-2 bg-slate-800 text-white rounded-lg text-sm hover:bg-slate-700">
          Abrir y ver la memoria <ArrowRight size={14} />
        </button>
      </>
    ) : (
      <p className="text-sm text-red-600 mt-2">Ninguna opción verifica con estos datos.</p>
    )}
  </div>
);

const CandidateTable = ({ title, list, onPick, costOf, money, currency, byCost }: { title: string, list: Candidate[], onPick: (c: Candidate) => void, costOf: CostOf, money: (x: number) => string, currency: string, byCost: boolean }) => {
  const [all, setAll] = useState(false);
  const passing = list.filter(c => c.passed).length;
  const shown = all ? list : list.filter(c => c.passed).slice(0, 10);
  return (
    <div className="bg-white rounded-xl shadow-sm border border-slate-200 overflow-x-auto">
      <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex justify-between items-center">
        <h3 className="font-semibold text-slate-800 text-sm">{title} — {passing} de {list.length} verifican</h3>
        <button onClick={() => setAll(!all)} className="text-xs text-blue-600 hover:text-blue-800">{all ? `Ver las 10 más ${byCost ? 'económicas' : 'livianas'}` : 'Ver todas'}</button>
      </div>
      <table className="w-full text-xs">
        <thead>
          <tr className="text-slate-500 text-left">
            <th className="p-2"></th><th className="p-2">Opción</th>{byCost && <th className="p-2 text-right">Costo ({currency}/m²)</th>}<th className="p-2 text-right">Peso (kg/m²)</th>
            <th className="p-2 text-right">Espesor (cm)</th><th className="p-2 text-right">Uso</th><th className="p-2">Gobierna / falla</th><th className="p-2">Puntales</th><th className="p-2"></th>
          </tr>
        </thead>
        <tbody>
          {shown.map((c, i) => (
            <tr key={i} className="border-t border-slate-100 hover:bg-slate-50">
              <td className="p-2">{c.passed ? <CheckCircle size={14} className="text-emerald-500" /> : <XCircle size={14} className="text-red-500" />}</td>
              <td className="p-2 font-medium text-slate-700">{c.name}</td>
              {byCost && (
                <td className="p-2 text-right font-mono whitespace-nowrap">
                  {costOf(c) ? `${fmt(costOf(c)!.value)}${costOf(c)!.complete ? '' : ' *'}` : '—'}
                </td>
              )}
              <td className="p-2 text-right font-mono">{fmt(c.weight)}</td>
              <td className="p-2 text-right font-mono">{fmt(c.thickness, 1)}</td>
              <td className="p-2 text-right font-mono whitespace-nowrap">{fmt(c.ratio * 100, 0)} %</td>
              <td className="p-2 text-slate-500">{c.passed ? c.governing : c.failed.join(', ')}</td>
              <td className="p-2">{c.shoring}</td>
              <td className="p-2"><button onClick={() => onPick(c)} className="text-blue-600 hover:text-blue-800">Abrir</button></td>
            </tr>
          ))}
          {shown.length === 0 && <tr><td colSpan={byCost ? 9 : 8} className="p-3 text-slate-500">Ninguna opción verifica: ver todas para saber qué falla.</td></tr>}
        </tbody>
      </table>
    </div>
  );
};

const SearchPanel: React.FC<Props> = ({ data, onPick, takeoffSettings, onTakeoffSettings }) => {
  const [showPrices, setShowPrices] = useState(false);
  const res = useMemo(() => searchAll(data), [data]);
  const { prices, waste } = takeoffSettings;
  const currency = takeoffSettings.showUsd && takeoffSettings.usdRate > 0 ? 'US$' : takeoffSettings.currency;
  const money = (x: number) => moneyView(x, takeoffSettings);
  const costOf = useMemo<CostOf>(() => {
    const cache = new Map<Candidate, ReturnType<CostOf>>();
    return (c) => {
      if (!cache.has(c)) {
        const k = c.takeoff && costTakeoff(c.takeoff, waste, prices, c.system === 'losetas' ? priceKeys.laborShap : priceKeys.laborDeck);
        // Sin precio de la losa o de la placa (el primer ítem) no se muestra un costo: sería engañosamente bajo
        cache.set(c, k && k.perM2[0]?.price !== undefined ? { value: k.costPerM2, complete: k.complete } : undefined);
      }
      return cache.get(c);
    };
  }, [prices, waste]);
  const byCost = Object.keys(prices).length > 0;
  const shap = byCost ? rankByCost(res.shap, costOf) : res.shap;
  const deck = byCost ? rankByCost(res.deck, costOf) : res.deck;
  const best = (list: Candidate[]) => list.find(c => c.passed);
  return (
    <div className="space-y-6">
      <PriceListDialog
        isOpen={showPrices} onClose={() => setShowPrices(false)} prices={prices} currency={takeoffSettings.currency}
        usdRate={takeoffSettings.usdRate} showUsd={takeoffSettings.showUsd}
        onChange={(p, cur, usd) => onTakeoffSettings({ ...takeoffSettings, prices: p, currency: cur, ...(usd ?? {}) })}
      />
      <div className="flex items-center gap-2 text-slate-700">
        <Scale size={18} />
        <h2 className="font-semibold">Comparación: la opción {byCost ? 'más económica' : 'más liviana'} de cada sistema que verifica todo</h2>
        <button onClick={() => setShowPrices(true)}
          className="ml-auto flex items-center gap-1.5 px-3 py-1 text-xs font-medium rounded-lg border border-slate-300 text-slate-700 hover:bg-slate-100 bg-white">
          <Tag size={14} /> {byCost ? 'Editar precios' : 'Cargar precios'}
        </button>
      </div>
      <div className="flex flex-col md:flex-row gap-4">
        <CompareCard title="Losa hueca SHAP" c={best(shap)} onPick={onPick} costOf={costOf} money={money} />
        <CompareCard title="Steel deck Alcor 75" c={best(deck)} onPick={onPick} costOf={costOf} money={money} />
      </div>
      <p className="text-xs text-slate-500">
        {byCost
          ? <>Ordenadas por costo por m² con la lista de precios (materiales con {fmt(waste, waste % 1 ? 1 : 0)} % de desperdicio y mano de obra); * faltan precios de algún ítem; las que no tienen precio de la losa o la placa no muestran costo. Las incompletas van después, ordenadas por peso.{' '}</>
          : <>Ordenadas por peso propio (indicador de costo y de carga sobre la estructura); con precios cargados se ordenan por costo.{' '}</>}
        SHAP se verifica con la luz libre (+0,10 m, como su ficha);
        steel deck entre ejes de apoyo. Las reacciones son de servicio, viga interior con tramos simples entre ejes.
      </p>
      <CandidateTable title="Losas huecas SHAP" list={shap} onPick={onPick} costOf={costOf} money={money} currency={currency} byCost={byCost} />
      <CandidateTable title="Steel deck Alcor 75" list={deck} onPick={onPick} costOf={costOf} money={money} currency={currency} byCost={byCost} />
    </div>
  );
};

export default SearchPanel;
