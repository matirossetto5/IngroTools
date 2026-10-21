import React, { useMemo, useState } from 'react';
import { InputState } from '../types';
import { SHAP_LINES, catalogForLine } from '../constants';
import { Box, Layers, Hammer, Database, BrickWall, ToggleRight, ToggleLeft, GripHorizontal, BookOpen } from 'lucide-react';
import CatalogViewer from './CatalogViewer';
import CantileverFields from './CantileverFields';

interface Props {
  data: InputState;
  onChange: (newData: InputState) => void;
}

const InputForm: React.FC<Props> = ({ data, onChange }) => {
  const [showCatalog, setShowCatalog] = useState(false);
  const currentCatalog = useMemo(() => catalogForLine(data.selection.line), [data.selection.line]);

  const availableTypes = useMemo(() => {
    return Array.from(new Set(currentCatalog.map(c => c.type)));
  }, [currentCatalog]);

  const availableSeries = useMemo(() => {
    return currentCatalog
      .filter(c => c.type === data.selection.type)
      .map(c => c.series)
      .sort((a, b) => a - b);
  }, [currentCatalog, data.selection.type]);

  const currentSlab = currentCatalog.find(
    s => s.type === data.selection.type && s.series === data.selection.series
  );

  // Al cambiar de línea se conserva el espesor y la serie si la nueva línea los fabrica
  const handleLineChange = (newLine: string) => {
      const newCatalog = catalogForLine(newLine);
      if (newCatalog.length === 0) return;

      const same = newCatalog.find(c => c.type === data.selection.type && c.series === data.selection.series)
        ?? newCatalog.find(c => c.type === data.selection.type)
        ?? newCatalog[0];
      onChange({
          ...data,
          selection: {
              line: newLine,
              type: same.type,
              series: same.series
          }
      });
  };

  const updateSelection = (key: keyof InputState['selection'], value: any) => {
      if (key === 'type') {
         const newSeriesList = currentCatalog
            .filter(c => c.type === value)
            .map(c => c.series)
            .sort((a, b) => a - b);
         
         onChange({
             ...data,
             selection: { ...data.selection, type: value, series: newSeriesList[0] }
         });
      } else {
         onChange({
             ...data,
             selection: { ...data.selection, [key]: value }
         });
      }
  };

  const updateGeometry = (key: keyof InputState['geometry'], value: any) => {
      onChange({
          ...data,
          geometry: { ...data.geometry, [key]: value }
      });
  };

  const updateMaterials = (key: keyof InputState['materials'], value: number) => {
    onChange({
        ...data,
        materials: { ...data.materials, [key]: value }
    });
  };

  const updateLoads = (key: keyof InputState['loads'], value: number) => {
      onChange({
          ...data,
          loads: { ...data.loads, [key]: value }
      });
  };

  const SectionHeader = ({ icon: Icon, title }: { icon: any, title: string }) => (
    <div className="flex items-center gap-2 mb-4 text-slate-700 font-semibold border-b pb-2">
      <Icon size={18} />
      <h3>{title}</h3>
    </div>
  );

  return (
    <div className="space-y-6">
      
      <CatalogViewer 
        isOpen={showCatalog} 
        onClose={() => setShowCatalog(false)} 
        line={data.selection.line}
        currentType={data.selection.type}
        currentSeries={data.selection.series}
      />

      {/* 1. SELECCION DE LOSETA */}
      <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-100">
        <SectionHeader icon={Layers} title="Selección de Loseta" />
        
        <div className="mb-4 bg-slate-50 p-2 rounded border border-slate-200 flex items-center gap-2">
            <Database size={14} className="text-slate-500" />
            <span className="text-xs font-semibold text-slate-600">Línea SHAP:</span>
            <select 
                value={data.selection.line}
                onChange={(e) => handleLineChange(e.target.value)}
                className="text-xs bg-transparent font-bold text-blue-700 focus:outline-none cursor-pointer flex-1"
            >
                {SHAP_LINES.map(line => (
                    <option key={line} value={line}>{line} (ancho {line === 'SHAP 120' ? '1,20' : '0,60'} m)</option>
                ))}
            </select>
        </div>

        <div className="mb-4">
            <label className="block text-xs font-medium text-slate-500 mb-1">Modelo de Loseta</label>
            <select 
                value={data.selection.type}
                onChange={(e) => updateSelection('type', e.target.value)}
                className="w-full p-2 text-sm border border-slate-300 rounded focus:ring-2 focus:ring-blue-500 outline-none"
            >
                {availableTypes.map(t => {
                    const e = currentCatalog.find(c => c.type === t)!;
                    return <option key={t} value={t}>{t === 'SHAP30' ? `SHAP 30 — ${e.thickness} cm` : `LH-${e.thickness} — ${e.thickness} cm`}</option>;
                })}
            </select>
        </div>

        <div className="mb-4">
            <div className="flex justify-between items-center mb-1">
                <label className="block text-xs font-medium text-slate-500">Serie (Refuerzo)</label>
                <button 
                    onClick={() => setShowCatalog(true)}
                    className="text-xs text-blue-600 hover:text-blue-800 font-medium flex items-center gap-1 transition-colors"
                >
                    <BookOpen size={12} /> Consultar Tabla
                </button>
            </div>
            <div className="flex gap-2 flex-wrap">
                {availableSeries.map(s => (
                    <button
                        key={s}
                        onClick={() => updateSelection('series', s)}
                        className={`min-w-[40px] py-2 text-sm rounded border transition-colors ${
                            data.selection.series === s 
                            ? 'bg-blue-600 text-white border-blue-600 font-bold' 
                            : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'
                        }`}
                    >
                        {currentCatalog.find(c => c.type === data.selection.type && c.series === s)?.seriesLabel ?? s}
                    </button>
                ))}
            </div>
        </div>

        {currentSlab && (
            <div className="bg-slate-50 p-3 rounded-lg border border-slate-200 text-xs space-y-1">
                <div className="flex justify-between">
                    <span className="text-slate-500">Altura:</span>
                    <span className="font-medium text-slate-700">{currentSlab.thickness} cm</span>
                </div>
                <div className="flex justify-between">
                    <span className="text-slate-500">Peso Propio:</span>
                    <span className="font-medium text-slate-700">{currentSlab.weight} kg/m²</span>
                </div>
                <div className="flex justify-between">
                    <span className="text-slate-500">Momento Adm:</span>
                    <span className="font-medium text-slate-700">{currentSlab.madm} kgm/m</span>
                </div>
                {currentSlab.madmTopping && (
                    <div className="flex justify-between">
                        <span className="text-slate-500">Momento Adm. con capa:</span>
                        <span className="font-medium text-slate-700">
                            {currentSlab.madmTopping.map(t => t.maxSpan === undefined ? `${t.madm}` : `${t.madm} (L ≤ ${t.maxSpan.toFixed(2)} m)`).join(' / ')} kgm/m
                        </span>
                    </div>
                )}
                {currentSlab.pieceLength && (
                    <div className="flex justify-between">
                        <span className="text-slate-500">Longitudes estándar:</span>
                        <span className="font-medium text-slate-700">{currentSlab.pieceLength.min.toFixed(2)} a {currentSlab.pieceLength.max.toFixed(2)} m</span>
                    </div>
                )}
                {currentSlab.mortar && (
                    <div className="flex justify-between">
                        <span className="text-slate-500">Mortero en juntas:</span>
                        <span className="font-medium text-slate-700">{currentSlab.mortar} l/m de junta</span>
                    </div>
                )}
            </div>
        )}
      </div>

      {/* 2. GEOMETRIA Y CAPA */}
      <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-100">
        <SectionHeader icon={Box} title="Geometría y Capa" />
        
        <div className="mb-6">
            <label className="block text-xs font-medium text-slate-500 mb-1">Luz Libre entre Apoyos (m)</label>
            <input
                type="number"
                value={data.geometry.span}
                min={1} max={12} step={0.1}
                onChange={(e) => updateGeometry('span', parseFloat(e.target.value))}
                className="w-full p-2 text-sm border border-slate-300 rounded focus:ring-2 focus:ring-blue-500 outline-none"
            />
            <p className="text-[10px] text-slate-400 mt-1 italic">
                * Se calcula usando L + 0.10m según catálogo SHAP. Apoyo mínimo 7 cm por extremo.
            </p>
        </div>

        {/* Toggle Topping */}
        <div className="flex items-center justify-between mb-4 pb-4 border-b border-slate-100">
            <span className="text-sm font-medium text-slate-700">Considerar Capa de Compresión</span>
            <button 
                onClick={() => updateGeometry('hasTopping', !data.geometry.hasTopping)}
                className={`transition-colors ${data.geometry.hasTopping ? 'text-blue-600' : 'text-slate-300'}`}
            >
                {data.geometry.hasTopping ? <ToggleRight size={32} /> : <ToggleLeft size={32} />}
            </button>
        </div>

        {data.geometry.hasTopping && (
            <div className="space-y-4 animate-in slide-in-from-top-2 fade-in duration-200">
                 <div className="mb-4">
                     <label className="flex items-center justify-between text-xs font-medium text-slate-500 mb-1">
                        <span>Espesor Capa (m)</span>
                        <div className="flex items-center gap-2">
                             <input 
                                type="number" 
                                min={0} max={0.2} step={0.01}
                                value={data.geometry.toppingThickness}
                                onChange={(e) => updateGeometry('toppingThickness', parseFloat(e.target.value))}
                                className="w-20 p-1 text-right text-sm border border-slate-300 rounded focus:ring-2 focus:ring-blue-500 outline-none font-bold text-blue-600"
                             />
                        </div>
                     </label>
                     <input
                        type="range"
                        min={0} max={0.15} step={0.01}
                        value={data.geometry.toppingThickness}
                        onChange={(e) => updateGeometry('toppingThickness', parseFloat(e.target.value))}
                        className="w-full h-2 bg-slate-200 rounded-lg appearance-none cursor-pointer accent-blue-600 mt-2"
                     />
                     <p className="text-[10px] text-slate-400 mt-1 italic">* Ficha SHAP: 0,04 a 0,06 m de H20 o superior.</p>
                </div>

                <div className="flex items-center justify-between p-2 bg-slate-50 rounded border border-slate-200">
                    <div className="flex items-center gap-2">
                        <GripHorizontal size={16} className="text-slate-500" />
                        <span className="text-xs text-slate-600 font-medium">Superficie Rugosa ({`>=6mm`})</span>
                    </div>
                    <button 
                        onClick={() => updateGeometry('isRoughSurface', !data.geometry.isRoughSurface)}
                        className={`transition-colors ${data.geometry.isRoughSurface ? 'text-emerald-600' : 'text-slate-300'}`}
                    >
                        {data.geometry.isRoughSurface ? <ToggleRight size={28} /> : <ToggleLeft size={28} />}
                    </button>
                </div>

                <div className="mb-2">
                    <label className="flex items-center gap-2 text-xs font-medium text-slate-500 mb-1">
                       <BrickWall size={14} />
                       <span>Hormigón Capa</span>
                    </label>
                    <div className="grid grid-cols-4 gap-2">
                        {[20, 25, 30, 35].map(grade => (
                             <button
                                key={grade}
                                onClick={() => updateMaterials('concreteGrade', grade)}
                                className={`py-1.5 text-xs rounded border transition-colors ${
                                    data.materials?.concreteGrade === grade 
                                    ? 'bg-slate-700 text-white border-slate-700 font-bold' 
                                    : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                                }`}
                            >
                                H{grade}
                            </button>
                        ))}
                    </div>
                </div>
            </div>
        )}
      </div>

       {/* 3. CARGAS */}
       <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-100">
        <SectionHeader icon={Hammer} title="Cargas Adicionales" />
        
        <div className="mb-3">
             <label className="block text-xs font-medium text-slate-500 mb-1">Muerta Adic. (Pisos/Cielorraso) (kg/m²)</label>
             <input
                type="number"
                value={data.loads.deadLoad}
                min={0} max={2000} step={10}
                onChange={(e) => updateLoads('deadLoad', parseFloat(e.target.value))}
                className="w-full p-2 text-sm border border-slate-300 rounded focus:ring-2 focus:ring-blue-500 outline-none"
             />
        </div>
        
        <div>
             <label className="block text-xs font-medium text-slate-500 mb-1">Sobrecarga de Uso (Viva) (kg/m²)</label>
             <input
                type="number"
                value={data.loads.liveLoad}
                min={0} max={2000} step={10}
                onChange={(e) => updateLoads('liveLoad', parseFloat(e.target.value))}
                className="w-full p-2 text-sm border border-slate-300 rounded focus:ring-2 focus:ring-blue-500 outline-none"
             />
        </div>
      </div>

      <CantileverFields
        value={data.cantilever}
        onChange={(cantilever) => onChange({ ...data, cantilever })}
        hint="Ficha SHAP: siempre con capa de 4 a 6 cm armada; usa las cargas de la losa."
      />

    </div>
  );
};

export default InputForm;