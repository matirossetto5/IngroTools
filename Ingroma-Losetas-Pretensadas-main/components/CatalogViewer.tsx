import React from 'react';
import { CATALOGS } from '../constants';
import { X, BookOpen } from 'lucide-react';

interface Props {
  brand: string;
  isOpen: boolean;
  onClose: () => void;
  currentType: string;
  currentSeries: number;
}

const CatalogViewer: React.FC<Props> = ({ brand, isOpen, onClose, currentType, currentSeries }) => {
  if (!isOpen) return null;

  const catalog = CATALOGS[brand];
  
  // Extract unique types and series
  const types = Array.from(new Set(catalog.map(c => c.type)));
  const series = [1, 2, 3, 4]; // Known series from PDF

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm animate-in fade-in duration-200">
      <div className="bg-white rounded-xl shadow-2xl max-w-2xl w-full overflow-hidden border border-slate-200">
        
        {/* Header */}
        <div className="flex items-center justify-between p-4 border-b border-slate-200 bg-slate-50">
          <div className="flex items-center gap-2 text-slate-800">
            <BookOpen size={20} className="text-blue-600" />
            <h2 className="font-bold">Catálogo {brand} - Momentos Admisibles</h2>
          </div>
          <button onClick={onClose} className="p-1 hover:bg-slate-200 rounded-full transition-colors">
            <X size={20} className="text-slate-500" />
          </button>
        </div>

        {/* Content */}
        <div className="p-6 overflow-x-auto">
          <div className="mb-4 text-sm text-slate-500 bg-blue-50 border border-blue-100 p-3 rounded">
            {'Valores de Momento Admisible ($M_{adm}$) en $kgm/m$.'}
            <br/>
            {'Seleccione la serie cuyo $M_{adm}$ supere el $M_{máx}$ requerido.'}
          </div>

          <table className="w-full text-sm border-collapse">
            <thead>
              <tr>
                <th className="p-3 border-b-2 border-slate-200 text-left text-slate-600 font-bold bg-slate-50">Espesor</th>
                {series.map(s => (
                  <th key={s} className="p-3 border-b-2 border-slate-200 text-center text-slate-600 font-bold bg-slate-50">
                    Serie {s}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {types.map(type => {
                  const thickness = catalog.find(c => c.type === type)?.thickness;
                  return (
                    <tr key={type} className="hover:bg-slate-50 transition-colors border-b border-slate-100 last:border-0">
                      <td className="p-3 font-medium text-slate-700">
                        {type === 'SHAP30' ? `SHAP 30 (${thickness}cm; series 1, 2, 3 = A, B, C)` : brand === 'SHAP' ? `SHAP 60 / 120 (${thickness}cm)` : `Loseta ${thickness}cm`}
                        <div className="text-xs text-slate-400 font-normal">{type}</div>
                      </td>
                      {series.map(s => {
                        const entry = catalog.find(c => c.type === type && c.series === s);
                        const isSelected = currentType === type && currentSeries === s;
                        
                        return (
                          <td key={s} className={`p-3 text-center ${isSelected ? 'bg-blue-50' : ''}`}>
                            {entry ? (
                              <div className={`font-mono ${isSelected ? 'font-bold text-blue-700' : 'text-slate-600'}`}>
                                {entry.madm}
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