import React, { useState } from 'react';
import { BookOpen } from 'lucide-react';
import { Grupo, Seleccion } from '@comun/ui';
import type { InputState } from '../types';
import { SHAP_GRADES, SHAP_LINES, catalogForLine } from '../constants';
import { slabWidth } from '../utils/alveolos';
import { fmt } from '../utils/format';
import { RANGO } from '../utils/limites';
import { CampoNumero, Interruptor, Opciones } from './campos';
import CantileverFields from './CantileverFields';
import CatalogViewer from './CatalogViewer';

interface Props {
  data: InputState;
  onChange: (newData: InputState) => void;
}

const InputForm: React.FC<Props> = ({ data, onChange }) => {
  const [showCatalog, setShowCatalog] = useState(false);
  const { selection, geometry, loads, materials } = data;
  const catalog = catalogForLine(selection.line);
  const slab = catalog.find((s) => s.type === selection.type && s.series === selection.series);
  const types = [...new Map(catalog.map((s) => [s.type, s.thickness]))];

  // Al cambiar de línea o de espesor se conserva lo demás si se fabrica
  const select = (line: string, type: string, series: number) => {
    const list = catalogForLine(line);
    const s = list.find((c) => c.type === type && c.series === series) ?? list.find((c) => c.type === type) ?? list[0];
    if (s) onChange({ ...data, selection: { line, type: s.type, series: s.series } });
  };
  const setGeometry = (g: Partial<InputState['geometry']>) => onChange({ ...data, geometry: { ...geometry, ...g } });
  const setLoads = (l: Partial<InputState['loads']>) => onChange({ ...data, loads: { ...loads, ...l } });

  return (
    <div className="space-y-4">
      {showCatalog && <CatalogViewer onClose={() => setShowCatalog(false)} selection={selection} />}

      <Grupo titulo="Loseta">
        <Seleccion etiqueta="Línea" valor={selection.line} onChange={(line) => select(line, selection.type, selection.series)}
          opciones={SHAP_LINES.map((l) => [l, `${l} (ancho ${fmt(slabWidth(l), 2)} m)`])} />
        <Seleccion etiqueta="Espesor" valor={selection.type} onChange={(type) => select(selection.line, type, selection.series)}
          opciones={types.map(([type, h]) => [type, type === 'SHAP30' ? `SHAP 30 — ${fmt(h, 1)} cm` : `LH-${h} — ${h} cm`])} />
        <Opciones etiqueta="Serie (armadura)" columnas="grid-cols-4" valor={selection.series} onChange={(series) => select(selection.line, selection.type, series)}
          opciones={catalog.filter((s) => s.type === selection.type).map((s) => [s.series, s.seriesLabel ?? s.series])} />
        <button type="button" onClick={() => setShowCatalog(true)} className="text-xs text-blue-700 hover:text-blue-900 font-medium flex items-center gap-1">
          <BookOpen size={12} /> Ver la tabla de momentos admisibles
        </button>
        {slab && (
          <dl className="bg-slate-50 p-3 rounded-lg border border-slate-200 text-xs space-y-1">
            {([
              ['Peso propio', `${slab.weight} kg/m²`],
              ['Momento admisible', `${fmt(slab.madm)} kgm/m`],
              ...(slab.madmTopping ? [['Con capa', `${slab.madmTopping.map((t) => (t.maxSpan === undefined ? fmt(t.madm) : `${fmt(t.madm)} (luz ≤ ${fmt(t.maxSpan, 2)} m)`)).join(' / ')} kgm/m`]] : []),
              ...(slab.pieceLength ? [['Longitudes estándar', `${fmt(slab.pieceLength.min, 2)} a ${fmt(slab.pieceLength.max, 2)} m`]] : []),
              ...(slab.mortar ? [['Mortero en juntas', `${fmt(slab.mortar, 1)} l/m`]] : []),
            ] as [string, string][]).map(([k, v]) => (
              <div key={k} className="flex justify-between gap-2"><dt className="text-slate-500">{k}</dt><dd className="font-medium text-slate-700 text-right">{v}</dd></div>
            ))}
          </dl>
        )}
      </Grupo>

      <Grupo titulo="Geometría y capa">
        <CampoNumero etiqueta="Luz libre entre apoyos" unidad="m" valor={geometry.span} rango={RANGO.luz} onChange={(span) => setGeometry({ span })}
          nota="Se calcula con la luz libre + 0,10 m, como la ficha SHAP. Apoyo mínimo: 7 cm por extremo." />
        <Interruptor etiqueta="Capa de compresión" valor={geometry.hasTopping} onChange={(hasTopping) => setGeometry({ hasTopping })} />
        {geometry.hasTopping && (
          <>
            <CampoNumero etiqueta="Espesor de la capa" unidad="cm" valor={geometry.toppingThickness * 100} rango={RANGO.capa}
              onChange={(cm) => setGeometry({ toppingThickness: cm / 100 })} nota="Ficha SHAP: 4 a 6 cm de H20 o superior." />
            <Opciones etiqueta="Hormigón de la capa" columnas="grid-cols-4" valor={materials.concreteGrade}
              onChange={(concreteGrade) => onChange({ ...data, materials: { concreteGrade } })} opciones={SHAP_GRADES.map((g) => [g, `H${g}`])} />
            <Interruptor etiqueta="Superficie rugosa" nota="Rugosidad intencional de unos 6 mm" valor={geometry.isRoughSurface} onChange={(isRoughSurface) => setGeometry({ isRoughSurface })} />
            <Interruptor etiqueta="Apuntalada al hormigonar" nota="Una línea de puntales al centro" valor={geometry.shored} onChange={(shored) => setGeometry({ shored })} />
          </>
        )}
      </Grupo>

      <Grupo titulo="Cargas">
        <CampoNumero etiqueta="Muerta adicional" unidad="kg/m²" ayuda="Pisos, contrapiso, cielorraso. El peso de la loseta y de la capa ya está contado."
          valor={loads.deadLoad} rango={RANGO.carga} onChange={(deadLoad) => setLoads({ deadLoad })} />
        <CampoNumero etiqueta="Sobrecarga de uso" unidad="kg/m²" valor={loads.liveLoad} rango={RANGO.carga} onChange={(liveLoad) => setLoads({ liveLoad })} />
      </Grupo>

      <CantileverFields value={data.cantilever} onChange={(cantilever) => onChange({ ...data, cantilever })}
        hint="Ficha SHAP: siempre con capa de 4 a 6 cm armada; usa las cargas de la losa." />
    </div>
  );
};

export default InputForm;
