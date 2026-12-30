import React from 'react';
import { Activity, Layers } from 'lucide-react';
import { DECK, LOAD_NO_CONNECTORS, LOAD_SPANS, LOAD_WITH_CONNECTORS } from '../steelDeck/alcor75';
import { escenaDeck } from '../utils/escena3d';
import { fmt } from '../utils/format';
import type { MemoriaNeutra } from '../utils/memoria';
import type { SteelDeckInputs, SteelDeckResult } from '../utils/steelDeck';
import { TakeoffSettings, deckTakeoff, priceKeys } from '../utils/takeoff';
import { CantileverCard } from './CantileverViews';
import { CatalogFiguresCard, alcorFigureSet } from './CatalogFigures';
import { BotonMemoria } from './MemoriaDialog';
import { DeckSchemesCard } from './Schemes';
import { Anchor, SectionNav } from './SectionNav';
import { TakeoffCard } from './TakeoffViews';
import { Vista3DCard } from './Vista3D';
import { Avisos, Dato, Detalle, Tarjeta, Verificaciones } from './resultados';

interface Props {
  inputs: SteelDeckInputs;
  results: SteelDeckResult;
  memoria: () => MemoriaNeutra | undefined;
  takeoffSettings: TakeoffSettings;
  onTakeoffSettings: (s: TakeoffSettings) => void;
}

const SECCIONES = [
  { id: 'deck-esquemas', label: 'Esquemas' },
  { id: 'deck-3d', label: 'Vista 3D' },
  { id: 'deck-verificaciones', label: 'Verificaciones' },
  { id: 'deck-montaje', label: 'Montaje y reacciones' },
  { id: 'deck-computo', label: 'Cómputo y costo' },
  { id: 'deck-tabla', label: 'Tabla del fabricante' },
  { id: 'deck-detalles', label: 'Detalles Alcor 75' },
];

const SteelDeckResults: React.FC<Props> = ({ inputs, results: r, memoria, takeoffSettings, onTakeoffSettings }) => {
  if (!r.valid) return <div className="bg-red-50 border border-red-200 text-red-700 rounded-xl p-4 text-sm" role="alert">{r.error}</div>;

  const { table, unshored: un, vibration: vib } = r;
  const tableRow = (inputs.connectors ? LOAD_WITH_CONNECTORS : LOAD_NO_CONNECTORS)[inputs.gauge][inputs.topping];
  const enTabla = !table.outOfRange && r.superimposed <= table.value;
  const marcada = (L: number) => (!table.outOfRange && (L === table.spanLo || L === table.spanHi) ? 'bg-blue-50 font-bold text-blue-700' : 'text-slate-600');

  return (
    <div className="space-y-6">
      <BotonMemoria armar={memoria} />

      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <Dato titulo="Uso de la capacidad" valor={table.outOfRange ? 'Fuera de tabla' : `${fmt((100 * r.superimposed) / table.value)} %`} ok={enTabla} nota="Carga superpuesta / admisible" />
        <Dato titulo="Carga superpuesta" valor={`${fmt(r.superimposed)} kg/m²`} nota={r.loadFactor !== 1 ? 'Incluye +30 % por cargas puntuales' : 'Muerta adicional + uso'} />
        <Dato titulo="Admisible (tabla)" valor={table.outOfRange ? '—' : `${fmt(table.value)} kg/m²`} nota={table.name} />
        <Dato titulo="Peso propio" valor={`${fmt(r.systemWeight)} kg/m²`} nota={`Losa de ${r.totalThickness} mm`} />
      </div>

      <SectionNav sections={SECCIONES} />

      <Anchor id="deck-esquemas"><DeckSchemesCard inputs={inputs} r={r} /></Anchor>
      <Anchor id="deck-3d"><Vista3DCard escena={escenaDeck(inputs, r)} /></Anchor>

      <Verificaciones id="deck-verificaciones" pieza={`Alcor 75 cal. ${inputs.gauge} — ${r.totalThickness} mm`} checks={r.checks}
        nota="Gobierna la tabla del fabricante, que incluye la adherencia placa-hormigón de sus ensayos. Las complementarias son la justificación teórica de la memoria." />
      <Avisos avisos={r.warnings} />

      <Anchor id="deck-montaje">
        <Tarjeta icono={Layers} titulo="Montaje y reacciones">
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <Detalle titulo="Apuntalamiento" color={un.required ? 'text-amber-600' : 'text-emerald-600'}
              valor={un.required ? `${un.shoreLines} línea${un.shoreLines > 1 ? 's' : ''} de puntales por tramo` : 'Sin puntales'}
              nota={`Tabla N° 1: hasta ${fmt(un.maxLength, 2)} m sin apuntalar.${un.required ? ` Luz entre puntales ${fmt(un.subSpan, 2)} m (máx. ${fmt(un.subSpanMax, 2)} m).` : ''}`} />
            <Detalle titulo="Malla de retracción" valor={DECK.mesh.name}
              nota={`${fmt(DECK.mesh.area, 2)} cm²/m a ${fmt(DECK.mesh.cover, 1)} cm de la cara superior. No es armadura resistente.`} />
            <Detalle titulo="Reacción sobre las vigas" valor={`${fmt(r.reactions.interior)} kg/m`}
              nota={`Viga interior, en servicio y con tramos simples. Viga de borde: ${fmt(r.reactions.edge)} kg/m.`} />
          </div>
        </Tarjeta>
      </Anchor>

      <Anchor id="deck-computo">
        <TakeoffCard takeoff={deckTakeoff(inputs, r)} settings={takeoffSettings} onChange={onTakeoffSettings} laborKey={priceKeys.laborDeck} />
      </Anchor>

      {r.cantilever && <CantileverCard inputs={r.cantilever.inputs} design={r.cantilever.design} />}

      {vib && (
        <Tarjeta icono={Activity} titulo="Vibraciones por caminata (AISC DG11)">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <Detalle titulo={`Frecuencia ${vib.beam ? 'combinada' : 'del paño'}`} valor={`${fmt(vib.fn, 2)} Hz`} />
            <Detalle titulo="Peso efectivo W" valor={`${fmt(vib.W / 1000, 1)} t`} />
            <Detalle titulo="Aceleración aₚ/g" valor={`${fmt(vib.ratio * 100, 3)} %`} color={vib.ratio <= vib.limit ? 'text-emerald-600' : 'text-red-600'} />
            <Detalle titulo="Límite del uso" valor={`${fmt(vib.limit * 100, 1)} %`} />
          </div>
        </Tarjeta>
      )}

      <Anchor id="deck-tabla">
        <Tarjeta titulo={`${table.name} — cal. ${inputs.gauge}, losa de ${r.totalThickness} mm`}>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <tbody>
                <tr>
                  <th scope="row" className="p-2 text-left text-slate-500 whitespace-nowrap">L (m)</th>
                  {LOAD_SPANS.map((L) => <td key={L} className={`p-2 text-center font-mono ${marcada(L)}`}>{fmt(L, 2)}</td>)}
                </tr>
                <tr>
                  <th scope="row" className="p-2 text-left text-slate-500 whitespace-nowrap">qadm (kg/m²)</th>
                  {tableRow.map((q, i) => <td key={LOAD_SPANS[i]} className={`p-2 text-center font-mono ${marcada(LOAD_SPANS[i])}`}>{fmt(q)}</td>)}
                </tr>
              </tbody>
            </table>
          </div>
        </Tarjeta>
      </Anchor>

      <Anchor id="deck-detalles">
        <CatalogFiguresCard set={alcorFigureSet({ connectors: inputs.connectors, shored: un.required, cantilever: !!r.cantilever })} />
      </Anchor>
    </div>
  );
};

export default SteelDeckResults;
