import React from 'react';
import { catalogForLine } from '../constants';
import { X, BookOpen } from 'lucide-react';

interface Props {
  line: string;
  isOpen: boolean;
  onClose: () => void;
  currentType: string;
  currentSeries: number;
}

const CatalogViewer: React.FC<Props> = ({ line, isOpen, onClose, currentType, currentSeries }) => {
  if (!isOpen) return null;

  const catalog = catalogForLine(line);
  const isShap30 = line === 'SHAP 30';

  // Extract unique types and series
  const types = Array.from(new Set(catalog.map(c => c.type)));
  const series = Array.from(new Set(catalog.map(c => c.series))).sort((a, b) => a - b);
  const seriesName = (s: number) => catalog.find(c => c.series === s)?.seriesLabel ?? s;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm animate-in fade-in duration-200">
      <div className="bg-white rounded-xl shadow-2xl max-w-2xl w-full overflow-hidden border border-slate-200">

        {/* Header */}
        <div className="flex items-center justify-between p-4 border-b border-slate-200 bg-slate-50">
          <div className="flex items-center gap-2 text-slate-800">
            <BookOpen size={20} className="text-blue-600" />
            <h2 className="font-bold">Catálogo {line} - Momentos Admisibles</h2>
          </div>
          <button onClick={onClose} className="p-1 hover:bg-slate-200 rounded-full transition-colors">
            <X size={20} className="text-slate-500" />
          </button>
        </div>

        {/* Content */}
        <div className="p-6 overflow-x-auto">
          <div className="mb-4 text-sm text-slate-500 bg-blue-50 border border-blue-100 p-3 rounded">
            Momento admisible de servicio (M<sub>adm</sub>) en kgm/m, ficha técnica SHAP LHP rev. 0.7.
            <br/>
            Seleccione la serie cuyo M<sub>adm</sub> supere (peso propio + cargas)·(L + 0,10)²/8.
          </div>

          <table className="w-full text-sm border-collapse">
            <thead>
              <tr>
                <th className="p-3 border-b-2 border-slate-200 text-left text-slate-600 font-bold bg-slate-50">Espesor</th>
                {series.map(s => (
                  <th key={s} className="p-3 border-b-2 border-slate-200 text-center text-slate-600 font-bold bg-slate-50">
                    Serie {seriesName(s)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {types.map(type => {
                  const first = catalog.find(c => c.type === type)!;
                  return (
                    <tr key={type} className="hover:bg-slate-50 transition-colors border-b border-slate-100 last:border-0">
                      <td className="p-3 font-medium text-slate-700">
                        {isShap30 ? `SHAP 30 (${first.thickness} cm)` : `LH-${first.thickness} (${first.thickness} cm)`}
                        <div className="text-xs text-slate-400 font-normal">{first.weight} kg/m² · mortero {first.mortar} l/m</div>
                      </td>
                      {series.map(s => {
                        const entry = catalog.find(c => c.type === type && c.series === s);
                        const isSelected = currentType === type && currentSeries === s;

                        return (
                          <td key={s} className={`p-3 text-center ${isSelected ? 'bg-blue-50' : ''}`}>
                            {entry ? (
                              <div className={`font-mono ${isSelected ? 'font-bold text-blue-700' : 'text-slate-600'}`}>
                                {entry.madm}
                                {entry.madmTopping && (
                                  <div className="text-[10px] text-slate-400 font-sans">
                                    con capa: {entry.madmTopping.map(t => t.madm).join(' / ')}
                                  </div>
                                )}
                                {entry.pieceLength && (
                                  <div className="text-[10px] text-slate-400 font-sans">
                                    {entry.pieceLength.min.toFixed(2)}–{entry.pieceLength.max.toFixed(2)} m
                                  </div>
                                )}
                              </div>
                            ) : (
                              <span className="text-slate-300">-</span>
                            )}
                          </td>
                        );
                      })}
                    </tr>
                  );
              })}
            </tbody>
          </table>
          {isShap30 && (
            <p className="mt-3 text-xs text-slate-500">
              Serie C con capa: 2098 kgm/m para luz libre de 4,60 m o menor y 1757 kgm/m hasta 5,30 m.
            </p>
          )}
        </div>

        {/* Footer */}
        <div className="p-4 bg-slate-50 border-t border-slate-200 text-right">
            <button
                onClick={onClose}
                className="px-4 py-2 bg-slate-800 text-white rounded hover:bg-slate-700 font-medium text-sm transition-colors"
            >
                Cerrar
            </button>
        </div>
      </div>
    </div>
  );
};

export default CatalogViewer;
