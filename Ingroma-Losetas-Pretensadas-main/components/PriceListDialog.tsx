import React, { useRef, useState } from 'react';
import { Download, Upload, Trash2, RefreshCw } from 'lucide-react';
import { confirmar } from '@comun/Dialogo';
import { Boton } from '@comun/ui';
import { PRICE_GROUPS, parsePricesCsv, pricesToCsv } from '../utils/costs';
import { fmt, parseAmount } from '../utils/format';
import type { TakeoffSettings } from '../utils/takeoff';
import Ventana from './Ventana';

interface Props {
  settings: TakeoffSettings;
  onChange: (s: Partial<TakeoffSettings>) => void;
  onClose: () => void;
  highlight?: string[]; // claves que usa el caso abierto: se marcan y se pueden ver solas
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
const PriceListDialog: React.FC<Props> = ({ settings, onChange, onClose, highlight = [] }) => {
  const { prices, currency, usdRate, showUsd } = settings;
  const fileRef = useRef<HTMLInputElement>(null);
  const [message, setMessage] = useState<string>();
  const [onlyCase, setOnlyCase] = useState(highlight.length > 0);

  const set = (key: string, v: number | undefined) => {
    const next = { ...prices };
    if (v === undefined) delete next[key]; else next[key] = v;
    onChange({ prices: next });
  };
  const setUsd = (rate: number, show: boolean) => onChange({ usdRate: rate, showUsd: show && rate > 0 });

  // Cotización oficial vendedor del día (necesita internet; si falla se carga a mano)
  const fetchRate = () => {
    setMessage('Consultando la cotización…');
    fetch('https://dolarapi.com/v1/dolares/oficial')
      .then((r) => r.json())
      .then((j) => {
        if (!(j?.venta > 0)) throw new Error('sin dato');
        setUsd(j.venta, showUsd);
        setMessage(`Dólar oficial (venta) cargado: ${fmt(j.venta, 2)}.`);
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
      onChange({ prices: { ...prices, ...r.prices } });
      setMessage(`${n} precio${n === 1 ? '' : 's'} cargado${n === 1 ? '' : 's'}${r.unknown.length ? `; filas no reconocidas: ${r.unknown.slice(0, 3).join(', ')}${r.unknown.length > 3 ? '…' : ''}` : ''}.`);
    });
  };

  const clear = async () => {
    if (!await confirmar('Borrar los precios', 'Se borran todos los precios cargados. Se puede recuperar con Deshacer.', 'Borrar todos')) return;
    onChange({ prices: {} });
    setMessage('Precios borrados.');
  };

  const used = new Set(highlight);
  const groups = PRICE_GROUPS
    .map(g => ({ ...g, entries: onlyCase ? g.entries.filter(e => used.has(e.key)) : g.entries }))
    .filter(g => g.entries.length > 0);
  const count = Object.keys(prices).length;

  return (
    <Ventana titulo={<>Lista de precios <span className="text-xs font-normal text-slate-500">({count} cargado{count === 1 ? '' : 's'})</span></>} onCerrar={onClose}
      pie={(
        <div className="flex flex-wrap gap-2 items-center">
          <Boton onClick={exportCsv} className="flex items-center gap-2"><Download size={16} /> Bajar planilla</Boton>
          <Boton onClick={() => fileRef.current?.click()} className="flex items-center gap-2"><Upload size={16} /> Cargar planilla</Boton>
          <input ref={fileRef} type="file" accept=".csv,.txt,text/csv,text/plain" className="hidden" onChange={importCsv} />
          <Boton onClick={clear} disabled={count === 0} className="flex items-center gap-2 !text-red-600"><Trash2 size={16} /> Borrar todos</Boton>
          <Boton variante="primario" onClick={onClose} className="ml-auto">Listo</Boton>
          {message && <span role="status" className="basis-full text-xs text-slate-600">{message}</span>}
        </div>
      )}>
      <div className="px-5 pt-4 flex flex-wrap items-end gap-4 text-sm">
        <label className="text-xs text-slate-500">
          Moneda
          <input type="text" value={currency} maxLength={6} onChange={(e) => onChange({ currency: e.target.value })}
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
          Precios unitarios puestos en obra, todos con IVA o todos sin IVA. Los ítems sin precio no suman
          al costo y se avisan. La mano de obra es por m² de entrepiso.
        </p>
      </div>

      <div className="p-5 space-y-5">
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
    </Ventana>
  );
};

export default PriceListDialog;
