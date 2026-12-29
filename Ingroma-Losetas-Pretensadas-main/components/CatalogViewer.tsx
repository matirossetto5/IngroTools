import React from 'react';
import { catalogForLine } from '../constants';
import type { InputState } from '../types';
import { fmt, fmtMax } from '../utils/format';
import Ventana from './Ventana';

// Tabla de momentos admisibles de la ficha, para la línea elegida
const CatalogViewer: React.FC<{ selection: InputState['selection']; onClose: () => void }> = ({ selection, onClose }) => {
  const catalog = catalogForLine(selection.line);
  const isShap30 = selection.line === 'SHAP 30';
  const types = [...new Set(catalog.map((c) => c.type))];
  const series = [...new Set(catalog.map((c) => c.series))].sort((a, b) => a - b);
  return (
    <Ventana titulo={`${selection.line}: momentos admisibles`} onCerrar={onClose}>
      <div className="p-5 space-y-3">
        <p className="text-sm text-slate-600 bg-blue-50 border border-blue-100 p-3 rounded">
          Momento admisible de servicio, Madm, en kgm/m (ficha técnica SHAP LHP rev. 0.7). Sin capa, la serie alcanza si el Madm supera
          (peso propio + cargas)·(luz libre + 0,10)²/8.
        </p>
        <table className="w-full text-sm border-collapse">
          <thead>
            <tr className="bg-slate-50 text-slate-600 border-b-2 border-slate-200">
              <th className="p-3 text-left">Espesor</th>
              {series.map((s) => <th key={s} className="p-3 text-center">Serie {catalog.find((c) => c.series === s)?.seriesLabel ?? s}</th>)}
            </tr>
          </thead>
          <tbody>
            {types.map((type) => {
              const first = catalog.find((c) => c.type === type)!;
              return (
                <tr key={type} className="border-b border-slate-100 last:border-0">
                  <td className="p-3 font-medium text-slate-700">
                    {isShap30 ? 'SHAP 30' : `LH-${first.thickness}`} ({fmtMax(first.thickness)} cm)
                    <div className="text-xs text-slate-500 font-normal">{first.weight} kg/m² · mortero {fmt(first.mortar ?? 0, 1)} l/m</div>
                  </td>
                  {series.map((s) => {
                    const e = catalog.find((c) => c.type === type && c.series === s);
                    const selected = selection.type === type && selection.series === s;
                    return (
                      <td key={s} className={`p-3 text-center font-mono ${selected ? 'bg-blue-50 font-bold text-blue-700' : 'text-slate-600'}`}>
                        {e ? fmt(e.madm) : '—'}
                        {e?.madmTopping && <div className="text-[11px] text-slate-500 font-sans font-normal">con capa: {e.madmTopping.map((t) => fmt(t.madm)).join(' / ')}</div>}
                        {e?.pieceLength && <div className="text-[11px] text-slate-500 font-sans font-normal">{fmt(e.pieceLength.min, 2)} a {fmt(e.pieceLength.max, 2)} m</div>}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
        {isShap30 && <p className="text-xs text-slate-500">Serie C con capa: 2.098 kgm/m para luz libre de 4,60 m o menor y 1.757 kgm/m para más luz.</p>}
      </div>
    </Ventana>
  );
};

export default CatalogViewer;
