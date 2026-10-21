import React from 'react';
import { X, Printer, Wrench, ChevronsUp, Layers, ShieldCheck, Package } from 'lucide-react';
import { SteelDeckInputs, SteelDeckResult } from '../utils/steelDeck';
import { DECK } from '../steelDeck/alcor75';
import { fmt } from '../utils/format';
import { CantileverReportSection } from './CantileverViews';
import { TakeoffReportSection } from './TakeoffViews';
import { DeckSchemes, DECK_SCHEMES_NOTE } from './Schemes';
import { CatalogFiguresReport, alcorFigureSet } from './CatalogFigures';
import { deckTakeoff, DEFAULT_TAKEOFF_SETTINGS, TakeoffSettings, priceKeys } from '../utils/takeoff';
import { OCCUPANCY_LIMITS } from '../utils/steelDeck';
import { PRINT_STYLES, RecommendationCard, ReportPortal, ProjectBlock, SignatureBlock } from './reportShared';
import type { ProjectInfo } from '../utils/projectFile';

interface Props {
  isOpen: boolean;
  onClose: () => void;
  inputs: SteelDeckInputs;
  results: SteelDeckResult;
  project?: ProjectInfo;
  takeoffSettings?: TakeoffSettings;
}

const H3 = ({ children }: { children: React.ReactNode }) => (
  <h3 className="text-lg font-bold border-b border-slate-300 mb-3 text-slate-800 uppercase text-sm">{children}</h3>
);

const Row = ({ label, value }: { label: React.ReactNode, value: React.ReactNode }) => (
  <div className="flex justify-between border-b border-dashed border-slate-200 pb-1">
    <span>{label}</span>
    <span className="font-mono">{value}</span>
  </div>
);

// Fórmula con su reemplazo numérico, en una línea
const Eq = ({ children }: { children: React.ReactNode }) => (
  <p className="font-mono text-xs bg-slate-50 border border-slate-200 rounded px-3 py-1.5 my-1">{children}</p>
);

const Verdict = ({ ok }: { ok: boolean }) => (
  <span className={`font-bold ${ok ? 'text-emerald-700' : 'text-red-600'}`}>{ok ? 'VERIFICA' : 'NO VERIFICA'}</span>
);

const SteelDeckReport: React.FC<Props> = ({ isOpen, onClose, inputs, results: r, project, takeoffSettings = DEFAULT_TAKEOFF_SETTINGS }) => {
  if (!isOpen || !r.valid) return null;

  const { section: s, flexure: fx, shear: sh, deflection: df, table: tb, unshored: un } = r;
  const hc = inputs.topping / 10;
  const h = r.totalThickness / 10;
  const allPassed = r.checks.every(c => c.passed);
  const fyKg = DECK.Fy / 0.0980665;
  const fcKg = inputs.concreteGrade / 0.0980665;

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
      <div
        className="bg-white shadow-2xl w-full max-w-4xl max-h-[90vh] flex flex-col rounded-xl overflow-hidden print-content"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex-none flex items-center justify-between p-4 border-b border-slate-200 bg-slate-50 print-hidden z-20">
          <h2 className="font-bold text-slate-800 flex items-center gap-2">Memoria de Cálculo — Steel Deck</h2>
          <div className="flex gap-2">
            <button
              onClick={handlePrint}
              className="px-4 py-2 bg-slate-800 text-white hover:bg-slate-700 rounded-lg flex items-center gap-2 text-sm font-medium transition-colors shadow-sm cursor-pointer"
            >
              <Printer size={18} /> Imprimir / Guardar PDF
            </button>
            <button onClick={onClose} className="p-2 text-slate-500 hover:bg-slate-200 rounded-full transition-colors cursor-pointer" aria-label="Cerrar">
              <X size={20} />
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-8 font-serif text-slate-900 space-y-6 print:overflow-visible print:h-auto print:p-0">

          <div className="border-b-2 border-slate-800 pb-4 mb-6 page-break-avoid">
            <h1 className="text-2xl font-bold uppercase tracking-wide">Verificación de Losa con Placa Colaborante</h1>
            <div className="flex justify-between mt-2 text-sm text-slate-600">
              <span>Fecha: {new Date().toLocaleDateString('es-AR')}</span>
              <span>Software: INGROMA Entrepisos</span>
            </div>
          </div>

          <ProjectBlock project={project} />

          {/* 1 */}
          <section className="page-break-avoid">
            <H3>1. Datos Generales</H3>
            <div className="grid grid-cols-2 gap-4 text-sm">
              <div>
                <p><span className="font-bold">Sistema:</span> Placa colaborante Alcor 75 (steel deck)</p>
                <p><span className="font-bold">Calibre:</span> {s.gauge} (chapa de {fmt(s.t, 2)} mm)</p>
                <p><span className="font-bold">Hormigón sobre cresta (h<sub>c</sub>):</span> {inputs.topping} mm</p>
                <p><span className="font-bold">Espesor total de losa (h):</span> {r.totalThickness} mm</p>
                <p><span className="font-bold">Hormigón:</span> H{inputs.concreteGrade}</p>
              </div>
              <div>
                <p><span className="font-bold">Separación entre apoyos (L):</span> {fmt(inputs.span, 2)} m (entre ejes)</p>
                <p><span className="font-bold">Tramos de placa al hormigonar:</span> {inputs.spans === 1 ? 'simple' : inputs.spans === 2 ? 'doble' : 'triple o más'}</p>
                <p><span className="font-bold">Conectores de corte:</span> {inputs.connectors ? `sí, Ø ${DECK.connector.diameter} en cada valle` : 'no'}</p>
                <p><span className="font-bold">Fuente de datos:</span> Manual Técnico Placa Colaborante Alcor 75 (2025, rev. 00)</p>
              </div>
            </div>
            <p className="text-xs text-slate-600 mt-3">
              <span className="font-bold">Normas y criterio:</span> la capacidad de carga se toma de las tablas del fabricante, desarrolladas
              según el Manual de Diseño SDI/ANSI C-2011 (Steel Deck Institute) para losa de un tramo simplemente apoyada. Se agregan
              verificaciones teóricas independientes según SDI C-2017 y CIRSOC 201-05, con las combinaciones de CIRSOC 101/201
              (1,2 D + 1,6 L). Unidades: kg, m, cm.
            </p>
          </section>

          {/* 1 bis */}
          <section className="page-break-avoid">
            <H3>1 bis. Esquemas</H3>
            <DeckSchemes inputs={inputs} r={r} />
            <p className="text-xs text-slate-500 italic mt-1">* {DECK_SCHEMES_NOTE}</p>
          </section>

          {/* 2 */}
          <section className="page-break-avoid">
            <H3>2. Materiales y Propiedades de la Sección</H3>
            <div className="grid grid-cols-2 gap-x-8 gap-y-2 text-sm">
              <Row label={<>Acero ZAR 250, F<sub>y</sub></>} value={`${DECK.Fy} MPa (${fmt(fyKg, 0)} kg/cm²)`} />
              <Row label={<>Hormigón, f'<sub>c</sub></>} value={`${inputs.concreteGrade} MPa (${fmt(fcKg, 0)} kg/cm²)`} />
              <Row label={<>Área de acero, A<sub>s</sub></>} value={`${fmt(s.As, 2)} cm²/m`} />
              <Row label={<>Inercia efectiva de la chapa, I<sub>sf</sub></>} value={`${fmt(s.Ix, 1)} cm⁴/m`} />
              <Row label={<>Módulos S<sub>x+</sub> / S<sub>x−</sub></>} value={`${fmt(s.SxTop, 1)} / ${fmt(s.SxBot, 1)} cm³/m`} />
              <Row label={<>Baricentro de la chapa, y<sub>b</sub> = I<sub>sf</sub>/S<sub>x−</sub></>} value={`${fmt(fx.yBot, 2)} cm`} />
              <Row label="Volumen de hormigón" value={`${fmt(r.concrete.volume, 3)} m³/m²`} />
              <Row label={<>E<sub>c</sub> = 4700·√f'<sub>c</sub></>} value={`${fmt((df.Ec * 0.0980665), 0)} MPa`} />
            </div>
            <p className="text-xs text-slate-500 italic mt-2">* A<sub>s</sub>, I<sub>sf</sub>, S<sub>x</sub>, pesos y volúmenes: tablas del manual Alcor 75.</p>
          </section>

          {/* 3 */}
          <section className="page-break-avoid">
            <H3>3. Análisis de Cargas (por metro de ancho)</H3>
            <table className="w-full text-sm border-collapse">
              <tbody>
                <tr><td className="py-1 px-2">Peso propio hormigón (manual, punto 3)</td><td className="text-right py-1 px-2">{fmt(r.concrete.weight, 0)} kg/m²</td></tr>
                <tr><td className="py-1 px-2">Peso propio placa cal. {s.gauge}</td><td className="text-right py-1 px-2">{fmt(s.weight, 1)} kg/m²</td></tr>
                <tr className="border-t border-slate-300 font-bold"><td className="py-1 px-2">Peso propio del sistema (incluido en las tablas)</td><td className="text-right py-1 px-2">{fmt(r.systemWeight, 1)} kg/m²</td></tr>
                <tr><td className="py-1 px-2">Carga muerta adicional (contrapiso, solado, cielorraso)</td><td className="text-right py-1 px-2">{fmt(inputs.deadLoad, 0)} kg/m²</td></tr>
                <tr><td className="py-1 px-2">Sobrecarga de uso</td><td className="text-right py-1 px-2">{fmt(inputs.liveLoad, 0)} kg/m²</td></tr>
                {r.loadFactor !== 1 && <tr><td className="py-1 px-2">Factor por cargas puntuales (manual: carga equivalente +30 %)</td><td className="text-right py-1 px-2">× {fmt(r.loadFactor, 2)}</td></tr>}
                <tr className="border-t border-slate-300 font-bold bg-slate-100"><td className="py-1 px-2">Carga superpuesta q<sub>s</sub></td><td className="text-right py-1 px-2">{fmt(r.superimposed, 0)} kg/m²</td></tr>
              </tbody>
            </table>
          </section>

          {/* 4 */}
          <section className="page-break-avoid">
            <H3>4. Verificación de la Capacidad de Carga (Tablas del Fabricante)</H3>
            <p className="text-sm mb-2">
              Las tablas de sobrecarga admisible de Alcor son el mínimo entre flexión, corte simple, corte por deslizamiento
              (adherencia placa-hormigón, <i>shear bond</i>) y flecha ≤ L/360, según SDI/ANSI C-2011 y con hormigón H21 y 5 cm mínimo
              sobre la cresta. Descuentan el peso propio de placa, malla y hormigón y aplican los factores de seguridad. La
              adherencia se determina con ensayos del fabricante (constantes m-k no publicadas), por eso esta verificación gobierna
              y se toma de la tabla sin recalcularla. Valen si la placa se fija a los apoyos en todos los valles antes de hormigonar.
            </p>
            <p className="text-sm">Tabla: <strong>{tb.name}</strong>, calibre {s.gauge}, losa de {r.totalThickness} mm. Interpolación lineal en la luz:</p>
            {tb.outOfRange ? (
              <Eq>L = {fmt(inputs.span, 2)} m &gt; 5,00 m: fuera de la tabla, no se puede verificar con el manual.</Eq>
            ) : tb.spanLo === tb.spanHi ? (
              <Eq>q<sub>adm</sub>(L = {fmt(tb.spanLo, 2)} m) = {fmt(tb.value, 0)} kg/m²{tb.belowRange ? ' (luz menor que 1,80 m: se toma el valor de 1,80 m)' : ''}</Eq>
            ) : (
              <Eq>
                q<sub>adm</sub> = {fmt(tb.qLo)} + ({fmt(tb.qHi)} − {fmt(tb.qLo)})·({fmt(inputs.span, 2)} − {fmt(tb.spanLo, 2)})/({fmt(tb.spanHi, 2)} − {fmt(tb.spanLo, 2)}) = {fmt(tb.value, 0)} kg/m²
              </Eq>
            )}
            <Eq>q<sub>s</sub> = {fmt(r.superimposed, 0)} kg/m² {r.superimposed <= tb.value && !tb.outOfRange ? '≤' : '>'} q<sub>adm</sub> = {fmt(tb.value, 0)} kg/m² → <Verdict ok={r.checks[0].passed} /></Eq>
            {tb.value >= 2000 && <p className="text-xs text-slate-500 italic">* La tabla está topada en 2000 kg/m².</p>}
          </section>

          {/* 5 */}
          <section className="page-break-avoid">
            <H3>5. Etapa Constructiva: Longitud sin Apuntalar</H3>
            <p className="text-sm mb-2">
              Durante el hormigonado la placa sola resiste su peso, el del hormigón fresco y una carga de construcción de
              100 kg/m² (o 200 kg puntual al centro). La Tabla N° 1 del manual limita la tensión de trabajo a 1560 kg/cm² y la flecha
              a L/180 o 19 mm (criterio SDI), según la cantidad de tramos continuos.
            </p>
            <Eq>
              L<sub>máx</sub> ({inputs.spans === 1 ? 'simple' : inputs.spans === 2 ? 'doble' : 'triple'}) = {fmt(un.maxLength, 2)} m
              {un.interpolated ? ' (interpolada entre 55 y 80 mm)' : ''} — L = {fmt(inputs.span, 2)} m → {un.required ? 'REQUIERE APUNTALAMIENTO' : 'NO REQUIERE APUNTALAMIENTO'}
            </Eq>
            {un.required && (
              <Eq>
                {un.shoreLines} línea(s) de puntales por tramo: luz entre puntales {fmt(un.subSpan, 2)} m ≤ {fmt(un.subSpanMax, 2)} m (placa continua sobre los puntales)
              </Eq>
            )}
          </section>

          {/* 6 */}
          <section className="page-break-avoid">
            <H3>6. Verificaciones Teóricas Complementarias</H3>
            <p className="text-sm mb-3">
              Justifican la tabla del fabricante con los datos publicados de la sección. Estados límite últimos con
              q<sub>u</sub> = 1,2·(pp + D<sub>adic</sub>) + 1,6·L = 1,2·({fmt(r.systemWeight, 1)} + {fmt((inputs.deadLoad * r.loadFactor), 0)}) + 1,6·{fmt((inputs.liveLoad * r.loadFactor), 0)} = <strong>{fmt(fx.wu, 0)} kg/m</strong>.
            </p>

            <h4 className="font-bold text-sm mt-2">6.1 Flexión de la sección compuesta (SDI C-2017, CIRSOC 201)</h4>
            <p className="text-xs text-slate-600">La placa actúa como armadura inferior y fluye entera; compresión con el bloque rectangular de Whitney.</p>
            <Eq>T = A<sub>s</sub>·F<sub>y</sub> = {fmt(s.As, 2)}·{fmt(fyKg, 0)} = {fmt(fx.T, 0)} kg/m</Eq>
            <Eq>a = T/(0,85·f'<sub>c</sub>·b) = {fmt(fx.T, 0)}/(0,85·{fmt(fcKg, 0)}·100) = {fmt(fx.a, 2)} cm {fx.blockInTopping ? '≤' : '>'} h<sub>c</sub> = {fmt(hc, 1)} cm</Eq>
            <Eq>d = h − y<sub>b</sub> = {fmt(h, 1)} − {fmt(fx.yBot, 2)} = {fmt(fx.d, 2)} cm</Eq>
            <Eq>
              Fluencia total de la chapa: c = a/β<sub>1</sub> = {fmt(fx.c, 2)} cm; ε<sub>sup. chapa</sub> = 0,003·(h<sub>c</sub> − c)/c = {fmt((0.003 * (hc - fx.c) / fx.c), 5)} {fx.fullYield ? '≥' : '<'} ε<sub>y</sub> = {fmt((DECK.Fy / 200000), 5)}
            </Eq>
            <Eq>M<sub>n</sub> = T·(d − a/2) = {fmt(fx.T, 0)}·({fmt(fx.d, 2)} − {fmt((fx.a / 2), 2)})/100 = {fmt(fx.Mn, 0)} kgm/m; φ·M<sub>n</sub> = {fmt(fx.phi, 1)}·{fmt(fx.Mn, 0)} = {fmt(fx.phiMn, 0)} kgm/m</Eq>
            <Eq>M<sub>u</sub> = q<sub>u</sub>·L²/8 = {fmt(fx.wu, 0)}·{fmt(inputs.span, 2)}²/8 = {fmt(fx.Mu, 0)} kgm/m → <Verdict ok={r.checks[1].passed} /></Eq>

            <h4 className="font-bold text-sm mt-4">6.2 Corte vertical (SDI C-2017, CIRSOC 201 art. 11.3)</h4>
            <p className="text-xs text-slate-600">Resistencia del hormigón en toda el área de hormigón por metro de ancho (losa y nervios). No se suma el aporte de las almas de la chapa (del lado seguro).</p>
            <Eq>φ·V<sub>c</sub> = 0,75·0,17·√f'<sub>c</sub>·A<sub>c</sub> = 0,75·0,17·√{inputs.concreteGrade} MPa·{fmt(sh.Ac, 0)} cm² = {fmt(sh.phiVn, 0)} kg/m</Eq>
            <Eq>V<sub>u</sub> = q<sub>u</sub>·L/2 = {fmt(fx.wu, 0)}·{fmt(inputs.span, 2)}/2 = {fmt(sh.Vu, 0)} kg/m (en el apoyo) → <Verdict ok={r.checks[2].passed} /></Eq>

            <h4 className="font-bold text-sm mt-4">6.3 Flecha en servicio (SDI C-2017)</h4>
            <p className="text-xs text-slate-600">
              Inercia de cálculo I<sub>d</sub> = (I<sub>u</sub> + I<sub>c</sub>)/2 en unidades de hormigón, n = E<sub>s</sub>/E<sub>c</sub> = {fmt(df.n, 2)}.
              El hormigón de los nervios se toma con su ancho medio W<sub>r</sub>/C<sub>s</sub> = {fmt(df.ribRatio, 2)}, deducido del volumen del manual.
              Se verifica la carga superpuesta completa contra L/360, el límite de las tablas.
            </p>
            <Eq>Fisurada: b·y<sub>cc</sub>²/2 = n·A<sub>s</sub>·(d − y<sub>cc</sub>) → y<sub>cc</sub> = {fmt(df.ycc, 2)} cm; I<sub>c</sub> = b·y<sub>cc</sub>³/3 + n·A<sub>s</sub>·(d − y<sub>cc</sub>)² + n·I<sub>sf</sub> = {fmt(df.Ic, 0)} cm⁴/m</Eq>
            <Eq>No fisurada: y<sub>cc</sub> = {fmt(df.yccU, 2)} cm; I<sub>u</sub> = {fmt(df.Iu, 0)} cm⁴/m → I<sub>d</sub> = {fmt(df.Id, 0)} cm⁴/m</Eq>
            <Eq>δ = 5·q<sub>s</sub>·L⁴/(384·E<sub>c</sub>·I<sub>d</sub>) = {fmt(df.delta, 3)} cm {df.delta <= df.limit ? '≤' : '>'} L/360 = {fmt(df.limit, 3)} cm → <Verdict ok={r.checks[3].passed} /></Eq>

            <p className="text-xs text-slate-500 italic mt-3">
              * En todos los puntos de las Tablas N° 2 y 3 estas tres verificaciones dan relaciones de uso menores que 1 (flexión
              hasta 0,95, corte hasta 0,82 y flecha hasta 0,92): la capacidad tabulada queda limitada por la adherencia, que solo
              se determina por ensayo. Por eso se adopta la tabla como verificación determinante.
            </p>
          </section>

          {/* 7 */}
          <section className="page-break-avoid">
            <H3>7. Reacciones de Servicio sobre las Vigas</H3>
            <p className="text-sm mb-2">Carga total de servicio: pp + q<sub>s</sub> = {fmt(r.systemWeight, 1)} + {fmt(r.superimposed, 0)} = {fmt((r.systemWeight + r.superimposed), 0)} kg/m², tramos simplemente apoyados (hipótesis de las tablas).</p>
            <div className="grid grid-cols-2 gap-x-8 text-sm">
              <Row label="Viga interior (dos tramos de L)" value={`${fmt(r.reactions.interior, 0)} kg/m`} />
              <Row label="Viga de borde (un tramo)" value={`${fmt(r.reactions.edge, 0)} kg/m`} />
            </div>
            <p className="text-xs text-slate-500 italic mt-2">* Si la placa se deja continua, la viga interior recibe más (hasta 1,25 veces en dos tramos). Las vigas se diseñan como compuestas solo con conectores.</p>
          </section>

          {r.cantilever && (
            <CantileverReportSection
              title="7 bis. Voladizo"
              inputs={r.cantilever.inputs}
              design={r.cantilever.design}
              compressionNote={`En voladizo la placa es solo encofrado perdido (manual Alcor). Compresión en la cara inferior de los nervios, con su ancho medio por metro (Wr/Cs = ${fmt(df.ribRatio, 2)}).`}
              shearNote="Corte resistido por el hormigón (Ac del manual), sin aporte de la chapa. Apuntalar durante el hormigonado: el manual remite al departamento técnico de Alcor para la longitud sin puntales en voladizo."
            />
          )}

          {r.vibration && inputs.vibration && (
            <section className="page-break-avoid">
              <H3>7 ter. Vibraciones por Caminata (AISC Design Guide 11, 2.ª ed.)</H3>
              <p className="text-sm mb-2">
                Uso: {OCCUPANCY_LIMITS[inputs.vibration.occupancy].label}, límite a<sub>0</sub>/g = {fmt(r.vibration.limit * 100, 1)} %; amortiguamiento β = {fmt(inputs.vibration.damping, 2)}.
                Peso para vibraciones: pp + muerta adicional + sobrecarga presente = {fmt(r.systemWeight, 1)} + {fmt(inputs.deadLoad)} + {fmt(inputs.vibration.liveLoad)} = {fmt(r.vibration.weight, 1)} kg/m².
                Hormigón con E dinámico = 1,35·E<sub>c</sub> = {fmt(r.vibration.EcDyn)} kg/cm² (n = {fmt(r.vibration.nDyn, 2)}).
              </p>
              <Eq>Paño de losa: I<sub>u</sub> = {fmt(r.vibration.IuDyn)} cm⁴/m; Δ<sub>j</sub> = 5·w·L⁴/(384·E·I) = {fmt(r.vibration.slab.delta, 3)} cm; f<sub>j</sub> = 0,18·√(g/Δ<sub>j</sub>) = {fmt(r.vibration.slab.fn, 2)} Hz</Eq>
              <Eq>d<sub>e</sub> = h<sub>c</sub> + d<sub>d</sub>/2 = {fmt(r.vibration.de, 2)} cm; D<sub>s</sub> = d<sub>e</sub>³/12 = {fmt(r.vibration.Ds, 1)} cm⁴/cm; D<sub>j</sub> = {fmt(r.vibration.slab.D, 1)} cm⁴/cm; B<sub>j</sub> = 2,0·(D<sub>s</sub>/D<sub>j</sub>)^¼·L ≤ ⅔·L<sub>viga</sub> = {fmt(r.vibration.slab.B, 2)} m; W<sub>j</sub> = {fmt(r.vibration.slab.W)} kg</Eq>
              {r.vibration.beam && (
                <Eq>Paño de viga: I<sub>g</sub> = {fmt(inputs.vibration.beamInertia)} cm⁴, L<sub>g</sub> = {fmt(inputs.vibration.beamSpan, 2)} m; Δ<sub>g</sub> = {fmt(r.vibration.beam.delta, 3)} cm; B<sub>g</sub> = 1,8·(D<sub>j</sub>/D<sub>g</sub>)^¼·L<sub>g</sub> ≤ ⅔·ancho del piso = {fmt(r.vibration.beam.B, 2)} m; W<sub>g</sub> = {fmt(r.vibration.beam.W)} kg</Eq>
              )}
              <Eq>f<sub>n</sub> = 0,18·√(g/(Δ<sub>j</sub>{r.vibration.beam ? ' + Δg' : ''})) = {fmt(r.vibration.fn, 2)} Hz; W = {r.vibration.beam ? '(Δj·Wj + Δg·Wg)/(Δj + Δg) = ' : ''}{fmt(r.vibration.W)} kg</Eq>
              <Eq>a<sub>p</sub>/g = P<sub>0</sub>·e<sup>−0,35·fn</sup>/(β·W) = 0,29 kN·e<sup>−0,35·{fmt(r.vibration.fn, 2)}</sup>/({fmt(inputs.vibration.damping, 2)}·{fmt(r.vibration.W)} kg) = {fmt(r.vibration.ratio * 100, 3)} % {r.vibration.ratio <= r.vibration.limit ? '≤' : '>'} {fmt(r.vibration.limit * 100, 1)} %</Eq>
              <p className="text-xs text-slate-500 italic">* No se suma el peso propio de la viga (del lado seguro). La inercia de la viga la provee el proyectista (sección compuesta transformada). Con f<sub>n</sub> &gt; 9 Hz la guía recomienda verificar además la rigidez ante carga puntual.</p>
            </section>
          )}

          <TakeoffReportSection title="7 quater. Cómputo de Materiales" takeoff={deckTakeoff(inputs, r)} settings={takeoffSettings} laborKey={priceKeys.laborDeck} />

          {/* 8 */}
          <section className="page-break-avoid">
            <H3>8. Resumen de Verificaciones</H3>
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
                {r.checks.map((c, i) => (
                  <tr key={i} className="border-b border-slate-100">
                    <td className="py-1 px-2">{c.label}{c.info ? ` — ${c.info}` : ''}</td>
                    <td className="text-right py-1 px-2 font-mono">{fmt(c.value, c.unit === 'cm' || c.unit === '% g' ? 3 : 0)} {c.unit}</td>
                    <td className="text-right py-1 px-2 font-mono">{fmt(c.limit, c.unit === 'cm' || c.unit === '% g' ? 3 : 0)} {c.unit}</td>
                    <td className="text-right py-1 px-2"><Verdict ok={c.passed} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
            {r.warnings.length > 0 && (
              <ul className="list-disc pl-5 mt-2 text-xs text-amber-800 space-y-1">
                {r.warnings.map((w, i) => <li key={i}>{w}</li>)}
              </ul>
            )}
          </section>

          {/* 9 */}
          <section className="mt-8 border-t-2 border-slate-800 pt-4 page-break-avoid">
            <h3 className="text-lg font-bold text-slate-800 uppercase text-sm mb-2">9. Conclusión</h3>
            <div className={`p-4 text-center font-bold text-lg border-2 ${allPassed ? 'border-emerald-500 text-emerald-700 bg-emerald-50' : 'border-red-500 text-red-700 bg-red-50'}`}>
              {allPassed
                ? `VERIFICA: losa Alcor 75 cal. ${s.gauge} de ${r.totalThickness} mm${un.required ? `, con ${un.shoreLines} línea(s) de puntales por tramo durante el hormigonado` : ', sin apuntalar'}.`
                : 'NO VERIFICA: Revisar los puntos marcados en rojo.'}
            </div>
          </section>

          {/* 10 */}
          <section className="mt-8">
            <H3>10. Disposiciones Constructivas (Manual Alcor 75)</H3>
            <div className="grid grid-cols-1 gap-1">
              <RecommendationCard icon={Wrench} title="1. Fijación y Uniones">
                <ul className="list-disc pl-4 space-y-1">
                  <li>Antes de hormigonar fijar la placa a la estructura de apoyo en <strong>todos los valles</strong> con clavo de disparo, tornillo autoperforante o punto de soldadura (condición de validez de las tablas).</li>
                  <li>Unión longitudinal placa-placa con tornillos autoperforantes T1 punta mecha 8 × 9/16" cada 30/40 cm, en la pestaña del borde hembra.</li>
                  <li>Placas con los valles lisos sobre las vigas; la primera con el borde macho hacia el interior de la losa, bien encuadrada, y el hembra de la siguiente sobre el macho. En los medios valles a los lados de cada unión, una fijación de cada lado. En apoyos que quedan ocultos, tirar un hilo de referencia al eje del perfil (guía rápida).</li>
                  <li>Con soldadura en calibre 22, soldar a través de una arandela Ø 10 mm. En vigas de hormigón, taco de fijación rápida o clavo de disparo: uno por valle en vigas transversales y uno cada 40 cm como máximo en las longitudinales.</li>
                  <li>Unión transversal sobre las vigas con pisada mínima de {DECK.minEndBearing} cm por placa. Bordes longitudinales apoyados al menos {DECK.minSideBearing} cm sobre vigas o muros; si no, apuntalar el borde libre hasta el fragüe.</li>
                  {inputs.connectors && <li>Conectores Ø {DECK.connector.diameter}, uno por valle ({DECK.connector.perMeter} por metro), con resistencia al corte de {fmt(DECK.connector.shear)} kg y sobresaliendo al menos {fmt(DECK.connector.aboveCrest, 1)} mm de la cresta.</li>}
                </ul>
              </RecommendationCard>
              <RecommendationCard icon={ChevronsUp} title="2. Apuntalamiento">
                <ul className="list-disc pl-4 space-y-1">
                  <li>Puntales equidistantes en cada tramo, sin superar las longitudes de la Tabla N° 1, con tablas de 30 cm de ancho como mínimo.</li>
                  <li>Retirarlos cuando el hormigón alcance el 80 % de su resistencia (no antes de 10 días, según el manual; la guía rápida de instalación indica 17 días de llenada la losa), manteniendo la humedad para el curado.</li>
                  <li>Sin viga ni perfil en un borde longitudinal, apuntalarlo con una línea provisoria hasta el fragüe. En voladizos, el apuntalamiento temporal se consulta con el fabricante.</li>
                  <li>Con alisado mecánico (helicóptero) disponer puntales adicionales para no afectar la adherencia.</li>
                </ul>
              </RecommendationCard>
              <RecommendationCard icon={Layers} title="3. Hormigón y Armaduras">
                <ul className="list-disc pl-4 space-y-1">
                  <li>Hormigón H21 como mínimo. No concentrar el hormigón en un punto ni acumularlo en el centro del tramo (deforma la placa sin arreglo): volcarlo sobre los apoyos y distribuirlo hacia el centro; con bomba, la manguera a 30 cm de la placa como máximo. Carretillas sobre tablones y acopio de materiales solo sobre las vigas.</li>
                  <li>Malla de retracción {DECK.mesh.name} ({fmt(DECK.mesh.area, 2)} cm²/m) a {fmt(DECK.mesh.cover, 1)} cm de la cara superior. No es armadura resistente.</li>
                  <li>En placas de varios tramos, armadura superior (negativa) sobre los apoyos según cálculo del ingeniero estructural.</li>
                  <li>En voladizos la placa es solo encofrado perdido: armadura superior en toda la longitud según cálculo de hormigón armado.</li>
                  <li>En plenos, aberturas o perforaciones que comprometan la placa, refuerzos, apoyos o armaduras de borde. Los pases no previstos se cortan con disco diamantado (hormigón) y disco de corte (placa); prohibido perforar con herramientas de impacto.</li>
                </ul>
              </RecommendationCard>
              <RecommendationCard icon={ShieldCheck} title="4. Cargas Especiales">
                <ul className="list-disc pl-4 space-y-1">
                  <li>Cargas puntuales: carga uniforme equivalente amplificada un 30 % y verificación de punzonamiento. En estacionamientos se recomiendan 7,5 cm sobre la cresta (15 cm total).</li>
                  <li>Cargas móviles: estado de carga especial (las tablas son para cargas estáticas uniformes).</li>
                  <li>Muros transversales a la placa: carga puntual en el tramo; sus solicitaciones más las del resto no deben superar las de la sobrecarga tabulada.</li>
                </ul>
              </RecommendationCard>
              <RecommendationCard icon={Package} title="5. Acopio e Instalación">
                <ul className="list-disc pl-4 space-y-1">
                  <li>No dejar las placas a la intemperie ni con productos químicos; acopiar sobre tirantes de madera con pendiente, sin cargas que las deformen.</li>
                  <li>Tablones sobre la placa para el tránsito. Placas limpias (sin virutas) antes de hormigonar. No dejar placas sueltas al final de la jornada.</li>
                </ul>
              </RecommendationCard>
            </div>
          </section>
          <CatalogFiguresReport title="11. Detalles Constructivos (Alcor 75)" set={alcorFigureSet({ connectors: inputs.connectors, shored: un.required, cantilever: !!r.cantilever })} />
          <SignatureBlock project={project} />
        </div>

        <div className="bg-slate-50 p-4 text-center text-xs text-slate-400 print-hidden border-t border-slate-200">
          Documento generado automáticamente. El profesional responsable debe verificar los datos.
        </div>
      </div>
    </div>
    </ReportPortal>
  );
};

export default SteelDeckReport;
