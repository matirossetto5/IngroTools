import React from 'react';
import { Box, Layers, Hammer, BrickWall, ToggleRight, ToggleLeft, Activity } from 'lucide-react';
import CantileverFields from './CantileverFields';
import { SteelDeckInputs, DEFAULT_VIBRATION, OCCUPANCY_LIMITS, Occupancy, VibrationInputs } from '../utils/steelDeck';
import { DECK_SECTIONS, GAUGES, TOPPINGS, LOAD_WITH_CONNECTORS, SpanCount } from '../steelDeck/alcor75';

interface Props {
  data: SteelDeckInputs;
  onChange: (newData: SteelDeckInputs) => void;
}

const SectionHeader = ({ icon: Icon, title }: { icon: any, title: string }) => (
  <div className="flex items-center gap-2 mb-4 text-slate-700 font-semibold border-b pb-2">
    <Icon size={18} />
    <h3>{title}</h3>
  </div>
);

const Toggle = ({ on, onClick }: { on: boolean, onClick: () => void }) => (
  <button onClick={onClick} className={`transition-colors ${on ? 'text-blue-600' : 'text-slate-300'}`}>
    {on ? <ToggleRight size={28} /> : <ToggleLeft size={28} />}
  </button>
);

const SteelDeckForm: React.FC<Props> = ({ data, onChange }) => {
  const set = <K extends keyof SteelDeckInputs>(key: K, value: SteelDeckInputs[K]) => onChange({ ...data, [key]: value });

  // La Tabla N° 3 (con conectores) no tabula 50 mm sobre la cresta
  const toppingAvailable = (t: number) => !data.connectors || LOAD_WITH_CONNECTORS[data.gauge][t] !== undefined;
  const toggleConnectors = () => {
    const connectors = !data.connectors;
    const topping = connectors && LOAD_WITH_CONNECTORS[data.gauge][data.topping] === undefined ? 55 : data.topping;
    onChange({ ...data, connectors, topping });
  };

  const inputClass = "w-full p-2 text-sm border border-slate-300 rounded focus:ring-2 focus:ring-blue-500 outline-none";
  const vib = data.vibration;
  const setVib = <K extends keyof VibrationInputs>(key: K, value: VibrationInputs[K]) =>
    onChange({ ...data, vibration: { ...(vib ?? DEFAULT_VIBRATION), [key]: value } });

  return (
    <div className="space-y-6">
      {/* 1. PLACA */}
      <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-100">
        <SectionHeader icon={Layers} title="Placa Alcor 75" />

        <label className="block text-xs font-medium text-slate-500 mb-1">Calibre (espesor de chapa)</label>
        <div className="grid grid-cols-3 gap-2 mb-4">
          {GAUGES.map(g => (
            <button
              key={g}
              onClick={() => set('gauge', g)}
              className={`py-2 text-xs rounded border transition-colors ${
                data.gauge === g ? 'bg-blue-600 text-white border-blue-600 font-bold' : 'bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100'
              }`}
            >
              Cal. {g}<br />{DECK_SECTIONS[g].t.toFixed(2)} mm
            </button>
          ))}
        </div>

        <label className="block text-xs font-medium text-slate-500 mb-1">Hormigón sobre la cresta (espesor total)</label>
        <select
          value={data.topping}
          onChange={(e) => set('topping', Number(e.target.value))}
          className={`${inputClass} mb-4`}
        >
          {TOPPINGS.map(t => (
            <option key={t} value={t} disabled={!toppingAvailable(t)}>
              {t} mm (losa de {75 + t} mm){!toppingAvailable(t) ? ' — no tabulado con conectores' : ''}
            </option>
          ))}
        </select>

        <div className="flex items-center justify-between p-2 bg-slate-50 rounded border border-slate-200">
          <span className="text-xs text-slate-600 font-medium">Conectores de corte Ø 3/4" (1 por valle)</span>
          <Toggle on={data.connectors} onClick={toggleConnectors} />
        </div>

        <div className="mt-4">
          <label className="flex items-center gap-2 text-xs font-medium text-slate-500 mb-1">
            <BrickWall size={14} />
            <span>Hormigón (mínimo H21)</span>
          </label>
          <div className="grid grid-cols-3 gap-2">
            {[21, 25, 30].map(grade => (
              <button
                key={grade}
                onClick={() => set('concreteGrade', grade)}
                className={`py-1.5 text-xs rounded border transition-colors ${
                  data.concreteGrade === grade ? 'bg-slate-700 text-white border-slate-700 font-bold' : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
                }`}
              >
                H{grade}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* 2. GEOMETRÍA */}
      <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-100">
        <SectionHeader icon={Box} title="Apoyos" />
        <label className="block text-xs font-medium text-slate-500 mb-1">Separación entre apoyos, entre ejes (m)</label>
        <input
          type="number"
          value={data.span}
          min={0.5} max={6} step={0.05}
          onChange={(e) => set('span', parseFloat(e.target.value))}
          className={inputClass}
        />
        <p className="text-[10px] text-slate-400 mt-1 italic">* Tablas Alcor de 1,80 a 5,00 m; pisada mínima de 5 cm por placa.</p>

        <label className="block text-xs font-medium text-slate-500 mb-1 mt-4">Tramos continuos de cada placa al hormigonar</label>
        <div className="grid grid-cols-3 gap-2">
          {([1, 2, 3] as SpanCount[]).map(n => (
            <button
              key={n}
              onClick={() => set('spans', n)}
              className={`py-1.5 text-xs rounded border transition-colors ${
                data.spans === n ? 'bg-slate-700 text-white border-slate-700 font-bold' : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'
              }`}
            >
              {n === 1 ? 'Simple' : n === 2 ? 'Doble' : 'Triple o más'}
            </button>
          ))}
        </div>
      </div>

      {/* 3. CARGAS */}
      <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-100">
        <SectionHeader icon={Hammer} title="Cargas Adicionales" />
        <p className="text-[11px] text-slate-500 mb-3">El peso propio de placa, hormigón y malla ya está en las tablas: cargar solo contrapisos, solados, cielorrasos y el uso.</p>
        <div className="mb-3">
          <label className="block text-xs font-medium text-slate-500 mb-1">Muerta Adic. (Pisos/Cielorraso) (kg/m²)</label>
          <input type="number" value={data.deadLoad} min={0} max={2000} step={10}
            onChange={(e) => set('deadLoad', parseFloat(e.target.value))} className={inputClass} />
        </div>
        <div className="mb-3">
          <label className="block text-xs font-medium text-slate-500 mb-1">Sobrecarga de Uso (Viva) (kg/m²)</label>
          <input type="number" value={data.liveLoad} min={0} max={2000} step={10}
            onChange={(e) => set('liveLoad', parseFloat(e.target.value))} className={inputClass} />
        </div>
        <div className="flex items-center justify-between p-2 bg-slate-50 rounded border border-slate-200">
          <span className="text-xs text-slate-600 font-medium">Cargas puntuales (+30 %)</span>
          <Toggle on={data.pointLoads} onClick={() => set('pointLoads', !data.pointLoads)} />
        </div>
      </div>

      <CantileverFields
        value={data.cantilever}
        onChange={(cantilever) => onChange({ ...data, cantilever })}
        hint="La placa es solo encofrado perdido: armadura superior según cálculo y apuntalar al hormigonar (manual Alcor)."
      />

      {/* 4. VIBRACIONES */}
      <div className="bg-white p-5 rounded-xl shadow-sm border border-slate-100">
        <div className="flex items-center justify-between gap-2 text-slate-700 font-semibold border-b pb-2 mb-3">
          <div className="flex items-center gap-2"><Activity size={18} /><h3>Vibraciones (DG11)</h3></div>
          <Toggle on={!!vib} onClick={() => onChange({ ...data, vibration: vib ? undefined : DEFAULT_VIBRATION })} />
        </div>
        {vib ? (
          <div className="space-y-3">
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Uso</label>
              <select value={vib.occupancy} onChange={(e) => setVib('occupancy', e.target.value as Occupancy)} className={inputClass}>
                {(Object.keys(OCCUPANCY_LIMITS) as Occupancy[]).map(o => (
                  <option key={o} value={o}>{OCCUPANCY_LIMITS[o].label} (≤ {(OCCUPANCY_LIMITS[o].limit * 100).toString().replace('.', ',')} % g)</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Amortiguamiento β</label>
              <select value={vib.damping} onChange={(e) => setVib('damping', Number(e.target.value))} className={inputClass}>
                <option value={0.02}>0,02 — sin tabiques ni cielorraso, poco mobiliario</option>
                <option value={0.03}>0,03 — mobiliario y cielorraso</option>
                <option value={0.05}>0,05 — tabiques a toda altura</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Sobrecarga presente (kg/m²)</label>
              <input type="number" value={vib.liveLoad} min={0} max={500} step={5}
                onChange={(e) => setVib('liveLoad', parseFloat(e.target.value))} className={inputClass} />
              <p className="text-[10px] text-slate-400 italic mt-1">DG11: ≈ 50 en oficinas, ≈ 30 en viviendas (no la de diseño).</p>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-xs font-medium text-slate-500 mb-1">Luz de vigas (m)</label>
                <input type="number" value={vib.beamSpan} min={1} max={20} step={0.1}
                  onChange={(e) => setVib('beamSpan', parseFloat(e.target.value))} className={inputClass} />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-500 mb-1">Ancho del piso (m)</label>
                <input type="number" value={vib.floorWidth} min={1} max={100} step={0.5}
                  onChange={(e) => setVib('floorWidth', parseFloat(e.target.value))} className={inputClass} />
              </div>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-500 mb-1">Inercia de la viga, compuesta (cm⁴)</label>
              <input type="number" value={vib.beamInertia} min={0} step={500}
                onChange={(e) => setVib('beamInertia', parseFloat(e.target.value))} className={inputClass} />
              <p className="text-[10px] text-slate-400 italic mt-1">0 = solo el paño de losa. Ancho del piso: perpendicular a las vigas.</p>
            </div>
          </div>
        ) : (
          <p className="text-xs text-slate-400">No se verifica.</p>
        )}
      </div>
    </div>
  );
};

export default SteelDeckForm;
