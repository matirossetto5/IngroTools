import React from 'react';
import { CalculationResult, InputState } from '../types';
import { 
  X, 
  Printer, 
  Package, 
  MoveUp, 
  ArrowDownToLine, 
  SlidersHorizontal, 
  ChevronsUp, 
  Layers 
} from 'lucide-react';

interface Props {
  isOpen: boolean;
  onClose: () => void;
  results: CalculationResult;
  inputs: InputState;
}

const RecommendationCard = ({ icon: Icon, title, children }: { icon: any, title: string, children?: React.ReactNode }) => (
    <div className="page-break-avoid border border-slate-200 rounded-lg p-4 bg-slate-50/50 mb-4 break-inside-avoid">
        <div className="flex items-center gap-3 mb-3 border-b border-slate-200 pb-2">
            <div className="bg-slate-800 text-white p-1.5 rounded-md">
                <Icon size={16} />
            </div>
            <h4 className="font-bold text-slate-900 text-sm uppercase tracking-wide">{title}</h4>
        </div>
        <div className="text-xs text-slate-700 leading-relaxed pl-1">
            {children}
        </div>
    </div>
);

const CalculationReport: React.FC<Props> = ({ isOpen, onClose, results, inputs }) => {
  if (!isOpen || !results.details || !results.slabProperties) return null;

  const { details, slabProperties: slab } = results;
  const { geometry, selection } = inputs;

  const handlePrint = (e: React.MouseEvent) => {
    e.stopPropagation();
    window.print();
  };

  return (
    <div 
        className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm animate-in fade-in duration-200 print-overlay"
        onClick={onClose}
    >
      <style>{`
        @media print {
          /* 1. Global Page Settings */
          @page { margin: 15mm; size: A4 portrait; }
          
          html, body {
            height: auto !important;
            overflow: visible !important;
            background: white !important;
          }

          /* 2. Hide all body children that are NOT the print overlay */
          body > *:not(.print-overlay) {
            display: none !important;
          }
          
          /* 3. Target our overlay wrapper to be the print root */
          .print-overlay {
            visibility: visible !important;
            position: absolute !important;
            left: 0 !important;
            top: 0 !important;
            width: 100% !important;
            height: auto !important;
            margin: 0 !important;
            padding: 0 !important;
            background: white !important;
            display: block !important;
            overflow: visible !important;
            z-index: 9999 !important;
            inset: 0 !important;
          }

          /* 4. Target the inner content card */
          .print-content {
            visibility: visible !important;
            position: relative !important;
            width: 100% !important;
            max-width: none !important;
            box-shadow: none !important;
            border: none !important;
            margin: 0 !important;
            padding: 0 !important;
            overflow: visible !important;
            height: auto !important;
          }
          
          /* 5. Ensure all children are visible */
          .print-content * {
            visibility: visible !important;
          }

          /* 6. Hide UI elements explicitly */
          .print-hidden {
            display: none !important;
          }
          
          /* 7. Page Break logic */
          .page-break-avoid { break-inside: avoid; page-break-inside: avoid; }
          .page-break-always { break-before: always; page-break-before: always; }
          
          /* Prevent cutting text in half */
          p, h1, h2, h3, h4, li { break-inside: avoid; }
        }
      `}</style>
      
      {/* Scrollable Container for Screen */}
      <div 
        className="bg-white shadow-2xl w-full max-w-4xl max-h-[90vh] flex flex-col rounded-xl overflow-hidden print-content"
        onClick={(e) => e.stopPropagation()}
      >
        
        {/* Header (Always Visible on Screen, Hidden on Print) */}
        <div className="flex-none flex items-center justify-between p-4 border-b border-slate-200 bg-slate-50 print-hidden z-20">
          <h2 className="font-bold text-slate-800 flex items-center gap-2">
            Memoria de Cálculo
          </h2>
          <div className="flex gap-2">
            <button 
                onClick={handlePrint} 
                className="px-4 py-2 bg-slate-800 text-white hover:bg-slate-700 rounded-lg flex items-center gap-2 text-sm font-medium transition-colors shadow-sm cursor-pointer"
            >
                <Printer size={18} /> Imprimir / Guardar PDF
            </button>
            <button 
                onClick={onClose} 
                className="p-2 text-slate-500 hover:bg-slate-200 rounded-full transition-colors cursor-pointer"
                aria-label="Cerrar"
            >
                <X size={20} />
            </button>
          </div>
        </div>

        {/* Content */}
        <div className="flex-1 overflow-y-auto p-8 font-serif text-slate-900 space-y-6 print:overflow-visible print:h-auto print:p-0">
            
            {/* Title Block */}
            <div className="border-b-2 border-slate-800 pb-4 mb-6 page-break-avoid">
                <h1 className="text-2xl font-bold uppercase tracking-wide">Verificación de Loseta Pretensada</h1>
                <div className="flex justify-between mt-2 text-sm text-slate-600">
                    <span>Fecha: {new Date().toLocaleDateString()}</span>
                    <span>Software: INGROMA Losas Pretensadas</span>
                </div>
            </div>

            {/* 1. Datos Generales */}
            <section className="page-break-avoid">
                <h3 className="text-lg font-bold border-b border-slate-300 mb-3 text-slate-800 uppercase text-sm">1. Datos Generales</h3>
                <div className="grid grid-cols-2 gap-4 text-sm">
                    <div>
                        <p><span className="font-bold">Elemento:</span> Loseta Hueca {selection.brand}</p>
                        <p><span className="font-bold">Modelo:</span> {slab.type}</p>
                        <p><span className="font-bold">Serie Armadura:</span> {slab.seriesLabel ?? slab.series}</p>
                        <p><span className="font-bold">Altura Loseta (h):</span> {slab.thickness} cm</p>
                    </div>
                    <div>
                        <p><span className="font-bold">Luz de Cálculo (L):</span> {geometry.span} m (+0.10m apoyo = {(geometry.span + (selection.brand==='SHAP'?0.1:0)).toFixed(2)} m)</p>
                        <p><span className="font-bold">Capa Compresión:</span> {geometry.hasTopping ? `${geometry.toppingThickness*100} cm` : 'No considerada'}</p>
                        <p><span className="font-bold">Hormigón Capa:</span> {geometry.hasTopping ? `H${inputs.materials.concreteGrade}` : '-'}</p>
                    </div>
                </div>
            </section>

            {/* 2. Análisis de Cargas */}
            <section className="page-break-avoid">
                <h3 className="text-lg font-bold border-b border-slate-300 mb-3 text-slate-800 uppercase text-sm">2. Análisis de Cargas (Por metro de ancho)</h3>
                <table className="w-full text-sm border-collapse mb-4">
                    <thead>
                        <tr className="bg-slate-100 border-b border-slate-300">
                            <th className="text-left py-1 px-2">Cargas Permanentes (D)</th>
                            <th className="text-right py-1 px-2">Valor</th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr><td className="py-1 px-2">Peso Propio Loseta</td><td className="text-right py-1 px-2">{details.loads.w_slab.toFixed(1)} kg/m</td></tr>
                        {geometry.hasTopping && <tr><td className="py-1 px-2">Peso Capa Compresión</td><td className="text-right py-1 px-2">{details.loads.w_topping.toFixed(1)} kg/m</td></tr>}
                        <tr><td className="py-1 px-2">Cargas Muertas Adic. (Pisos/Cielorraso)</td><td className="text-right py-1 px-2">{details.loads.w_dead_add.toFixed(1)} kg/m</td></tr>
                        <tr className="border-t border-slate-300 font-bold"><td className="py-1 px-2">Total D</td><td className="text-right py-1 px-2">{(details.loads.w_slab + details.loads.w_topping + details.loads.w_dead_add).toFixed(1)} kg/m</td></tr>
                    </tbody>
                </table>
                <table className="w-full text-sm border-collapse">
                    <thead>
                        <tr className="bg-slate-100 border-b border-slate-300">
                            <th className="text-left py-1 px-2">Sobrecargas (L)</th>
                            <th className="text-right py-1 px-2">Valor</th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr><td className="py-1 px-2">Sobrecarga de Uso</td><td className="text-right py-1 px-2">{details.loads.w_live.toFixed(1)} kg/m</td></tr>
                        {/* Style updated to neutral gray/bold */}
                        <tr className="border-t border-slate-300 font-bold bg-slate-100 text-slate-900">
                            <td className="py-2 px-2">Carga Última (q<sub>u</sub> = 1.2D + 1.6L)</td>
                            <td className="text-right py-2 px-2">{details.loads.w_u.toFixed(1)} kg/m</td>
                        </tr>
                    </tbody>
                </table>
            </section>

            {/* 3. Propiedades de la Sección */}
            <section className="page-break-avoid">
                <h3 className="text-lg font-bold border-b border-slate-300 mb-3 text-slate-800 uppercase text-sm">3. Propiedades de la Sección {geometry.hasTopping ? 'Compuesta' : 'Simple'}</h3>
                <div className="grid grid-cols-2 gap-x-8 gap-y-2 text-sm">
                <div className="flex justify-between border-b border-dashed border-slate-200 pb-1">
                        <span>Area Efectiva (A<sub>g</sub>)</span>
                        <span className="font-mono">{details.section.Ag.toFixed(1)} cm²</span>
                </div>
                <div className="flex justify-between border-b border-dashed border-slate-200 pb-1">
                        <span>Inercia Base (I<sub>base</sub>)</span>
                        <span className="font-mono">{details.section.I_base.toFixed(0)} cm⁴</span>
                </div>
                {geometry.hasTopping && (
                    <div className="flex justify-between border-b border-dashed border-slate-200 pb-1">
                            <span>Inercia Compuesta (I<sub>comp</sub>)</span>
                            <span className="font-mono font-bold">{details.section.I_comp.toFixed(0)} cm⁴</span>
                    </div>
                )}
                <div className="flex justify-between border-b border-dashed border-slate-200 pb-1">
                        <span>Distancia baricentro inf. (y<sub>bot</sub>)</span>
                        <span className="font-mono">{details.section.y_bot.toFixed(2)} cm</span>
                </div>
                <div className="flex justify-between border-b border-dashed border-slate-200 pb-1">
                        <span>Módulo Resistente Inf. (S<sub>b</sub>)</span>
                        <span className="font-mono">{details.section.Sb.toFixed(0)} cm³</span>
                </div>
                <div className="flex justify-between border-b border-dashed border-slate-200 pb-1">
                        <span>Fuerza Pretensado (P<sub>e</sub>)</span>
                        <span className="font-mono">{details.stress.Pe.toFixed(0)} kg</span>
                </div>
                </div>
            </section>

            {/* 4. Verificación a Flexión */}
            <section className="page-break-avoid">
                <h3 className="text-lg font-bold border-b border-slate-300 mb-3 text-slate-800 uppercase text-sm">4. Verificación a Flexión</h3>
                <div className="bg-slate-50 p-4 rounded border border-slate-200 flex justify-between items-center mb-2">
                    <div>
                        <p className="text-sm text-slate-600">Momento Último Requerido (M<sub>u</sub>)</p>
                        <p className="text-xl font-bold text-slate-900">{results.forces.momentUltimate.toFixed(0)} kgm</p>
                    </div>
                    <div className="text-2xl text-slate-400">vs</div>
                    <div className="text-right">
                        <p className="text-sm text-slate-600">Resistencia de Diseño (φM<sub>n</sub>)</p>
                        <p className={`text-xl font-bold ${results.checks[0].passed ? 'text-emerald-700' : 'text-red-600'}`}>
                            {results.capacity.compositeMn.toFixed(0)} kgm
                        </p>
                    </div>
                </div>
                <p className="text-xs text-slate-500 italic">
                    * Factor de reducción φ = {details.coeffs.phi_flexure}. 
                    {geometry.hasTopping ? ' Se considera acción compuesta loseta + capa.' : ' Resistencia nominal de la loseta aislada.'}
                </p>
            </section>

            {/* 5. Verificación al Corte */}
            <section className="page-break-avoid">
                <h3 className="text-lg font-bold border-b border-slate-300 mb-3 text-slate-800 uppercase text-sm">5. Verificación al Corte</h3>
                <p className="text-sm mb-2">Se verifica el corte en la sección crítica (h/2) y en toda la longitud.</p>
                <div className="flex justify-between text-sm border-b border-slate-200 pb-1 mb-2">
                    <span>Corte Último Crítico (V<sub>u</sub>)</span>
                    <span className="font-bold">{results.forces.shearUltimate.toFixed(0)} kg</span>
                </div>
                <div className="flex justify-between text-sm border-b border-slate-200 pb-1 mb-2">
                    <span>Resistencia al Corte (φV<sub>n</sub>)</span>
                    <span className="font-bold">{results.checks[1].limit.toFixed(0)} kg</span>
                </div>
                <div className="flex justify-between text-sm border-b border-slate-200 pb-1">
                    <span>Estado Adherencia (Rasante)</span>
                    <span className={results.composite.horizontalShearPassed ? 'text-emerald-700 font-bold' : 'text-red-600 font-bold'}>
                        {results.composite.horizontalShearPassed ? 'VERIFICA' : 'FALLA'}
                    </span>
                </div>
            </section>

            {/* 6. Deformaciones */}
            <section className="page-break-avoid">
                <h3 className="text-lg font-bold border-b border-slate-300 mb-3 text-slate-800 uppercase text-sm">6. Verificación de Deformaciones (Flechas)</h3>
                <table className="w-full text-sm border-collapse">
                    <thead>
                        <tr className="bg-slate-100 border-b border-slate-300">
                            <th className="text-left py-1 px-2">Componente</th>
                            <th className="text-right py-1 px-2">Deformación</th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr><td className="py-1 px-2">Contraflecha (Pretensado)</td><td className="text-right py-1 px-2 font-mono text-emerald-600">-{results.deflections.camber.toFixed(2)} cm</td></tr>
                        <tr><td className="py-1 px-2">Peso Propio + Cargas Muertas</td><td className="text-right py-1 px-2 font-mono">+{results.deflections.instantDead.toFixed(2)} cm</td></tr>
                        <tr><td className="py-1 px-2">Sobrecarga de Uso (Inst.)</td><td className="text-right py-1 px-2 font-mono">+{results.deflections.instantLive.toFixed(2)} cm</td></tr>
                        <tr><td className="py-1 px-2">Deformación Diferida (Fluencia)</td><td className="text-right py-1 px-2 font-mono">+{results.deflections.longTerm.toFixed(2)} cm</td></tr>
                        <tr className="border-t-2 border-slate-300 font-bold">
                            <td className="py-2 px-2">Flecha Activa (Reglamentaria)</td>
                            <td className={`text-right py-2 px-2 ${Math.abs(results.deflections.activeDeflection) > results.deflections.limits.l480 ? 'text-red-600' : ''}`}>
                                {results.deflections.activeDeflection.toFixed(2)} cm
                            </td>
                        </tr>
                        <tr className="text-xs text-slate-500">
                            <td className="px-2" colSpan={2}>Límite Reglamentario (L/480): {results.deflections.limits.l480.toFixed(2)} cm</td>
                        </tr>
                    </tbody>
                </table>
            </section>

            {/* 7. Conclusiones */}
            <section className="mt-8 border-t-2 border-slate-800 pt-4 page-break-avoid">
                <h3 className="text-lg font-bold text-slate-800 uppercase text-sm mb-2">Conclusión</h3>
                <div className={`p-4 text-center font-bold text-lg border-2 ${results.checks.every(c => c.passed) ? 'border-emerald-500 text-emerald-700 bg-emerald-50' : 'border-red-500 text-red-700 bg-red-50'}`}>
                    {results.checks.every(c => c.passed) 
                        ? 'VERIFICA: La loseta cumple con todos los requisitos reglamentarios.' 
                        : 'NO VERIFICA: Revisar los puntos marcados en rojo.'}
                </div>
            </section>

            {/* 8. Consideraciones Generales (Redesigned) */}
            <section className="mt-8">
                <h3 className="text-lg font-bold border-b border-slate-300 mb-6 text-slate-800 uppercase text-sm">8. Consideraciones Generales y Recomendaciones de Montaje</h3>
                
                <div className="grid grid-cols-1 gap-1">
                    
                    <RecommendationCard icon={Package} title="1. Recepción y Acopio">
                        <p className="mb-2 italic text-slate-500">El mal acopio es la causa principal de roturas previas al montaje.</p>
                        <ul className="list-disc pl-4 space-y-1">
                            <li><strong>Terreno Nivelado:</strong> El suelo debe ser firme y horizontal. Si el suelo cede, la pila se inclina y las losetas se torsionan y parten.</li>
                            <li><strong>Alineación de Listones:</strong> Las maderas de separación (fajas) deben colocarse exactamente una sobre la otra en la vertical.</li>
                            <li><strong>Posición:</strong> Cerca de los extremos (30-50 cm del borde). Altura máxima de estiba: 1.5 a 2m.</li>
                        </ul>
                    </RecommendationCard>

                    <RecommendationCard icon={MoveUp} title="2. Izaje y Manipulación">
                        <ul className="list-disc pl-4 space-y-1">
                            <li><strong>Puntos de Izaje:</strong> Levantar siempre cerca de los extremos. <strong>PROHIBIDO</strong> levantar del centro con una sola eslinga (rotura inmediata).</li>
                            <li><strong>Uso de Balancines:</strong> Obligatorio para losetas largas ({'>'} 6m) para que las eslingas bajen verticales y no compriman lateralmente ("ahorquen") la loseta.</li>
                            <li><strong>Protección:</strong> Usar fajas de nylon o cadenas protegidas para cuidar los bordes.</li>
                        </ul>
                    </RecommendationCard>

                    <RecommendationCard icon={ArrowDownToLine} title="3. Apoyos y Asiento">
                        <ul className="list-disc pl-4 space-y-1">
                            <li><strong>Superficie Nivelada:</strong> La viga o encadenado debe estar nivelada. Si hay "dientes", la loseta apoyará en un punto y se fisurará. Usar cama de mortero o neopreno.</li>
                            <li><strong>Longitud de Apoyo:</strong> Mínimo 5-7 cm sobre hormigón/metal, 10-12 cm sobre mampostería.</li>
                            <li><strong>Tabiques Paralelos:</strong> Dejar junta de 2-3 cm para dilatación, nunca pegar a tope.</li>
                        </ul>
                    </RecommendationCard>

                    <RecommendationCard icon={SlidersHorizontal} title="4. Contraflecha Diferencial (Nivelación)">
                        <p className="mb-2 text-slate-500">Para corregir desniveles entre losetas adyacentes:</p>
                        <ul className="list-disc pl-4 space-y-1">
                            <li><strong>Acción Mecánica:</strong> Antes de llenar las juntas, usar sargentos/grapas o colgar carga de la loseta más alta para alinearla con la vecina.</li>
                            <li>Al fraguar el hormigón de la junta, quedarán trabadas en esa posición nivelada.</li>
                        </ul>
                    </RecommendationCard>

                    <RecommendationCard icon={ChevronsUp} title="5. Apuntalamiento">
                        <ul className="list-disc pl-4 space-y-1">
                            <li><strong>Objetivo:</strong> Nivelar contraflechas diferenciales y soportar el peso del hormigón fresco + operarios.</li>
                            <li><strong>Disposición:</strong> Una línea de puntales en el centro de la luz (o a tercios si L {'>'} 5m).</li>
                            <li><strong>Retiro:</strong> No quitar puntales hasta que la capa alcance el 70% de su resistencia (aprox. 7 a 14 días).</li>
                        </ul>
                    </RecommendationCard>

                    <RecommendationCard icon={Layers} title="6. Capa de Compresión y Juntas">
                         <ul className="list-disc pl-4 space-y-1">
                            <li><strong>Limpieza y Saturación (CLAVE):</strong> Barrer el polvo y mojar abundantemente las losetas antes de hormigonar. Si están secas, absorben el agua de la mezcla y la debilitan ("queman").</li>
                            <li><strong>Llenado de Juntas:</strong> Es crítico que el hormigón penetre bien en las juntas longitudinales para repartir cargas.</li>
                            <li><strong>Malla:</strong> Debe ir calzada en el tercio superior, no tirada sobre la loseta.</li>
                            <li><strong>Cortes y Pases:</strong> <strong className="text-red-700 bg-red-50 px-1">NUNCA CORTAR UN NERVIO PRETENSADO</strong> para pasar caños.</li>
                        </ul>
                    </RecommendationCard>

                </div>
            </section>
        </div>

        {/* Footer (Screen only) */}
        <div className="bg-slate-50 p-4 text-center text-xs text-slate-400 print-hidden border-t border-slate-200">
            Documento generado automáticamente. El profesional responsable debe verificar los datos.
        </div>
      </div>
    </div>
  );
};

export default CalculationReport;