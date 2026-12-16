import React, { useState } from 'react';
import { CheckCircle, XCircle, FileText, AlertTriangle, Construction, Layers, ArrowDownToLine } from 'lucide-react';
import { SteelDeckInputs, SteelDeckResult } from '../utils/steelDeck';
import { LOAD_SPANS, LOAD_NO_CONNECTORS, LOAD_WITH_CONNECTORS, DECK } from '../steelDeck/alcor75';
import SteelDeckReport from './SteelDeckReport';
import { CantileverCard } from './CantileverViews';
import { TakeoffCard } from './TakeoffViews';
import { DeckSchemesCard } from './Schemes';
import { Vista3DCard } from './Vista3D';
import { escenaDeck } from '../utils/escena3d';
import { CatalogFiguresCard, alcorFigureSet } from './CatalogFigures';
import { SectionNav, Anchor } from './SectionNav';
import { deckTakeoff, DEFAULT_TAKEOFF_SETTINGS, TakeoffSettings, priceKeys } from '../utils/takeoff';
import { fmt } from '../utils/format';
import type { ProjectInfo } from '../utils/projectFile';

interface Props {
  inputs: SteelDeckInputs;
  results: SteelDeckResult;
  project?: ProjectInfo;
  takeoffSettings?: TakeoffSettings;
  onTakeoffSettings?: (s: TakeoffSettings) => void;
}

const StatCard = ({ label, value, sub, ok }: { label: string, value: string, sub?: string, ok?: boolean }) => {
  // Clases completas para que Tailwind las encuentre al compilar
  const [box, text] = ok === undefined ? ['bg-blue-50 border-blue-100', 'text-blue-600']
    : ok ? ['bg-emerald-50 border-emerald-100', 'text-emerald-600'] : ['bg-red-50 border-red-100', 'text-red-600'];
  return (
    <div className={`p-4 rounded-xl border ${box}`}>
      <p className={`text-xs font-semibold uppercase tracking-wide ${text}`}>{label}</p>
      <p className="text-2xl font-bold text-slate-800 mt-1">{value}</p>
      {sub && <p className="text-xs text-slate-500 mt-1">{sub}</p>}
    </div>
  );
};

const SteelDeckResults: React.FC<Props> = ({ inputs, results: r, project, takeoffSettings = DEFAULT_TAKEOFF_SETTINGS, onTakeoffSettings = () => {} }) => {
  const [showReport, setShowReport] = useState(false);

  if (!r.valid) {
    return (
      <div className="bg-red-50 border border-red-200 text-red-700 rounded-xl p-4 text-sm">{r.error}</div>
    );
  }

  const tableRow = (inputs.connectors ? LOAD_WITH_CONNECTORS : LOAD_NO_CONNECTORS)[inputs.gauge][inputs.topping];
  const ratio = r.table.outOfRange ? Infinity : r.superimposed / r.table.value;

  return (
    <div className="space-y-6">
      <SteelDeckReport isOpen={showReport} onClose={() => setShowReport(false)} inputs={inputs} results={r} project={project} takeoffSettings={takeoffSettings} />

      <div className="flex justify-end">
        <button
          onClick={() => setShowReport(true)}
          className="flex items-center gap-2 px-4 py-2 bg-slate-800 text-white rounded-lg text-sm font-medium hover:bg-slate-700 transition-colors shadow-sm"
        >
          <FileText size={16} />
          Ver Memoria de Cálculo
        </button>
      </div>

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <StatCard label="Carga superpuesta" value={`${r.superimposed.toFixed(0)} kg/m²`} sub={r.loadFactor !== 1 ? 'Incluye +30 % por cargas puntuales' : 'Muerta adicional + uso'} />
        <StatCard label="Admisible (tabla)" value={r.table.outOfRange ? '—' : `${r.table.value.toFixed(0)} kg/m²`} sub={r.table.name} ok={r.checks[0].passed} />
        <StatCard label="Ratio de uso" value={Number.isFinite(ratio) ? `${(ratio * 100).toFixed(1)}%` : 'Fuera de tabla'} sub={r.checks[0].passed ? 'OK' : 'Falla'} ok={r.checks[0].passed} />
        <StatCard label="Peso propio sistema" value={`${r.systemWeight.toFixed(0)} kg/m²`} sub={`Losa de ${r.totalThickness} mm`} />
      </div>

      <SectionNav sections={[
        { id: 'deck-verificaciones', label: 'Verificaciones' },
        { id: 'deck-montaje', label: 'Montaje y reacciones' },
        { id: 'deck-computo', label: 'Cómputo y costo' },
        { id: 'deck-tabla', label: 'Tabla del fabricante' },
        { id: 'deck-esquemas', label: 'Esquemas' },
        { id: 'deck-3d', label: 'Vista 3D' },
        { id: 'deck-detalles', label: 'Detalles Alcor 75' },
      ]} />

      <div id="deck-verificaciones" className="scroll-mt-32 bg-white rounded-xl shadow-sm border border-slate-200 overflow-hidden">
        <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex justify-between items-center">
          <h3 className="font-semibold text-slate-800">Verificaciones de Diseño</h3>
          <span className="text-xs bg-slate-200 text-slate-600 px-2 py-1 rounded">Alcor 75 cal. {inputs.gauge} — {r.totalThickness} mm</span>
        </div>
        {r.checks.map((c, i) => (
          <div key={i} className="flex items-center justify-between p-3 border-b border-slate-100 last:border-0 hover:bg-slate-50 transition-colors">
            <div className="flex flex-col gap-1">
              <div className="flex items-center gap-3">
                {c.passed ? <CheckCircle className="text-emerald-500" size={20} /> : <XCircle className="text-red-500" size={20} />}
                <span className="text-sm font-medium text-slate-700">{c.label}</span>
              </div>
              {c.info && <span className="text-xs font-semibold ml-8 px-2 py-0.5 rounded w-fit text-red-600 bg-red-50">{c.info}</span>}
            </div>
            <div className="text-right whitespace-nowrap">
              <span className={`text-sm font-bold ${c.passed ? 'text-slate-700' : 'text-red-600'}`}>{c.value.toFixed(c.unit === 'cm' || c.unit === '% g' ? 3 : 0)}</span>
              <span className="text-xs text-slate-400 ml-1">/ {c.limit.toFixed(c.unit === 'cm' || c.unit === '% g' ? 3 : 0)} {c.unit}</span>
            </div>
          </div>
        ))}
        <p className="px-4 py-2 text-[11px] text-slate-500 bg-slate-50 border-t border-slate-100">
          La tabla del fabricante gobierna (incluye la adherencia placa-hormigón, que sale de ensayos). Las «complementarias» son la justificación teórica de la memoria.
        </p>
      </div>

      {r.warnings.length > 0 && (
        <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 space-y-1">
          {r.warnings.map((w, i) => (
            <p key={i} className="text-xs text-amber-800 flex gap-2"><AlertTriangle size={14} className="flex-none mt-0.5" />{w}</p>
          ))}
        </div>
      )}

      <div id="deck-montaje" className="scroll-mt-32 bg-white p-5 rounded-xl shadow-sm border border-slate-200">
        <div className="flex items-center gap-2 mb-4 border-b pb-2">
          <Layers size={18} className="text-slate-600" />
          <h3 className="font-semibold text-slate-800">Detalles Constructivos</h3>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <div className="bg-slate-50 p-3 rounded border border-slate-100">
            <div className="flex items-center gap-2 mb-2 text-slate-600 font-medium text-sm"><Construction size={16} /><span>Apuntalamiento</span></div>
            <p className={`text-lg font-bold ${r.unshored.required ? 'text-amber-600' : 'text-emerald-600'}`}>
              {r.unshored.required ? `${r.unshored.shoreLines} LÍNEA(S) DE PUNTALES` : 'SIN PUNTALES'}
            </p>
            <p className="text-xs text-slate-500 mt-1">
              Tabla N° 1: hasta {r.unshored.maxLength.toFixed(2)} m sin apuntalar.
              {r.unshored.required && ` Luz entre puntales ${r.unshored.subSpan.toFixed(2)} m (máx. ${r.unshored.subSpanMax.toFixed(2)} m).`}
            </p>
          </div>
          <div className="bg-slate-50 p-3 rounded border border-slate-100">
            <div className="flex items-center gap-2 mb-2 text-slate-600 font-medium text-sm"><Layers size={16} /><span>Malla de Retracción</span></div>
            <p className="text-lg font-bold text-slate-800">{DECK.mesh.name}</p>
            <p className="text-xs text-slate-500 mt-1">{DECK.mesh.area} cm²/m a {DECK.mesh.cover} cm de la cara superior. No es armadura resistente.</p>
          </div>
          <div className="bg-slate-50 p-3 rounded border border-slate-100">
            <div className="flex items-center gap-2 mb-2 text-slate-600 font-medium text-sm"><ArrowDownToLine size={16} /><span>Reacción sobre vigas</span></div>
            <p className="text-lg font-bold text-slate-800">{r.reactions.interior.toFixed(0)} kg/m</p>
            <p className="text-xs text-slate-500 mt-1">Viga interior, servicio, tramos simples. Viga de borde: {r.reactions.edge.toFixed(0)} kg/m.</p>
          </div>
        </div>
      </div>

      <Anchor id="deck-computo">
        <TakeoffCard takeoff={deckTakeoff(inputs, r)} settings={takeoffSettings} onChange={onTakeoffSettings} laborKey={priceKeys.laborDeck} />
      </Anchor>

      {r.cantilever && <CantileverCard inputs={r.cantilever.inputs} design={r.cantilever.design} />}

      {r.vibration && (
        <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-200">
          <h3 className="font-semibold text-slate-800 mb-4 border-b pb-2">Vibraciones por caminata (AISC DG11)</h3>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
            <div className="bg-slate-50 p-3 rounded border border-slate-100">
              <p className="text-xs text-slate-500">Frecuencia {r.vibration.beam ? 'combinada' : 'del paño'}</p>
              <p className="text-lg font-bold text-slate-800">{fmt(r.vibration.fn, 2)} Hz</p>
            </div>
            <div className="bg-slate-50 p-3 rounded border border-slate-100">
              <p className="text-xs text-slate-500">Peso efectivo W</p>
              <p className="text-lg font-bold text-slate-800">{fmt(r.vibration.W / 1000, 1)} t</p>
            </div>
            <div className="bg-slate-50 p-3 rounded border border-slate-100">
              <p className="text-xs text-slate-500">Aceleración aₚ/g</p>
              <p className={`text-lg font-bold ${r.vibration.ratio <= r.vibration.limit ? 'text-emerald-600' : 'text-red-600'}`}>{fmt(r.vibration.ratio * 100, 3)} %</p>
            </div>
            <div className="bg-slate-50 p-3 rounded border border-slate-100">
              <p className="text-xs text-slate-500">Límite del uso</p>
              <p className="text-lg font-bold text-slate-800">{fmt(r.vibration.limit * 100, 1)} %</p>
            </div>
          </div>
        </div>
      )}

      <div id="deck-tabla" className="scroll-mt-32 bg-white rounded-xl shadow-sm border border-slate-200 overflow-x-auto">
        <div className="px-4 py-3 bg-slate-50 border-b border-slate-200">
          <h3 className="font-semibold text-slate-800 text-sm">{r.table.name} — cal. {inputs.gauge}, losa de {r.totalThickness} mm (kg/m²)</h3>
        </div>
        <table className="w-full text-xs border-collapse">
          <thead>
            <tr>
              <th className="p-2 text-left text-slate-500">L (m)</th>
              {LOAD_SPANS.map(L => (
                <th key={L} className={`p-2 text-center font-mono ${L === r.table.spanLo || L === r.table.spanHi ? 'bg-blue-50 text-blue-700' : 'text-slate-500'}`}>{L.toFixed(2)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr>
              <td className="p-2 text-slate-500">q<sub>adm</sub></td>
              {tableRow.map((q, i) => (
                <td key={i} className={`p-2 text-center font-mono ${LOAD_SPANS[i] === r.table.spanLo || LOAD_SPANS[i] === r.table.spanHi ? 'bg-blue-50 font-bold text-blue-700' : 'text-slate-600'}`}>{q}</td>
              ))}
            </tr>
          </tbody>
        </table>
      </div>

      <Anchor id="deck-esquemas">
        <DeckSchemesCard inputs={inputs} r={r} />
      </Anchor>

      <Anchor id="deck-3d">
        <Vista3DCard escena={escenaDeck(inputs, r)} />
      </Anchor>

      <Anchor id="deck-detalles">
        <CatalogFiguresCard set={alcorFigureSet({ connectors: inputs.connectors, shored: r.unshored.required, cantilever: !!r.cantilever })} />
      </Anchor>
    </div>
  );
};

export default SteelDeckResults;
