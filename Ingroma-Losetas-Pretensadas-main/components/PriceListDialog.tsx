import React, { useRef, useState } from 'react';
import { X, Download, Upload, Trash2, Tag, RefreshCw } from 'lucide-react';
import { PRICE_GROUPS, Prices, parseAmount, parsePricesCsv, pricesToCsv } from '../utils/costs';
import { fmt } from '../utils/format';

interface Props {
  isOpen: boolean;
  onClose: () => void;
  prices: Prices;
  currency: string;
  usdRate: number; // dólar del día, en `currency` por US$
  showUsd: boolean;
  onChange: (prices: Prices, currency: string, usd?: { usdRate: number; showUsd: boolean }) => void;
  highlight?: string[]; // claves que usa el caso abierto: se marcan y se listan primero
}

// Celda de precio: se escribe libre («1.234,5» o «1234.5») y se toma al salir del campo
const PriceInput = ({ value, onCommit }: { value?: number; onCommit: (v: number | undefined) => void }) => {
  const [text, setText] = useState<string>();
  const shown = text ?? (value ? fmt(value, value % 1 ? 2 : 0) : '');
  const commit = () => {
    if (text === undefined) return;
    const x = parseAmount(text);
    onCommit(text.trim() === '' || !(x > 0) ? undefined : x);
    setText(undefined);
  };
  return (
    <input
      type="text" inputMode="decimal" value={shown} placeholder="—"
      onChange={(e) => setText(e.target.value)} onBlur={commit}
      onKeyDown={(e) => { if (e.key === 'Enter') (e.target as HTMLInputElement).blur(); }}
      className="w-32 p-1.5 text-sm border border-slate-300 rounded focus:ring-2 focus:ring-blue-500 outline-none text-right font-mono"
    />
  );
};

// Lista de precios unitarios que usan el cómputo, la memoria y el buscador. Se guarda con el caso y queda recordada en
// este equipo. Se puede bajar como planilla (CSV), completarla en Excel y volver a cargarla.
const PriceListDialog: React.FC<Props> = ({ isOpen, onClose, prices, currency, usdRate, showUsd, onChange, highlight = [] }) => {
  const fileRef = useRef<HTMLInputElement>(null);
  const [message, setMessage] = useState<string>();
  const [onlyCase, setOnlyCase] = useState(highlight.length > 0);
  if (!isOpen) return null;

  const set = (key: string, v: number | undefined) => {
    const next = { ...prices };
    if (v === undefined) delete next[key]; else next[key] = v;
    onChange(next, currency);
  };
  const setUsd = (rate: number, show: boolean) => onChange(prices, currency, { usdRate: rate, showUsd: show && rate > 0 });

  // Cotización oficial vendedor del día (necesita internet; si falla se carga a mano)
  const fetchRate = () => {
    setMessage('Consultando la cotización…');
    fetch('https://dolarapi.com/v1/dolares/oficial')
      .then((r) => r.json())
      .then((j) => {
        if (!(j?.venta > 0)) throw new Error('sin dato');
        setUsd(j.venta, showUsd);
        setMessage(`Dólar oficial (venta) cargado: ${j.venta}.`);
      })
      .catch(() => setMessage('No se pudo consultar la cotización: cargala a mano.'));
  };

  const exportCsv = () => {
    // BOM para que Excel lea los acentos
    const url = URL.createObjectURL(new Blob(['﻿' + pricesToCsv(prices, currency)], { type: 'text/csv;charset=utf-8' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = 'precios_entrepisos.csv';
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  const importCsv = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    file.text().then((text) => {
      const r = parsePricesCsv(text);
      const n = Object.keys(r.prices).length;
      onChange({ ...prices, ...r.prices }, currency);
      setMessage(`${n} precio${n === 1 ? '' : 's'} cargado${n === 1 ? '' : 's'}${r.unknown.length ? `; filas no reconocidas: ${r.unknown.slice(0, 3).join(', ')}${r.unknown.length > 3 ? '…' : ''}` : ''}.`);
    });
  };

  const used = new Set(highlight);
  const groups = PRICE_GROUPS
    .map(g => ({ ...g, entries: onlyCase ? g.entries.filter(e => used.has(e.key)) : g.entries }))
    .filter(g => g.entries.length > 0);
  const count = Object.keys(prices).length;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm" onClick={onClose}>
      <div className="bg-white rounded-xl shadow-2xl max-w-2xl w-full border border-slate-200 flex flex-col max-h-[90vh]" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between p-4 border-b border-slate-200 bg-slate-50 rounded-t-xl">
          <div className="flex items-center gap-2 text-slate-800">
            <Tag size={18} className="text-blue-600" />
            <h2 className="font-bold">Lista de precios</h2>
            <span className="text-xs text-slate-500">({count} cargado{count === 1 ? '' : 's'})</span>
          </div>
          <button onClick={onClose} className="p-1 hover:bg-slate-200 rounded-full"><X size={20} className="text-slate-500" /></button>
        </div>

        <div className="px-5 pt-4 flex flex-wrap items-end gap-4 text-sm">
          <label className="text-xs text-slate-500">
            Moneda
            <input type="text" value={currency} maxLength={6} onChange={(e) => onChange(prices, e.target.value)}
              className="block w-20 p-1.5 text-sm border border-slate-300 rounded focus:ring-2 focus:ring-blue-500 outline-none" />
          </label>
          <div className="flex items-end gap-2">
            <label className="text-xs text-slate-500">
              Dólar del día ({currency} por US$)
              <span className="block"><PriceInput value={usdRate || undefined} onCommit={(v) => setUsd(v ?? 0, showUsd)} /></span>
            </label>
            <button onClick={fetchRate} title="Traer la cotización oficial (requiere internet)"
              className="p-2 mb-0.5 border border-slate-300 rounded hover:bg-slate-100 text-slate-600"><RefreshCw size={14} /></button>
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-600 pb-2">
            <input type="checkbox" checked={showUsd && usdRate > 0} disabled={!(usdRate > 0)} onChange={(e) => setUsd(usdRate, e.target.checked)} />
            Ver importes en US$
          </label>
          {highlight.length > 0 && (
            <label className="flex items-center gap-2 text-xs text-slate-600 pb-2">
              <input type="checkbox" checked={onlyCase} onChange={(e) => setOnlyCase(e.target.checked)} />
              Solo los ítems del caso abierto
            </label>
          )}
          <p className="text-[11px] text-slate-500 basis-full">
            Precios unitarios puestos en obra, sin IVA o con IVA según se prefiera (todos igual). Los ítems sin precio no suman
            al costo y se avisan. La mano de obra es por m² de entrepiso.
          </p>
        </div>

        <div className="p-5 overflow-y-auto space-y-5">
          {groups.map(g => (
            <div key={g.title}>
              <h3 className="text-xs font-bold uppercase tracking-wide text-slate-500 mb-1">{g.title}</h3>
              <table className="w-full text-sm">
                <tbody>
                  {g.entries.map(e => (
                    <tr key={e.key} className={`border-t border-slate-100 ${used.has(e.key) ? 'bg-blue-50/60' : ''}`}>
                      <td className="py-1 pr-2">{e.label}</td>
                      <td className="py-1 px-2 text-right whitespace-nowrap text-xs text-slate-500">{currency} /</td>
                      <td className="py-1 text-right w-32"><PriceInput value={prices[e.key]} onCommit={(v) => set(e.key, v)} /></td>
                      <td className="py-1 pl-2 text-xs text-slate-500 w-10">{e.unit}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        </div>

        <div className="p-4 border-t border-slate-200 bg-slate-50 rounded-b-xl flex flex-wrap gap-2 items-center">
          <button onClick={exportCsv} className="flex items-center gap-2 px-3 py-2 bg-white border border-slate-300 text-slate-700 rounded-lg text-sm hover:bg-slate-100">
            <Download size={16} /> Bajar planilla
          </button>
          <button onClick={() => fileRef.current?.click()} className="flex items-center gap-2 px-3 py-2 bg-white border border-slate-300 text-slate-700 rounded-lg text-sm hover:bg-slate-100">
            <Upload size={16} /> Cargar planilla
          </button>
          <input ref={fileRef} type="file" accept=".csv,.txt,text/csv,text/plain" className="hidden" onChange={importCsv} />
          <button
            onClick={() => { if (window.confirm('¿Borrar todos los precios?')) { onChange({}, currency); setMessage('Precios borrados.'); } }}
            className="flex items-center gap-2 px-3 py-2 text-red-600 rounded-lg text-sm hover:bg-red-50"
          >
            <Trash2 size={16} /> Borrar todos
          </button>
          <button onClick={onClose} className="ml-auto px-4 py-2 bg-slate-800 text-white rounded-lg text-sm hover:bg-slate-700">Listo</button>
          {message && <span className="basis-full text-xs text-slate-600">{message}</span>}
        </div>
      </div>
    </div>
  );
};

export default PriceListDialog;
