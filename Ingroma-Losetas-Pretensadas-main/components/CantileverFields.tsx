import React from 'react';
import { ToggleRight, ToggleLeft, CornerDownRight } from 'lucide-react';
import { CantileverInputs } from '../utils/cantilever';

interface Props {
  value?: CantileverInputs;
  onChange: (v: CantileverInputs | undefined) => void;
  hint: string;
}

// Voladizo opcional en un extremo: largo desde la cara del apoyo y carga de borde (parapeto, baranda)
const CantileverFields: React.FC<Props> = ({ value, onChange, hint }) => {
  const inputClass = "w-full p-2 text-sm border border-slate-300 rounded focus:ring-2 focus:ring-blue-500 outline-none";
  return (
    <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-100">
      <div className="flex items-center justify-between gap-2 text-slate-700 font-semibold border-b pb-2 mb-3">
        <div className="flex items-center gap-2"><CornerDownRight size={18} /><h3>Voladizo</h3></div>
        <button
          onClick={() => onChange(value ? undefined : { length: 1.0, edgeLoad: 100 })}
          className={`transition-colors ${value ? 'text-blue-600' : 'text-slate-300'}`}
        >
          {value ? <ToggleRight size={28} /> : <ToggleLeft size={28} />}
        </button>
      </div>
      {value ? (
        <div className="space-y-3">
          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">Largo desde la cara del apoyo (m)</label>
            <input type="number" value={value.length} min={0.1} max={3} step={0.05}
              onChange={(e) => onChange({ ...value, length: parseFloat(e.target.value) })} className={inputClass} />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-500 mb-1">Carga en el borde: parapeto/baranda (kg/m)</label>
            <input type="number" value={value.edgeLoad} min={0} max={2000} step={10}
              onChange={(e) => onChange({ ...value, edgeLoad: parseFloat(e.target.value) })} className={inputClass} />
          </div>
          <p className="text-[10px] text-slate-400 italic">{hint}</p>
        </div>
      ) : (
        <p className="text-xs text-slate-400">Sin voladizo.</p>
      )}
    </div>
  );
};

export default CantileverFields;
