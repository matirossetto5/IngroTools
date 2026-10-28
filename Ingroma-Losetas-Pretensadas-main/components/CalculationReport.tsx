import React from 'react';
import { CalculationResult, InputState } from '../types';
import { designation, ESTIMATED_CHECKS_NOTE } from '../constants';
import { fmt } from '../utils/format';
import { CantileverReportSection } from './CantileverViews';
import { TakeoffReportSection } from './TakeoffViews';
import { shapTakeoff, DEFAULT_TAKEOFF_SETTINGS, TakeoffSettings, priceKeys } from '../utils/takeoff';
import { ShapSchemes, SHAP_SCHEMES_NOTE } from './Schemes';
import { CatalogFiguresReport, shapFigureSet } from './CatalogFigures';
import { PRINT_STYLES, RecommendationCard, ReportPortal, ProjectBlock, SignatureBlock } from './reportShared';
import type { ProjectInfo } from '../utils/projectFile';
import { 
  X, 
  Printer, 
  Package, 
  MoveUp, 
  ArrowDownToLine, 
  SlidersHorizontal, 
  ChevronsUp, 
  Layers,
  Scissors
} from 'lucide-react';

interface Props {
  isOpen: boolean;
  onClose: () => void;
  results: CalculationResult;
  inputs: InputState;
  project?: ProjectInfo;
  takeoffSettings?: TakeoffSettings;
}

const CalculationReport: React.FC<Props> = ({ isOpen, onClose, results, inputs, project, takeoffSettings = DEFAULT_TAKEOFF_SETTINGS }) => {
  if (!isOpen || !results.details || !results.slabProperties) return null;

  const { details, slabProperties: slab } = results;
  const { geometry, selection } = inputs;

  const handlePrint = (e: React.MouseEvent) => {
    e.stopPropagation();
    window.print();
  };

  return (
    <ReportPortal>
    <div 
        className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-sm animate-in fade-in duration-200 print-overlay"
        onClick={onClose}
    >
      <style>{PRINT_STYLES}</style>
      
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
                <h1 className="text-2xl font-bold uppercase tracking-wide">Verificación de Losa Hueca Pretensada SHAP</h1>
                <div className="flex justify-between mt-2 text-sm text-slate-600">
                    <span>Fecha: {new Date().toLocaleDateString('es-AR')}</span>
                    <span>Software: INGROMA Entrepisos</span>
                </div>
            </div>

            <ProjectBlock project={project} />

            {/* 1. Datos Generales */}
            <section className="page-break-avoid">
                <h3 className="text-lg font-bold border-b border-slate-300 mb-3 text-slate-800 uppercase text-sm">1. Datos Generales</h3>
                <div className="grid grid-cols-2 gap-4 text-sm">
                    <div>
                        <p><span className="font-bold">Elemento:</span> Losa hueca pretensada {selection.line}</p>
                        <p><span className="font-bold">Designación:</span> {designation(selection.line, slab)}</p>
                        <p><span className="font-bold">Serie Armadura:</span> {slab.seriesLabel ?? slab.series}</p>
                        <p><span className="font-bold">Altura Loseta (h):</span> {fmt(slab.thickness, 1)} cm</p>
                    </div>
                    <div>
                        <p><span className="font-bold">Luz de Cálculo (L):</span> {fmt(geometry.span, 2)} m (+0.10m apoyo = {fmt((geometry.span + 0.1), 2)} m)</p>
                        <p><span className="font-bold">Fuente de datos:</span> Ficha técnica SHAP LHP rev. 0.7</p>
                        <p><span className="font-bold">Capa Compresión:</span> {geometry.hasTopping ? `${fmt(geometry.toppingThickness*100, 1)} cm` : 'No considerada'}</p>
                        <p><span className="font-bold">Hormigón Capa:</span> {geometry.hasTopping ? `H${inputs.materials.concreteGrade}` : '-'}</p>
                    </div>
                </div>
            </section>

            {/* 1 bis. Esquemas */}
            <section className="page-break-avoid">
                <h3 className="text-lg font-bold border-b border-slate-300 mb-3 text-slate-800 uppercase text-sm">1 bis. Esquemas</h3>
                <ShapSchemes inputs={inputs} slab={slab} mesh={results.composite.suggestedMesh || undefined} shored={results.composite.shoredRequired} />
                <p className="text-xs text-slate-500 italic mt-1">* {SHAP_SCHEMES_NOTE}</p>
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
                        <tr><td className="py-1 px-2">Peso Propio Loseta</td><td className="text-right py-1 px-2">{fmt(details.loads.w_slab, 1)} kg/m</td></tr>
                        {geometry.hasTopping && <tr><td className="py-1 px-2">Peso Capa Compresión</td><td className="text-right py-1 px-2">{fmt(details.loads.w_topping, 1)} kg/m</td></tr>}
                        <tr><td className="py-1 px-2">Cargas Muertas Adic. (Pisos/Cielorraso)</td><td className="text-right py-1 px-2">{fmt(details.loads.w_dead_add, 1)} kg/m</td></tr>
                        <tr className="border-t border-slate-300 font-bold"><td className="py-1 px-2">Total D</td><td className="text-right py-1 px-2">{fmt((details.loads.w_slab + details.loads.w_topping + details.loads.w_dead_add), 1)} kg/m</td></tr>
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
                        <tr><td className="py-1 px-2">Sobrecarga de Uso</td><td className="text-right py-1 px-2">{fmt(details.loads.w_live, 1)} kg/m</td></tr>
                        {/* Style updated to neutral gray/bold */}
                        <tr className="border-t border-slate-300 font-bold bg-slate-100 text-slate-900">
                            <td className="py-2 px-2">Carga Última (q<sub>u</sub> = 1.2D + 1.6L)</td>
                            <td className="text-right py-2 px-2">{fmt(details.loads.w_u, 1)} kg/m</td>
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
                        <span className="font-mono">{fmt(details.section.Ag, 1)} cm²</span>
                </div>
                <div className="flex justify-between border-b border-dashed border-slate-200 pb-1">
                        <span>Inercia Base (I<sub>base</sub>)</span>
                        <span className="font-mono">{fmt(details.section.I_base, 0)} cm⁴</span>
                </div>
                {geometry.hasTopping && (
                    <div className="flex justify-between border-b border-dashed border-slate-200 pb-1">
                            <span>Inercia Compuesta (I<sub>comp</sub>)</span>
                            <span className="font-mono font-bold">{fmt(details.section.I_comp, 0)} cm⁴</span>
                    </div>
                )}
                <div className="flex justify-between border-b border-dashed border-slate-200 pb-1">
                        <span>Distancia baricentro inf. (y<sub>bot</sub>)</span>
                        <span className="font-mono">{fmt(details.section.y_bot, 2)} cm</span>
                </div>
                <div className="flex justify-between border-b border-dashed border-slate-200 pb-1">
                        <span>Módulo Resistente Inf. (S<sub>b</sub>)</span>
                        <span className="font-mono">{fmt(details.section.Sb, 0)} cm³</span>
                </div>
                <div className="flex justify-between border-b border-dashed border-slate-200 pb-1">
                        <span>Fuerza Pretensado (P<sub>e</sub>)</span>
                        <span className="font-mono">{fmt(details.stress.Pe, 0)} kg</span>
                </div>
                </div>
            </section>

            {/* 4. Verificación a Flexión */}
            <section className="page-break-avoid">
                <h3 className="text-lg font-bold border-b border-slate-300 mb-3 text-slate-800 uppercase text-sm">4. Verificación a Flexión</h3>
                <div className="bg-slate-50 p-4 rounded border border-slate-200 flex justify-between items-center mb-2">
                    <div>
                        <p className="text-sm text-slate-600">Momento Último Requerido (M<sub>u</sub>)</p>
                        <p className="text-xl font-bold text-slate-900">{fmt(results.forces.momentUltimate, 0)} kgm</p>
                    </div>
                    <div className="text-2xl text-slate-400">vs</div>
                    <div className="text-right">
                        <p className="text-sm text-slate-600">Resistencia de Diseño (φM<sub>n</sub>)</p>
                        <p className={`text-xl font-bold ${results.checks[0].passed ? 'text-emerald-700' : 'text-red-600'}`}>
                            {fmt(results.capacity.phiMn, 0)} kgm
                        </p>
                    </div>
                </div>
                <p className="text-xs text-slate-500 italic">
                    * Factor de reducción φ = {fmt(details.coeffs.phi_flexure, 1)} (CIRSOC 201). 
                    {geometry.hasTopping ? ' Se considera acción compuesta loseta + capa.' : ' Resistencia nominal de la loseta aislada.'}
                </p>
            </section>

            {/* 5. Verificación al Corte */}
            <section className="page-break-avoid">
                <h3 className="text-lg font-bold border-b border-slate-300 mb-3 text-slate-800 uppercase text-sm">5. Verificación al Corte</h3>
                <p className="text-sm mb-2">Se verifica el corte en la sección crítica (h/2) y en toda la longitud.</p>
                <p className="text-xs text-amber-900 bg-amber-50 border border-amber-300 rounded p-2 mb-2">
                    <strong>VALOR ESTIMADO — no usar para decidir.</strong> {ESTIMATED_CHECKS_NOTE}
                </p>
                <div className="flex justify-between text-sm border-b border-slate-200 pb-1 mb-2">
                    <span>Corte Último Crítico (V<sub>u</sub>)</span>
                    <span className="font-bold">{fmt(results.forces.shearUltimate, 0)} kg</span>
                </div>
                <div className="flex justify-between text-sm border-b border-slate-200 pb-1 mb-2">
                    <span>Resistencia al Corte (φV<sub>n</sub>)</span>
                    <span className="font-bold">{fmt(results.checks[1].limit, 0)} kg</span>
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
                <p className="text-xs text-amber-900 bg-amber-50 border border-amber-300 rounded p-2 mb-2">
                    <strong>VALOR ESTIMADO — no usar para decidir.</strong> {ESTIMATED_CHECKS_NOTE}
                </p>
                <table className="w-full text-sm border-collapse">
                    <thead>
                        <tr className="bg-slate-100 border-b border-slate-300">
                            <th className="text-left py-1 px-2">Componente</th>
                            <th className="text-right py-1 px-2">Deformación</th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr><td className="py-1 px-2">Contraflecha (Pretensado)</td><td className="text-right py-1 px-2 font-mono text-emerald-600">-{fmt(results.deflections.camber, 2)} cm</td></tr>
                        <tr><td className="py-1 px-2">Peso Propio + Cargas Muertas</td><td className="text-right py-1 px-2 font-mono">+{fmt(results.deflections.instantDead, 2)} cm</td></tr>
                        <tr><td className="py-1 px-2">Sobrecarga de Uso (Inst.)</td><td className="text-right py-1 px-2 font-mono">+{fmt(results.deflections.instantLive, 2)} cm</td></tr>
                        <tr><td className="py-1 px-2">Deformación Diferida (Fluencia)</td><td className="text-right py-1 px-2 font-mono">+{fmt(results.deflections.longTerm, 2)} cm</td></tr>
                        <tr className="border-t-2 border-slate-300 font-bold">
                            <td className="py-2 px-2">Flecha Activa (Reglamentaria)</td>
                            <td className={`text-right py-2 px-2 ${Math.abs(results.deflections.activeDeflection) > results.deflections.limits.l480 ? 'text-red-600' : ''}`}>
                                {fmt(results.deflections.activeDeflection, 2)} cm
                            </td>
                        </tr>
                        <tr className="text-xs text-slate-500">
                            <td className="px-2" colSpan={2}>Límite Reglamentario (L/480): {fmt(results.deflections.limits.l480, 2)} cm</td>
                        </tr>
                    </tbody>
                </table>
            </section>

            {results.cantilever?.design && (
                <CantileverReportSection
                    title="6 bis. Voladizo"
                    inputs={results.cantilever.inputs}
                    design={results.cantilever.design}
                    compressionNote={`Compresión en el ala inferior de la loseta (H30, 1 m de ancho). La ficha SHAP admite ${results.cantilever.limit !== undefined ? `hasta ${fmt(results.cantilever.limit, 2)} m para esta serie` : 'un largo a consultar para esta serie'}, con capa de 4 a 6 cm.`}
                    shearNote="Corte resistido solo por el hormigón de las almas (bw = 22 cm), sin contar el pretensado. Ficha SHAP: apuntalar el extremo, pelos Ø4,2 c/30 cm en las juntas, 1 Ø6 en el borde y desapuntalar a los 10 días."
                />
            )}

            <TakeoffReportSection title="6 ter. Cómputo de Materiales" takeoff={shapTakeoff(inputs, results)} settings={takeoffSettings} laborKey={priceKeys.laborShap} />

            {/* 7. Resumen de verificaciones */}
            <section className="page-break-avoid">
                <h3 className="text-lg font-bold border-b border-slate-300 mb-3 text-slate-800 uppercase text-sm">7. Resumen de Verificaciones</h3>
                <table className="w-full text-sm border-collapse">
                    <thead>
                        <tr className="bg-slate-100 border-b border-slate-300">
                            <th className="text-left py-1 px-2">Verificación</th>
                            <th className="text-right py-1 px-2">Solicitación</th>
                            <th className="text-right py-1 px-2">Límite</th>
                            <th className="text-right py-1 px-2">Estado</th>
                        </tr>
                    </thead>
                    <tbody>
                        {results.checks.map((c, i) => (
                            <tr key={i} className="border-b border-slate-100">
                                <td className="py-1 px-2">{c.label}{c.info ? ` — ${c.info}` : ''}</td>
                                <td className="text-right py-1 px-2 font-mono">{fmt(c.value, c.unit === 'kgm' || c.unit === 'kg' ? 0 : 2)} {c.unit}</td>
                                <td className="text-right py-1 px-2 font-mono">{fmt(c.limit, c.unit === 'kgm' || c.unit === 'kg' ? 0 : 2)} {c.unit}</td>
                                <td className={`text-right py-1 px-2 font-bold ${c.passed ? 'text-emerald-700' : 'text-red-600'}`}>{c.passed ? 'VERIFICA' : 'NO VERIFICA'}</td>
                            </tr>
                        ))}
                    </tbody>
                </table>
                <p className="text-xs text-slate-500 italic mt-2">
                    * Servicio: (peso propio + cargas)·(L + 0,10)²/8 ≤ M<sub>adm</sub> de la ficha SHAP, criterio con el que el fabricante arma su tabla de luces máximas.
                </p>
                {results.warnings.length > 0 && (
                    <ul className="list-disc pl-5 mt-2 text-xs text-amber-800 space-y-1">
                        {results.warnings.map((w, i) => <li key={i}>{w}</li>)}
                    </ul>
                )}
            </section>

            {/* 8. Conclusiones */}
            <section className="mt-8 border-t-2 border-slate-800 pt-4 page-break-avoid">
                <h3 className="text-lg font-bold text-slate-800 uppercase text-sm mb-2">8. Conclusión</h3>
                <div className={`p-4 text-center font-bold text-lg border-2 ${results.checks.every(c => c.passed) ? 'border-emerald-500 text-emerald-700 bg-emerald-50' : 'border-red-500 text-red-700 bg-red-50'}`}>
                    {results.checks.every(c => c.passed) 
                        ? 'VERIFICA: La loseta cumple con todos los requisitos reglamentarios.' 
                        : 'NO VERIFICA: Revisar los puntos marcados en rojo.'}
                </div>
            </section>

            {/* 9. Consideraciones Generales (ficha SHAP) */}
            <section className="mt-8">
                <h3 className="text-lg font-bold border-b border-slate-300 mb-6 text-slate-800 uppercase text-sm">9. Consideraciones Generales y Recomendaciones de Montaje (Ficha SHAP)</h3>
                
                <div className="grid grid-cols-1 gap-1">
                    
                    <RecommendationCard icon={Package} title="1. Transporte y Acopio">
                        <ul className="list-disc pl-4 space-y-1">
                            <li><strong>Transporte:</strong> SHAP 60/120 apoyadas sobre su cara mayor con dos tirantes de 1 a 1,10 m (sección mínima 5×6 cm), uno próximo a cada extremo; máximo 8 losas de altura y voladizos de hasta 1,20 m. Asegurar con fajas.</li>
                            <li><strong>Acopio:</strong> Piso firme y horizontal; en suelo virgen compactar y usar durmientes de madera o zapatas de hormigón de 0,25×0,25 m paralelas y niveladas.</li>
                            <li><strong>Pilas:</strong> Tirantes alineados verticalmente, máximo 10 losas de altura y voladizos de hasta 0,60 m (SHAP 60/120). El tirante no debe sobresalir del borde de la losa.</li>
                        </ul>
                    </RecommendationCard>

                    <RecommendationCard icon={MoveUp} title="2. Izado">
                        <ul className="list-disc pl-4 space-y-1">
                            <li><strong>Eslingas:</strong> Dos eslingas de acero de Ø 3/8" como mínimo, o cinta de nylon de 6 capas y 8 cm de ancho, abrazando la losa a 1,20 m o menos de cada extremo.</li>
                            <li><strong>Autoelevador:</strong> Aceptable tomándolas por debajo con voladizo menor a 1,20 m en ambos extremos y separación de uñas mayor a 1,00 m. Si no se cumple, usar percha.</li>
                            <li><strong>Losas de 1,20 m:</strong> de a una (voladizos ≤ 1,20 m) o de a dos superpuestas (voladizos ≤ 0,80 m). <strong>Losas de 0,60 m:</strong> de a una o dos lado a lado (solo espesor &gt; 16 cm) con voladizos ≤ 1,20 m; hasta cuatro limitando los voladizos a 0,80 m.</li>
                        </ul>
                    </RecommendationCard>

                    <RecommendationCard icon={ArrowDownToLine} title="3. Apoyos">
                        <ul className="list-disc pl-4 space-y-1">
                            <li><strong>Profundidad de apoyo:</strong> 7 cm o más en la dirección de la luz; puede reducirse provisoriamente a 3,5 cm hasta vincular la losa con hormigón armado o ensanchar el apoyo.</li>
                            <li><strong>Superficie:</strong> Dos superficies coplanares de hormigón o acero sin protuberancias, que tomen al menos 2/3 del ancho de la losa. No apoyar sobre material cerámico, madera, plástico ni yeso.</li>
                            <li><strong>Condiciones:</strong> Dos apoyos, no más; nunca a lo largo del borde longitudinal. Con variaciones térmicas de más de 20 °C dejar 0,5 cm de separación con elementos no estructurales.</li>
                            <li><strong>Montaje:</strong> No necesitan apuntalarse (autorresistentes).</li>
                        </ul>
                    </RecommendationCard>

                    <RecommendationCard icon={SlidersHorizontal} title="4. Juntas y Nivelación">
                        <ul className="list-disc pl-4 space-y-1">
                            <li><strong>Nivelación:</strong> Antes de llenar las juntas ajustar las diferencias de flecha con puntales para las más bajas y carga muerta para las más altas.</li>
                            <li><strong>Llenado:</strong> Limpiar y humedecer los bordes; llenar con mortero de cemento 1:3 u hormigón H30 con piedra binder (agregado máx. 12 mm), compactando por varillado. Consumo: {slab.mortar ?? '-'} litros por metro de junta.</li>
                            <li><strong>Curado:</strong> Tres días sin caminar ni cargar las losas. Recién después: voladizos, capas de compresión y mamposterías.</li>
                        </ul>
                    </RecommendationCard>

                    <RecommendationCard icon={Layers} title="5. Capa de Compresión">
                         <ul className="list-disc pl-4 space-y-1">
                            <li><strong>Cuándo:</strong> Carga mayor a la admisible de la losa sola, cargas predominantemente móviles, cargas puntuales que superen el 50 % de la solicitación admisible, flechas que varíen más del 40 % entre losas contiguas y zonas sísmicas.</li>
                            <li><strong>Espesor y material:</strong> 4 a 6 cm de hormigón H20 o superior, con malla Q131 o Q188. Llenar las juntas 72 h antes. No hace falta apuntalar; con más espesor, llenar por capas de 5 cm o apuntalar.</li>
                            <li><strong>Adherencia:</strong> Instantes antes de hormigonar pintar la losa con adherente tipo Sikalátex (o lechada de cemento, agua y Sika-Cim en partes iguales).</li>
                            <li><strong>Voladizos:</strong> Siempre con capa de 4 a 6 cm. SHAP 30 hasta 1,20 m; SHAP 60/120 series 1 y 2 (10 a 24 cm) hasta 1,40 m; serie 3 (16 a 24 cm) y espesores 26 y 30 hasta 1,00 m; series 4 hasta 0,40 m. Apuntalar el extremo; desapuntalar a los 10 días.</li>
                        </ul>
                    </RecommendationCard>

                    <RecommendationCard icon={Scissors} title="6. Pases de Instalaciones">
                        <ul className="list-disc pl-4 space-y-1">
                            <li><strong>Recortes:</strong> Hasta el 35 % del ancho de la losa, sin límite de longitud, verificando la flexión de ese sector.</li>
                            <li><strong>Recortes mayores:</strong> Disponer un soporte (chapa y planchuelas con varillas roscadas) que suspenda las losas cortadas y lleve la carga a losas, muros o vigas adyacentes.</li>
                        </ul>
                    </RecommendationCard>

                    <RecommendationCard icon={ChevronsUp} title="7. Cielorrasos Aplicados">
                        <ul className="list-disc pl-4 space-y-1">
                            <li>Solo con sobrecargas de baja intensidad (hasta 350 kg/m²) que no varíen rápidamente, y diferencia de temperatura entre la cara superior y el cielorraso menor a 15 °C.</li>
                            <li>Junta elástica de 5 mm en los bordes longitudinales y alrededor de la losa. Si no se cumplen las condiciones, cielorraso suspendido (alambre galvanizado en la junta cada 0,40 m).</li>
                        </ul>
                    </RecommendationCard>

                </div>
            </section>
            <CatalogFiguresReport title="10. Detalles Constructivos (Ficha SHAP)" set={shapFigureSet(geometry.hasTopping, !!results.cantilever)} />
            <SignatureBlock project={project} />
        </div>

        {/* Footer (Screen only) */}
        <div className="bg-slate-50 p-4 text-center text-xs text-slate-400 print-hidden border-t border-slate-200">
            Documento generado automáticamente. El profesional responsable debe verificar los datos.
        </div>
      </div>
    </div>
    </ReportPortal>
  );
};

export default CalculationReport;