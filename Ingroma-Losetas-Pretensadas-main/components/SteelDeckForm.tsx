import React from 'react';
import { Dos, Grupo, Seleccion } from '@comun/ui';
import { CampoNumero, Interruptor, Opciones } from './campos';
import CantileverFields from './CantileverFields';
import { SteelDeckInputs, DAMPING, DEFAULT_VIBRATION, OCCUPANCY_LIMITS, Occupancy, VibrationInputs } from '../utils/steelDeck';
import { DECK_GRADES, DECK_SECTIONS, GAUGES, Gauge, TOPPINGS, LOAD_WITH_CONNECTORS, SpanCount } from '../steelDeck/alcor75';
import { fmt, fmtMax } from '../utils/format';
import { RANGO } from '../utils/limites';

interface Props {
  data: SteelDeckInputs;
  onChange: (newData: SteelDeckInputs) => void;
}

export const TRAMOS: [SpanCount, string][] = [[1, 'Simple'], [2, 'Doble'], [3, 'Triple o más']];

const SteelDeckForm: React.FC<Props> = ({ data, onChange }) => {
  const set = (d: Partial<SteelDeckInputs>) => onChange({ ...data, ...d });
  const vib = data.vibration;
  const setVib = (v: Partial<VibrationInputs>) => set({ vibration: { ...(vib ?? DEFAULT_VIBRATION), ...v } });

  // La Tabla N° 3 (con conectores) empieza en 55 mm sobre la cresta
  const tabulated = (t: number) => LOAD_WITH_CONNECTORS[data.gauge][t] !== undefined;
  const toppings = data.connectors ? TOPPINGS.filter(tabulated) : TOPPINGS;

  return (
    <div className="space-y-4">
      <Grupo titulo="Placa Alcor 75">
        <Opciones<Gauge> etiqueta="Calibre (espesor de chapa)" valor={data.gauge} onChange={(gauge) => set({ gauge })}
          opciones={GAUGES.map((g) => [g, <>Cal. {g}<br />{fmt(DECK_SECTIONS[g].t, 2)} mm</>])} />
        <Seleccion etiqueta="Hormigón sobre la cresta" valor={String(data.topping)} onChange={(t) => set({ topping: Number(t) })}
          opciones={toppings.map((t) => [String(t), `${t} mm (losa de ${75 + t} mm)`])} />
        <Interruptor etiqueta={'Conectores de corte Ø 3/4"'} nota="Uno por valle, solo desde 55 mm sobre la cresta" valor={data.connectors}
          onChange={(connectors) => set({ connectors, topping: connectors && !tabulated(data.topping) ? 55 : data.topping })} />
        <Opciones etiqueta="Hormigón (mínimo H21)" valor={data.concreteGrade} onChange={(concreteGrade) => set({ concreteGrade })} opciones={DECK_GRADES.map((g) => [g, `H${g}`])} />
      </Grupo>

      <Grupo titulo="Apoyos">
        <CampoNumero etiqueta="Separación entre ejes de apoyos" unidad="m" valor={data.span} rango={RANGO.separacion} onChange={(span) => set({ span })}
          nota="Tablas Alcor de 1,80 a 5,00 m; pisada mínima de 5 cm por placa." />
        <Opciones etiqueta="Tramos de cada placa al hormigonar" valor={data.spans} onChange={(spans) => set({ spans })} opciones={TRAMOS} />
      </Grupo>

      <Grupo titulo="Cargas">
        <p className="text-[11px] text-slate-500">El peso propio de placa, hormigón y malla ya está en las tablas: cargá solo contrapisos, solados, cielorrasos y el uso.</p>
        <CampoNumero etiqueta="Muerta adicional" unidad="kg/m²" valor={data.deadLoad} rango={RANGO.carga} onChange={(deadLoad) => set({ deadLoad })} />
        <CampoNumero etiqueta="Sobrecarga de uso" unidad="kg/m²" valor={data.liveLoad} rango={RANGO.carga} onChange={(liveLoad) => set({ liveLoad })} />
        <Interruptor etiqueta="Hay cargas puntuales" nota="El manual amplifica la carga un 30 %" valor={data.pointLoads} onChange={(pointLoads) => set({ pointLoads })} />
      </Grupo>

      <CantileverFields value={data.cantilever} onChange={(cantilever) => set({ cantilever })}
        hint="La placa es solo encofrado perdido: armadura superior según cálculo y apuntalar al hormigonar (manual Alcor)." />

      <Grupo titulo="Vibraciones">
        <Interruptor etiqueta="Verificar por caminata" nota="AISC Design Guide 11" valor={!!vib} onChange={(on) => set({ vibration: on ? DEFAULT_VIBRATION : undefined })} />
        {vib && (
          <>
            <Seleccion etiqueta="Uso" valor={vib.occupancy} onChange={(o) => setVib({ occupancy: o as Occupancy })}
              opciones={Object.entries(OCCUPANCY_LIMITS).map(([k, o]) => [k, `${o.label} (≤ ${fmtMax(o.limit * 100)} % g)`])} />
            <Seleccion etiqueta="Amortiguamiento β" valor={String(vib.damping)} onChange={(v) => setVib({ damping: Number(v) })}
              opciones={DAMPING.map(([v, texto]) => [String(v), `${fmt(v, 2)} — ${texto}`])} />
            <CampoNumero etiqueta="Sobrecarga presente" unidad="kg/m²" valor={vib.liveLoad} rango={RANGO.sobrecargaPresente} onChange={(liveLoad) => setVib({ liveLoad })}
              nota="La que hay de verdad, no la de diseño: unos 50 en oficinas y 30 en viviendas (DG11)." />
            <Dos>
              <CampoNumero etiqueta="Luz de vigas" unidad="m" valor={vib.beamSpan} rango={RANGO.luzViga} onChange={(beamSpan) => setVib({ beamSpan })} />
              <CampoNumero etiqueta="Ancho del piso" unidad="m" ayuda="Perpendicular a las vigas." valor={vib.floorWidth} rango={RANGO.anchoPiso} onChange={(floorWidth) => setVib({ floorWidth })} />
            </Dos>
            <CampoNumero etiqueta="Inercia de la viga compuesta" unidad="cm⁴" valor={vib.beamInertia} rango={RANGO.inercia} onChange={(beamInertia) => setVib({ beamInertia })}
              nota="Con 0 se verifica solo el paño de losa." />
          </>
        )}
      </Grupo>
    </div>
  );
};

export default SteelDeckForm;
