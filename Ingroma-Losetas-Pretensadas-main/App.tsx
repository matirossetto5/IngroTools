import { useMemo, useEffect } from 'react';
import { nombreArchivo } from '@comun/archivo';
import { AvisoArchivo, Cabecera } from '@comun/Cabecera';
import { useDocumento } from '@comun/documento';
import { DatosObra } from '@comun/obra';
import { Pestanas } from '@comun/tipologias';
import { Texto } from '@comun/ui';
import InputForm from './components/InputForm';
import ResultsDashboard from './components/ResultsDashboard';
import SteelDeckForm from './components/SteelDeckForm';
import SteelDeckResults from './components/SteelDeckResults';
import SearchPanel, { SearchForm } from './components/SearchPanel';
import { calculateSlab } from './utils/calculations';
import { calculateSteelDeck } from './utils/steelDeck';
import type { Candidate } from './utils/optimizer';
import { storePrices } from './utils/costs';
import { conIdentificacion, DOCUMENTO, identificacion, recordarProyecto } from './utils/documento';
import type { CaseState, System } from './utils/projectFile';
import { memoriaShap, memoriaSteelDeck } from './utils/memoria';
import { Info } from 'lucide-react';

const SYSTEMS: { id: System; titulo: string }[] = [
  { id: 'losetas', titulo: 'Losas huecas SHAP' },
  { id: 'steeldeck', titulo: 'Steel deck Alcor 75' },
  { id: 'buscar', titulo: 'Buscar y comparar' },
];

const HINTS: Record<System, string> = {
  losetas: 'Seleccione la línea SHAP, el espesor y la serie, y ajuste la capa de compresión para verificar si cumple con las cargas requeridas.',
  steeldeck: 'Seleccione calibre, espesor de hormigón y conectores. Se verifica con las tablas del manual Alcor 75 y se justifica con el cálculo de la sección compuesta.',
  buscar: 'Cargue luz y cargas: se prueban todas las losas SHAP (con y sin capa) y todas las combinaciones de steel deck, y se ordenan por peso propio o, con precios cargados, por costo.',
};

// Lo que la ventana de escritorio (run_local.py) le pide a la página: la memoria del sistema activo, para sacarla en
// PDF/Word/texto con el motor común (JSON, o null si no hay nada para exportar), y el caso, para guardarlo y abrirlo.
type Puente = {
  memoria: () => string | null;
  texto: () => string;
  abrir: (texto: string, nombre: string) => string | null; // null = abierto; si no, el motivo
  guardado: (nombre: string) => void;
  nombre: () => string;
};

export default function App() {
  const doc = useDocumento(DOCUMENTO);
  const { estado, cambiar } = doc;
  const { system, project, losetas, steelDeck, search, takeoff } = estado;
  const poner = <K extends keyof CaseState>(clave: K) => (valor: CaseState[K]) => cambiar((e) => ({ ...e, [clave]: valor }));

  // Los precios quedan recordados en este equipo entre sesiones
  useEffect(() => storePrices(takeoff.prices, takeoff.currency, takeoff.usdRate), [takeoff.prices, takeoff.currency, takeoff.usdRate]);

  const results = useMemo(() => calculateSlab(losetas), [losetas]);
  const deckResults = useMemo(() => calculateSteelDeck(steelDeck), [steelDeck]);

  useEffect(() => {
    const puente: Puente = {
      memoria: () => {
        const m = system === 'losetas' ? memoriaShap(losetas, results, project, takeoff)
          : system === 'steeldeck' ? memoriaSteelDeck(steelDeck, deckResults, project, takeoff) : undefined;
        return m ? JSON.stringify(m) : null;
      },
      texto: doc.serializado,
      abrir: doc.abrirTexto,
      guardado: doc.marcarGuardado,
      nombre: () => nombreArchivo(project.obra, DOCUMENTO.app, DOCUMENTO.extension),
    };
    (window as unknown as { __ingro?: Puente }).__ingro = puente;
  });

  const cambiarProyecto = (p: CaseState['project']) => { recordarProyecto(p); poner('project')(p); };

  // Desde el buscador: abre la opción elegida en la pestaña de su sistema, con las cargas del buscador
  const pickCandidate = (c: Candidate) => cambiar((e) => ({
    ...e,
    ...(c.slabInputs && { losetas: { ...c.slabInputs, cantilever: e.losetas.cantilever }, system: 'losetas' as const }),
    ...(c.deckInputs && {
      steelDeck: { ...c.deckInputs, cantilever: e.steelDeck.cantilever, vibration: e.steelDeck.vibration, pointLoads: e.steelDeck.pointLoads },
      system: 'steeldeck' as const,
    }),
  }));

  return (
    <div className="min-h-screen pb-12">
      <Cabecera nombre="Entrepisos" detalle="losas SHAP y steel deck · CIRSOC 201" fondo="bg-[#1e40af]" doc={doc} />

      <main className="max-w-7xl mx-auto px-4 py-4 space-y-4">
        <AvisoArchivo doc={doc} />
        <DatosObra ident={identificacion(project)} onChange={(i) => cambiarProyecto(conIdentificacion(project, i))}>
          <Texto etiqueta="Matrícula" valor={project.matricula} onChange={(matricula) => cambiarProyecto({ ...project, matricula })} />
        </DatosObra>
        <Pestanas pestanas={SYSTEMS} activa={system} color="#1e40af" onElegir={(id) => poner('system')(id as System)} />

        <div className="grid grid-cols-1 xl:grid-cols-12 gap-6">
          <div className="xl:col-span-3">
            {/* En pantallas anchas el panel de datos tiene su propio scroll: es más alto que la ventana y, fijo, su final
                quedaba inalcanzable hasta llegar al fondo de los resultados */}
            <div className="space-y-6 xl:sticky xl:top-4 xl:max-h-[calc(100vh-2rem)] xl:overflow-y-auto xl:overscroll-contain xl:pr-2 xl:-mr-2 xl:pb-4">
              {system === 'losetas' && <InputForm data={losetas} onChange={poner('losetas')} />}
              {system === 'steeldeck' && <SteelDeckForm data={steelDeck} onChange={poner('steelDeck')} />}
              {system === 'buscar' && <SearchForm data={search} onChange={poner('search')} />}

              <div className="bg-blue-50 border border-blue-100 p-4 rounded-xl flex gap-2 items-start">
                <Info className="text-blue-600 mt-0.5 flex-none" size={16} />
                <p className="text-xs text-blue-800 leading-relaxed">{HINTS[system]}</p>
              </div>
            </div>
          </div>

          <div className="xl:col-span-9 min-w-0 space-y-6">
            {system === 'losetas' && <ResultsDashboard results={results} inputs={losetas} project={project} takeoffSettings={takeoff} onTakeoffSettings={poner('takeoff')} />}
            {system === 'steeldeck' && <SteelDeckResults inputs={steelDeck} results={deckResults} project={project} takeoffSettings={takeoff} onTakeoffSettings={poner('takeoff')} />}
            {system === 'buscar' && <SearchPanel data={search} onChange={poner('search')} onPick={pickCandidate} takeoffSettings={takeoff} onTakeoffSettings={poner('takeoff')} />}
          </div>
        </div>
      </main>
    </div>
  );
}
