import React, { useState } from 'react';
import { CalculationResult, VerificationCheck, InputState } from '../types';
import { AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, BarChart, Bar, Legend, ReferenceLine, Cell } from 'recharts';
import { CheckCircle, XCircle, TrendingDown, Scissors, Construction, Layers, FileText, AlertTriangle } from 'lucide-react';
import { designation, ESTIMATED_CHECKS_NOTE, ESTIMATED_CHECKS_TITLE } from '../constants';
import type { ProjectInfo } from '../utils/projectFile';
import CalculationReport from './CalculationReport';
import { CantileverCard } from './CantileverViews';
import { TakeoffCard } from './TakeoffViews';
import { ShapSchemesCard } from './Schemes';
import { Vista3DCard } from './Vista3D';
import { escenaShap } from '../utils/escena3d';
import { CatalogFiguresCard, shapFigureSet } from './CatalogFigures';
import { SectionNav, Anchor } from './SectionNav';
import { shapTakeoff, DEFAULT_TAKEOFF_SETTINGS, TakeoffSettings, priceKeys } from '../utils/takeoff';

interface Props {
  results: CalculationResult;
  inputs?: InputState; 
  project?: ProjectInfo;
  takeoffSettings?: TakeoffSettings;
  onTakeoffSettings?: (s: TakeoffSettings) => void;
}

// Clases escritas enteras: Tailwind no genera las que se arman con texto («bg-${color}-50»)
const STAT_COLORS = {
  indigo: ['bg-indigo-50 border-indigo-100', 'text-indigo-600'],
  emerald: ['bg-emerald-50 border-emerald-100', 'text-emerald-600'],
  red: ['bg-red-50 border-red-100', 'text-red-600'],
} as const;

const StatCard: React.FC<{ label: string; value: React.ReactNode; sub?: React.ReactNode; color?: keyof typeof STAT_COLORS }> = ({ label, value, sub, color = 'indigo' }) => (
  <div className={`p-4 rounded-xl border ${STAT_COLORS[color][0]}`}>
    <p className={`text-xs font-semibold uppercase tracking-wide ${STAT_COLORS[color][1]}`}>{label}</p>
    <p className="text-2xl font-bold text-slate-800 mt-1">{value}</p>
    {sub && <p className="text-xs text-slate-500 mt-1">{sub}</p>}
  </div>
);

const VerificationRow: React.FC<{ check: VerificationCheck }> = ({ check }) => (
  <div className="flex items-center justify-between p-3 border-b border-slate-100 last:border-0 hover:bg-slate-50 transition-colors">
    <div className="flex flex-col gap-1">
        <div className="flex items-center gap-3">
          {check.passed ? (
            <CheckCircle className="text-emerald-500" size={20} />
          ) : (
            <XCircle className="text-red-500" size={20} />
          )}
          {/* We interpret HTML-like strings for the list view manually or replace them */}
          <span className="text-sm font-medium text-slate-700">
             {check.label.replace('Mu', 'Mᵤ').replace('Mn', 'Mₙ').replace('Vu', 'Vᵤ').replace('Vn', 'Vₙ').replace('phi', 'φ')}
          </span>
          {check.estimated && (
            <span title={ESTIMATED_CHECKS_NOTE} className="text-[10px] font-bold uppercase tracking-wide text-amber-700 bg-amber-100 px-1.5 py-0.5 rounded">
              estimada
            </span>
          )}
        </div>
        {check.info && (
            <span className={`text-xs font-semibold ml-8 px-2 py-0.5 rounded w-fit ${check.passed ? 'text-slate-500 bg-slate-100' : 'text-red-600 bg-red-50'}`}>
                {check.info}
            </span>
        )}
    </div>
    <div className="text-right">
      <span className={`text-sm font-bold ${check.passed ? 'text-slate-700' : 'text-red-600'}`}>
        {check.value.toFixed(1)}
      </span>
      <span className="text-xs text-slate-400 ml-1">
        / {check.limit.toFixed(1)} {check.unit}
      </span>
    </div>
  </div>
);

const ResultsDashboard: React.FC<Props> = ({ results, inputs, project, takeoffSettings = DEFAULT_TAKEOFF_SETTINGS, onTakeoffSettings = () => {} }) => {
  const [showReport, setShowReport] = useState(false);

  if (!results.slabProperties) return null;

  const { deflections, shearData, composite } = results;

  // Prepare data for Deflection Chart
  const deflectionChartData = [
      { name: 'Contraflecha', value: -deflections.camber, type: 'Pretensado' },
      { name: 'Inst. Peso Propio', value: deflections.instantDead, type: 'Gravedad' },
      { name: 'Inst. Sobrecarga', value: deflections.instantLive, type: 'Gravedad' },
      { name: 'Diferida (Creep)', value: deflections.longTerm, type: 'Tiempo' },
  ];

  return (
    <div className="space-y-6">
      
      {inputs && (
        <CalculationReport 
            isOpen={showReport} 
            onClose={() => setShowReport(false)} 
            results={results} 
            inputs={inputs} 
            project={project}
            takeoffSettings={takeoffSettings}
        />
      )}

      {/* Header Actions */}
      <div className="flex justify-end">
          <button 
            onClick={() => setShowReport(true)}
            className="flex items-center gap-2 px-4 py-2 bg-slate-800 text-white rounded-lg text-sm font-medium hover:bg-slate-700 transition-colors shadow-sm"
          >
              <FileText size={16} />
              Ver Memoria de Cálculo
          </button>
      </div>

      {/* Key Metrics */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard label="Momento Último (Mᵤ)" value={`${results.forces.momentUltimate.toFixed(0)} kgm`} sub="Solicitación Total" color="indigo" />
        
        <StatCard 
            label="Capacidad (φMₙ)" 
            value={`${results.capacity.phiMn.toFixed(0)} kgm`} 
            sub={inputs?.geometry.hasTopping ? 'Sección Compuesta' : 'Loseta Simple'} 
            color={results.capacity.phiMn >= results.forces.momentUltimate ? "emerald" : "red"} 
        />

        <StatCard label="Flecha Activa" value={`${deflections.activeDeflection.toFixed(2)} cm`} sub={`Límite: ${deflections.limits.l480.toFixed(2)} cm`} color={deflections.activeDeflection <= deflections.limits.l480 ? "emerald" : "red"} />
        
        <StatCard 
            label="Ratio Uso (Mᵤ/φMₙ)" 
            value={`${(results.forces.momentUltimate / results.capacity.phiMn * 100).toFixed(1)}%`} 
            sub={results.forces.momentUltimate <= results.capacity.phiMn ? "OK" : "Falla"} 
            color={results.forces.momentUltimate <= results.capacity.phiMn ? "emerald" : "red"} 
        />
      </div>

      <SectionNav sections={[
        { id: 'shap-verificaciones', label: 'Verificaciones' },
        { id: 'shap-computo', label: 'Cómputo y costo' },
        { id: 'shap-graficos', label: 'Corte y flechas' },
        { id: 'shap-diagramas', label: 'Diagramas' },
        { id: 'shap-esquemas', label: 'Esquemas' },
        { id: 'shap-3d', label: 'Vista 3D' },
        { id: 'shap-detalles', label: 'Detalles de la ficha' },
      ]} />

      {/* Verification List */}
      <div id="shap-verificaciones" className="scroll-mt-14 bg-white rounded-xl shadow-sm border border-slate-200 overflow-hidden">
        <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex justify-between items-center">
          <h3 className="font-semibold text-slate-800">Verificaciones de Diseño</h3>
          <span className="text-xs bg-slate-200 text-slate-600 px-2 py-1 rounded">{inputs ? designation(inputs.selection.line, results.slabProperties) : results.slabProperties.type}</span>
        </div>
        <div>
          {results.checks.map((check, idx) => (
            <VerificationRow key={idx} check={check} />
          ))}
        </div>
      </div>

      {results.checks.some((c) => c.estimated) && (
        <div className="bg-amber-50 border border-amber-200 rounded-xl p-4" role="note">
          <p className="text-xs font-semibold text-amber-900 flex gap-2"><AlertTriangle size={14} className="flex-none mt-0.5" />{ESTIMATED_CHECKS_TITLE}</p>
          <p className="text-xs text-amber-800 mt-1 ml-6">{ESTIMATED_CHECKS_NOTE}</p>
        </div>
      )}

      {results.warnings.length > 0 && (
        <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 space-y-1">
          {results.warnings.map((w, i) => (
            <p key={i} className="text-xs text-amber-800 flex gap-2"><AlertTriangle size={14} className="flex-none mt-0.5" />{w}</p>
          ))}
        </div>
      )}
      
      {results.cantilever && (
        <CantileverCard
          inputs={results.cantilever.inputs}
          design={results.cantilever.design}
          note="La ficha SHAP exige capa de compresión armada en voladizos: activar la capa."
        />
      )}

      <Anchor id="shap-computo">
        {inputs && <TakeoffCard takeoff={shapTakeoff(inputs, results)} settings={takeoffSettings} onChange={onTakeoffSettings} laborKey={priceKeys.laborShap} />}
      </Anchor>

      {/* Composite Specifics */}
      {composite.minMeshArea > 0 && (
          <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-200">
             <div className="flex items-center gap-2 mb-4 border-b pb-2">
                <Layers size={18} className="text-slate-600"/>
                <h3 className="font-semibold text-slate-800">Detalles Constructivos (Capa de Compresión)</h3>
             </div>
             <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                 <div className="bg-slate-50 p-3 rounded border border-slate-100">
                     <div className="flex items-center gap-2 mb-2 text-slate-600 font-medium text-sm">
                        <Construction size={16} />
                        <span>Apuntalamiento</span>
                     </div>
                     <p className={`text-lg font-bold ${composite.shoredRequired ? 'text-amber-600' : 'text-emerald-600'}`}>
                         {composite.shoredRequired ? 'REQUIERE PUNTALES' : 'AUTOPORTANTE'}
                     </p>
                     <p className="text-xs text-slate-500 mt-1">
                         {composite.shoredRequired 
                           ? 'La loseta sola no resiste el peso del hormigón fresco + operarios.' 
                           : 'La loseta resiste el hormigonado sin apoyos intermedios.'}
                     </p>
                 </div>

                 <div className="bg-slate-50 p-3 rounded border border-slate-100">
                     <div className="flex items-center gap-2 mb-2 text-slate-600 font-medium text-sm">
                        <Layers size={16} />
                        <span>Malla Anti-Fisuración</span>
                     </div>
                     <p className="text-lg font-bold text-slate-800">
                         {composite.suggestedMesh}
                     </p>
                     <p className="text-xs text-slate-500 mt-1">
                         Cuantía mínima ({composite.minMeshArea.toFixed(2)} cm²/m) para evitar fisuras por contracción.
                     </p>
                 </div>
             </div>
          </div>
      )}

      <div id="shap-graficos" className="scroll-mt-14 grid grid-cols-1 xl:grid-cols-2 gap-6">
          {/* Shear Verification Chart */}
          <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-200">
             <div className="flex items-center gap-2 mb-4 border-b pb-2">
                <Scissors size={18} className="text-slate-600"/>
                <h3 className="font-semibold text-slate-800">Verificación al Corte (kg)</h3>
             </div>
             <p className="text-xs text-slate-500 mb-4">
                 Compara la demanda (Vᵤ) con la resistencia reducida (φVₙ) en la mitad de la luz (0 a L/2).
             </p>
             <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={shearData}>
                        <defs>
                            <linearGradient id="colorVu" x1="0" y1="0" x2="0" y2="1">
                                <stop offset="5%" stopColor="#ef4444" stopOpacity={0.8}/>
                                <stop offset="95%" stopColor="#ef4444" stopOpacity={0}/>
                            </linearGradient>
                            <linearGradient id="colorPhiVn" x1="0" y1="0" x2="0" y2="1">
                                <stop offset="5%" stopColor="#10b981" stopOpacity={0.4}/>
                                <stop offset="95%" stopColor="#10b981" stopOpacity={0.1}/>
                            </linearGradient>
                        </defs>
                        <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                        <XAxis dataKey="x" type="number" unit="m" label={{ value: 'Distancia (m)', position: 'bottom', offset: -5, fontSize: 12 }} tick={{fontSize: 12}} />
                        <YAxis unit="kg" domain={['auto', 'auto']} tick={{fontSize: 12}} />
                        <Tooltip contentStyle={{borderRadius: '8px', border: 'none', boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1)'}} />
                        <Legend verticalAlign="top" height={36} iconType="circle" />
                        
                        {/* Resistencia Positiva */}
                        <Area type="monotone" dataKey="phiVn" stroke="#10b981" fill="url(#colorPhiVn)" name="Resistencia (φVₙ)" strokeWidth={2} />
                        
                        {/* Demanda Real */}
                        <Area type="monotone" dataKey="Vu" stroke="#ef4444" fill="url(#colorVu)" name="Solicitación (Vᵤ)" strokeWidth={2} />
                        
                        {/* Reference Zero - No longer needed if all positive, but keeps baseline clear */}
                        <ReferenceLine y={0} stroke="#94a3b8" />
                    </AreaChart>
                </ResponsiveContainer>
             </div>
          </div>

          {/* Deflection Analysis Detail */}
          <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-200">
             <div className="flex items-center gap-2 mb-4 border-b pb-2">
                <TrendingDown size={18} className="text-slate-600"/>
                <h3 className="font-semibold text-slate-800">Análisis de Deformaciones</h3>
             </div>
             
             <div className="flex gap-4">
                <div className="flex-1 space-y-2 text-sm">
                    <div className="flex justify-between bg-slate-50 p-2 rounded">
                        <span>Contraflecha:</span>
                        <span className="font-mono font-bold text-emerald-600">-{deflections.camber.toFixed(2)} cm</span>
                    </div>
                    <div className="flex justify-between bg-slate-50 p-2 rounded">
                        <span>Total Cargas:</span>
                        <span className="font-mono text-slate-700">+{deflections.instantDead.toFixed(2)} cm</span>
                    </div>
                    <div className="flex justify-between bg-slate-50 p-2 rounded border-l-4 border-amber-400">
                        <span>Flecha Activa:</span>
                        <span className={`font-mono font-bold ${Math.abs(deflections.activeDeflection) > deflections.limits.l480 ? 'text-red-600' : 'text-slate-800'}`}>
                            {deflections.activeDeflection.toFixed(2)} cm
                        </span>
                    </div>
                </div>

                <div className="h-40 w-1/2">
                    <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={deflectionChartData} layout="vertical">
                            <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                            <XAxis type="number" hide />
                            <YAxis dataKey="name" type="category" width={1} tick={false} />
                            <Tooltip cursor={{fill: 'transparent'}} contentStyle={{borderRadius: '8px', border: 'none'}} />
                            <ReferenceLine x={0} stroke="#000" />
                            <Bar dataKey="value" fill="#8884d8" radius={[0, 4, 4, 0]}>
                                {deflectionChartData.map((entry, index) => (
                                    <Cell key={`cell-${index}`} fill={entry.value < 0 ? '#10b981' : '#6366f1'} />
                                ))}
                            </Bar>
                        </BarChart>
                    </ResponsiveContainer>
                </div>
             </div>
          </div>
      </div>

      {/* Diagrams (Moment & Shear) */}
      <div id="shap-diagramas" className="scroll-mt-14 grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-white p-4 rounded-xl shadow-sm border border-slate-200 h-80">
          <h4 className="text-sm font-semibold text-slate-600 mb-4">Diagrama de Momentos (kgm)</h4>
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={results.chartData}>
              <defs>
                <linearGradient id="colorMoment" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#6366f1" stopOpacity={0.8}/>
                  <stop offset="95%" stopColor="#6366f1" stopOpacity={0}/>
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="x" tick={{fontSize: 12}} unit="m" />
              <YAxis reversed={true} tick={{fontSize: 12}} domain={[0, 'auto']} />
              <Tooltip contentStyle={{ borderRadius: '8px', border: 'none', boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1)' }} />
              <Area type="monotone" dataKey="moment" stroke="#6366f1" fill="url(#colorMoment)" strokeWidth={2} name="Momento Mᵤ" />
              {/* Capacity Line */}
              <ReferenceLine y={results.capacity.phiMn} stroke="red" strokeDasharray="3 3" label={{ value: 'Capacidad φMₙ', fill: 'red', fontSize: 10, position: 'insideBottomRight' }} />
            </AreaChart>
          </ResponsiveContainer>
        </div>

        <div className="bg-white p-4 rounded-xl shadow-sm border border-slate-200 h-80">
          <h4 className="text-sm font-semibold text-slate-600 mb-4">Diagrama de Corte Global (kg)</h4>
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={results.chartData}>
              <defs>
                <linearGradient id="colorShear" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#ec4899" stopOpacity={0.8}/>
                  <stop offset="95%" stopColor="#ec4899" stopOpacity={0}/>
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="x" tick={{fontSize: 12}} unit="m" />
              <YAxis tick={{fontSize: 12}} domain={['auto', 'auto']} />
              <Tooltip contentStyle={{ borderRadius: '8px', border: 'none', boxShadow: '0 4px 6px -1px rgb(0 0 0 / 0.1)' }} />
              <Area type="monotone" dataKey="shear" stroke="#ec4899" fill="url(#colorShear)" strokeWidth={2} name="Corte Vᵤ" />
              <ReferenceLine y={0} stroke="#94a3b8" />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      {inputs && (
        <Anchor id="shap-esquemas">
          <ShapSchemesCard inputs={inputs} slab={results.slabProperties} mesh={composite.suggestedMesh || undefined} shored={composite.shoredRequired} />
        </Anchor>
      )}

      {inputs && (
        <Anchor id="shap-3d">
          <Vista3DCard escena={escenaShap(inputs, results.slabProperties, composite.shoredRequired)} />
        </Anchor>
      )}

      {inputs && (
        <Anchor id="shap-detalles">
          <CatalogFiguresCard set={shapFigureSet(inputs.geometry.hasTopping, !!results.cantilever)} />
        </Anchor>
      )}
    </div>
  );
};

export default ResultsDashboard;