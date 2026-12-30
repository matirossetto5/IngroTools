import React from 'react';
import { Activity, Layers, Scissors, TrendingDown } from 'lucide-react';
import type { CalculationResult, InputState } from '../types';
import { designation } from '../constants';
import { escenaShap } from '../utils/escena3d';
import { fmt } from '../utils/format';
import type { MemoriaNeutra } from '../utils/memoria';
import { TakeoffSettings, priceKeys, shapTakeoff } from '../utils/takeoff';
import { CantileverCard } from './CantileverViews';
import { CatalogFiguresCard, shapFigureSet } from './CatalogFigures';
import Diagrama from './Diagrama';
import { BotonMemoria } from './MemoriaDialog';
import { ShapSchemesCard } from './Schemes';
import { Anchor, SectionNav } from './SectionNav';
import { TakeoffCard } from './TakeoffViews';
import { Vista3DCard } from './Vista3D';
import { Avisos, Dato, Detalle, Tarjeta, Verificaciones } from './resultados';

interface Props {
  results: CalculationResult;
  inputs: InputState;
  memoria: () => MemoriaNeutra | undefined;
  takeoffSettings: TakeoffSettings;
  onTakeoffSettings: (s: TakeoffSettings) => void;
}

const SECCIONES = [
  { id: 'shap-esquemas', label: 'Esquemas' },
  { id: 'shap-3d', label: 'Vista 3D' },
  { id: 'shap-verificaciones', label: 'Verificaciones' },
  { id: 'shap-computo', label: 'Cómputo y costo' },
  { id: 'shap-graficos', label: 'Diagramas y flechas' },
  { id: 'shap-detalles', label: 'Detalles de la ficha' },
];

const ResultsDashboard: React.FC<Props> = ({ results: r, inputs, memoria, takeoffSettings, onTakeoffSettings }) => {
  const { forces, capacity, service, deflections: df, topping } = r;
  const pasa = (prefijo: string) => r.checks.find((c) => c.label.startsWith(prefijo))?.passed;
  const flechaActiva = Math.abs(df.active);
  const flechas: [string, number][] = [
    ['Contraflecha del pretensado', -df.camber],
    ['Cargas permanentes, inmediata', df.instantDead],
    ['Sobrecarga, inmediata', df.instantLive],
    ['Diferida', df.longTerm],
  ];
  const mayor = Math.max(...flechas.map(([, v]) => Math.abs(v)), 1e-9);

  return (
    <div className="space-y-6">
      <BotonMemoria armar={memoria} />

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <Dato titulo="Flexión, Mu / φMn" valor={`${fmt((100 * forces.momentUltimate) / capacity.phiMn)} %`} ok={pasa('Flexión')}
          nota={`${fmt(forces.momentUltimate)} / ${fmt(capacity.phiMn)} kgm`} />
        <Dato titulo="Servicio, M / Madm" valor={`${fmt((100 * service.value) / service.limit)} %`} ok={pasa('Servicio')}
          nota={`${fmt(service.value)} / ${fmt(service.limit)} kgm`} />
        <Dato titulo="Corte, Vu / φVn" valor={`${fmt((100 * r.shear.worst.Vu) / r.shear.worst.phiVn)} %`} ok={pasa('Corte vertical')}
          nota={`${fmt(r.shear.worst.Vu)} / ${fmt(r.shear.worst.phiVn)} kg a ${fmt(r.shear.worst.x, 2)} m`} />
        <Dato titulo="Flecha activa" valor={`${fmt(flechaActiva, 2)} cm`} ok={pasa('Flecha activa')} nota={`Límite L/480 = ${fmt(df.limitActive, 2)} cm`} />
      </div>

      <SectionNav sections={SECCIONES} />

      <Anchor id="shap-esquemas"><ShapSchemesCard inputs={inputs} slab={r.slab} mesh={topping?.mesh} /></Anchor>
      <Anchor id="shap-3d"><Vista3DCard escena={escenaShap(inputs, r.slab)} /></Anchor>

      <Verificaciones id="shap-verificaciones" pieza={designation(inputs.selection.line, r.slab)} checks={r.checks} />
      <Avisos avisos={r.warnings} />

      {r.cantilever && (
        <CantileverCard inputs={r.cantilever.inputs} design={r.cantilever.design} note="La ficha SHAP exige capa de compresión armada en los voladizos: activar la capa." />
      )}

      {topping && (
        <Tarjeta icono={Layers} titulo="Capa de compresión">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Detalle titulo="Apuntalamiento al hormigonar" color={topping.shored || topping.shoringRequired ? 'text-amber-600' : 'text-emerald-600'}
              valor={topping.shored ? 'Una línea de puntales al centro' : topping.shoringRequired ? 'Requiere puntales' : 'Sin puntales'}
              nota={topping.shored ? `Carga de la línea: ${fmt(topping.shoreLoad)} kg por metro.`
                : topping.shoringRequired ? 'La loseta sola no resiste el hormigón fresco y los operarios: activar «Apuntalada al hormigonar».'
                  : 'La loseta sola resiste el hormigonado.'} />
            <Detalle titulo="Malla de retracción" valor={topping.mesh} nota={`Cuantía mínima: ${fmt(topping.meshArea, 2)} cm²/m.`} />
          </div>
        </Tarjeta>
      )}

      <Anchor id="shap-computo">
        <TakeoffCard takeoff={shapTakeoff(inputs, r)} settings={takeoffSettings} onChange={onTakeoffSettings} laborKey={priceKeys.laborShap} />
      </Anchor>

      <div id="shap-graficos" className="scroll-mt-14 grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Tarjeta icono={Activity} titulo="Momento último">
          <Diagrama datos={r.chartData} unidad="kgm" invertido series={[{ clave: 'moment', nombre: 'Mu', color: '#4f46e5' }]}
            capacidad={{ valor: capacity.phiMn, nombre: 'φMn' }} />
        </Tarjeta>
        <Tarjeta icono={Scissors} titulo="Corte, del apoyo al centro">
          <Diagrama datos={r.shearData} unidad="kg" series={[
            { clave: 'phiVn', nombre: 'Resistencia φVn', color: '#059669' },
            { clave: 'Vu', nombre: 'Solicitación Vu', color: '#dc2626' },
          ]} />
        </Tarjeta>
        <Tarjeta icono={TrendingDown} titulo="Flechas (positivas hacia abajo)">
          <table className="w-full text-sm">
            <tbody>
              {flechas.map(([nombre, v]) => (
                <tr key={nombre} className="border-b border-slate-100">
                  <td className="py-1.5 pr-3">{nombre}</td>
                  <td className="w-2/5" aria-hidden>
                    <div className="grid grid-cols-2">
                      <div className="flex justify-end border-r border-slate-400 py-1">{v < 0 && <div className="h-3 bg-emerald-500 rounded-l" style={{ width: `${(100 * -v) / mayor}%` }} />}</div>
                      <div className="py-1">{v > 0 && <div className="h-3 bg-indigo-500 rounded-r" style={{ width: `${(100 * v) / mayor}%` }} />}</div>
                    </div>
                  </td>
                  <td className="py-1.5 pl-3 text-right font-mono whitespace-nowrap">{fmt(v, 2)} cm</td>
                </tr>
              ))}
              {([['Activa', flechaActiva, df.limitActive, 'L/480'], ['Por sobrecarga', df.instantLive, df.limitLive, 'L/360']] as const).map(([nombre, v, lim, regla]) => (
                <tr key={nombre} className="font-semibold">
                  <td className="py-1.5 pr-3">{nombre}</td>
                  <td className="text-xs font-normal text-slate-500 text-right">límite {regla} = {fmt(lim, 2)} cm</td>
                  <td className={`py-1.5 pl-3 text-right font-mono whitespace-nowrap ${v <= lim ? 'text-emerald-700' : 'text-red-600'}`}>{fmt(v, 2)} cm</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Tarjeta>
        <Tarjeta icono={Scissors} titulo="Corte último en toda la luz">
          <Diagrama datos={r.chartData} unidad="kg" series={[{ clave: 'shear', nombre: 'Vu', color: '#db2777' }]} />
        </Tarjeta>
      </div>

      <Anchor id="shap-detalles"><CatalogFiguresCard set={shapFigureSet(inputs.geometry.hasTopping, !!r.cantilever)} /></Anchor>
    </div>
  );
};

export default ResultsDashboard;
