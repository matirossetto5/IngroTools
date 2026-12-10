import React, { useState, useMemo, useEffect } from 'react';
import InputForm from './components/InputForm';
import ResultsDashboard from './components/ResultsDashboard';
import AIAssistant from './components/AIAssistant';
import SteelDeckForm from './components/SteelDeckForm';
import SteelDeckResults from './components/SteelDeckResults';
import SearchPanel, { SearchForm } from './components/SearchPanel';
import ProjectDialog from './components/ProjectDialog';
import { DEFAULT_INPUTS } from './constants';
import { calculateSlab } from './utils/calculations';
import { calculateSteelDeck, DEFAULT_STEEL_DECK } from './utils/steelDeck';
import { Candidate, DEFAULT_SEARCH } from './utils/optimizer';
import { DEFAULT_TAKEOFF_SETTINGS } from './utils/takeoff';
import { loadStoredPrices, storePrices } from './utils/costs';
import { EMPTY_PROJECT, System, caseFileName, parseCase, serializeCase } from './utils/projectFile';
import { memoriaShap, memoriaSteelDeck } from './utils/memoria';
import { analyzeStructureWithAI, analyzeSteelDeckWithAI } from './services/geminiService';
import { Ruler, Info, FolderCog } from 'lucide-react';

const SYSTEMS: { id: System; label: string }[] = [
  { id: 'losetas', label: 'Losas huecas SHAP' },
  { id: 'steeldeck', label: 'Steel deck Alcor 75' },
  { id: 'buscar', label: 'Buscar y comparar' },
];

const HINTS: Record<System, string> = {
  losetas: 'Seleccione la línea SHAP, el espesor y la serie, y ajuste la capa de compresión para verificar si cumple con las cargas requeridas.',
  steeldeck: 'Seleccione calibre, espesor de hormigón y conectores. Se verifica con las tablas del manual Alcor 75 y se justifica con el cálculo de la sección compuesta.',
  buscar: 'Cargue luz y cargas: se prueban todas las losas SHAP (con y sin capa) y todas las combinaciones de steel deck, y se ordenan por peso propio o, con precios cargados, por costo.',
};

const App: React.FC = () => {
  const [system, setSystem] = useState<System>('losetas');
  const [inputs, setInputs] = useState(DEFAULT_INPUTS);
  const [deckInputs, setDeckInputs] = useState(DEFAULT_STEEL_DECK);
  const [searchInputs, setSearchInputs] = useState(DEFAULT_SEARCH);
  const [project, setProject] = useState(EMPTY_PROJECT);
  // Los precios quedan recordados en este equipo entre sesiones
  const [takeoff, setTakeoff] = useState(() => {
    const stored = loadStoredPrices();
    return { ...DEFAULT_TAKEOFF_SETTINGS, prices: stored.prices, currency: stored.currency ?? DEFAULT_TAKEOFF_SETTINGS.currency, usdRate: stored.usdRate ?? 0 };
  });
  useEffect(() => storePrices(takeoff.prices, takeoff.currency, takeoff.usdRate), [takeoff.prices, takeoff.currency, takeoff.usdRate]);
  const [showProject, setShowProject] = useState(false);
  const [projectMsg, setProjectMsg] = useState<string>();

  // Memoize calculations
  const results = useMemo(() => calculateSlab(inputs), [inputs]);
  const deckResults = useMemo(() => calculateSteelDeck(deckInputs), [deckInputs]);

  // La ventana de escritorio (run_local.py) pide la memoria del sistema activo para sacarla en PDF/Word/texto
  // con el motor común de la plataforma. Devuelve el JSON, o null si no hay nada para exportar (p. ej. «Buscar»).
  useEffect(() => {
    (window as unknown as { __ingroMemoria?: () => string | null }).__ingroMemoria = () => {
      const m = system === 'losetas' ? memoriaShap(inputs, results, project, takeoff)
        : system === 'steeldeck' ? memoriaSteelDeck(deckInputs, deckResults, project, takeoff) : undefined;
      return m ? JSON.stringify(m) : null;
    };
  }, [system, inputs, results, deckInputs, deckResults, project, takeoff]);

  const saveCase = () => {
    const text = serializeCase({ system, project, losetas: inputs, steelDeck: deckInputs, search: searchInputs, takeoff });
    const url = URL.createObjectURL(new Blob([text], { type: 'application/json' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = caseFileName(project);
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setProjectMsg('Caso guardado.');
  };

  const openCase = (text: string) => {
    const parsed = parseCase(text);
    if ('error' in parsed) { setProjectMsg(parsed.error); return; }
    const s = parsed.state;
    setSystem(s.system);
    setProject(s.project);
    setInputs(s.losetas);
    setDeckInputs(s.steelDeck);
    setSearchInputs(s.search);
    // Un caso sin precios (o de antes de tenerlos) conserva la lista de precios cargada
    setTakeoff(Object.keys(s.takeoff.prices).length > 0 ? s.takeoff : { ...s.takeoff, prices: takeoff.prices, currency: takeoff.currency });
    setProjectMsg('Caso abierto.');
  };

  // Desde el buscador: abre la opción elegida en la pestaña de su sistema, con las cargas del buscador
  const pickCandidate = (c: Candidate) => {
    if (c.slabInputs) { setInputs({ ...c.slabInputs, cantilever: inputs.cantilever }); setSystem('losetas'); }
    if (c.deckInputs) {
      setDeckInputs({ ...c.deckInputs, cantilever: deckInputs.cantilever, vibration: deckInputs.vibration, pointLoads: deckInputs.pointLoads });
      setSystem('steeldeck');
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 pb-20">
      <ProjectDialog
        isOpen={showProject}
        onClose={() => { setShowProject(false); setProjectMsg(undefined); }}
        project={project}
        onChange={setProject}
        onSave={saveCase}
        onOpen={openCase}
        message={projectMsg}
      />

      {/* Header */}
      <header className="bg-white border-b border-slate-200 sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2">
            <div className="bg-blue-600 p-2 rounded-lg">
              <Ruler className="text-white" size={20} />
            </div>
            <h1 className="text-xl font-bold text-slate-800 tracking-tight whitespace-nowrap">INGROMA <span className="text-blue-600">Entrepisos</span></h1>
          </div>
          <nav className="flex bg-slate-100 rounded-lg p-1 gap-1">
            {SYSTEMS.map(s => (
              <button
                key={s.id}
                onClick={() => setSystem(s.id)}
                className={`px-3 py-1.5 text-sm rounded-md font-medium transition-colors whitespace-nowrap ${
                  system === s.id ? 'bg-white text-blue-700 shadow-sm' : 'text-slate-500 hover:text-slate-700'
                }`}
              >
                {s.label}
              </button>
            ))}
          </nav>
          <button
            onClick={() => setShowProject(true)}
            className="flex items-center gap-2 text-sm font-medium text-slate-600 hover:text-slate-900 max-w-[16rem]"
            title="Datos del proyecto, guardar y abrir casos"
          >
            <FolderCog size={18} className="flex-none" />
            <span className="truncate">{project.obra.trim() || 'Proyecto'}</span>
          </button>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-8">

          {/* Left Column: Inputs (Sticky on desktop) */}
          <div className="xl:col-span-3">
            {/* En pantallas anchas el panel de datos tiene su propio scroll: es más alto que la ventana y, fijo, su final
                quedaba inalcanzable hasta llegar al fondo de los resultados */}
            <div className="space-y-6 xl:sticky xl:top-24 xl:max-h-[calc(100vh-7rem)] xl:overflow-y-auto xl:overscroll-contain xl:pr-2 xl:-mr-2 xl:pb-4">
              {system === 'losetas' && <InputForm data={inputs} onChange={setInputs} />}
              {system === 'steeldeck' && <SteelDeckForm data={deckInputs} onChange={setDeckInputs} />}
              {system === 'buscar' && <SearchForm data={searchInputs} onChange={setSearchInputs} />}

              <div className="bg-blue-50 border border-blue-100 p-4 rounded-xl">
                 <div className="flex gap-2 items-start">
                    <Info className="text-blue-600 mt-0.5" size={16} />
                    <p className="text-xs text-blue-800 leading-relaxed">{HINTS[system]}</p>
                 </div>
              </div>
            </div>
          </div>

          {/* Right Column: Visualization & Results */}
          <div className="xl:col-span-9 space-y-6">
            {system === 'losetas' && (
              <>
                <AIAssistant subject="esta loseta" ask={(q) => analyzeStructureWithAI(inputs, results, q)} />
                <ResultsDashboard results={results} inputs={inputs} project={project} takeoffSettings={takeoff} onTakeoffSettings={setTakeoff} />
              </>
            )}
            {system === 'steeldeck' && (
              <>
                <AIAssistant subject="esta losa con steel deck" ask={(q) => analyzeSteelDeckWithAI(deckInputs, deckResults, q)} />
                <SteelDeckResults inputs={deckInputs} results={deckResults} project={project} takeoffSettings={takeoff} onTakeoffSettings={setTakeoff} />
              </>
            )}
            {system === 'buscar' && <SearchPanel data={searchInputs} onChange={setSearchInputs} onPick={pickCandidate} takeoffSettings={takeoff} onTakeoffSettings={setTakeoff} />}
          </div>
        </div>
      </main>
    </div>
  );
};

export default App;
